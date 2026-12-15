from pydantic import BaseModel, Field

from exam_miner.core.config import SubjectConfig
from exam_miner.core.models import Problem
from exam_miner.core.states import DataSource, ProblemStatus
from exam_miner.ports.interaction import InteractionHook
from exam_miner.ports.llm import LLMProvider
from exam_miner.ports.storage import StorageRepository

class ClassifyResult(BaseModel):
    approved: int = 0
    needs_review: int = 0
    failed: int = 0
    skipped: int = 0
    errors: list[str] = Field(default_factory=list)

class ClassifyStage:
    def __init__(self, storage: StorageRepository, llm: LLMProvider, hook: InteractionHook):
        self._storage = storage
        self._llm = llm
        self._hook = hook

    def run(self, subject: SubjectConfig, limit: int | None = None, batch_size: int = 10) -> ClassifyResult:
        approved = 0
        needs_review = 0
        failed = 0
        skipped = 0
        errors = []

        pending: list[Problem] = []

        problems = self._storage.list_problems(subject.id, ProblemStatus.EXTRACTED, limit)
        for problem in problems:
            existing = self._storage.get_classification(problem.id)
            if existing and existing.source == DataSource.HUMAN:
                skipped += 1
                continue
            pending.append(problem)

        for i in range(0, len(pending), batch_size):
            chunk = pending[i : i + batch_size]
            try:
                classifications = self._llm.classify_problems_batch(chunk, subject)
                chunk_by_id = {p.id: p for p in chunk}

                for clf in classifications:
                    problem = chunk_by_id[clf.problem_id]
                    final_cls, status = self._hook.on_classified(problem, clf, subject)

                    self._storage.save_classification(final_cls)
                    self._storage.update_problem_status(problem.id, status)

                    if status == ProblemStatus.CLASSIFICATION_APPROVED:
                        approved += 1
                    elif status == ProblemStatus.NEEDS_CLASSIFICATION_REVIEW:
                        needs_review += 1

                missing = len(chunk) - len(classifications)
                if missing > 0:
                    failed += missing
                    errors.append(f"Batch skipped/invalid: {missing} problems")
            except Exception as e:
                failed += len(chunk)
                errors.append(f"Batch failed ({len(chunk)} problems): {e}")

        return ClassifyResult(
            approved=approved,
            needs_review=needs_review,
            failed=failed,
            skipped=skipped,
            errors=errors
        )