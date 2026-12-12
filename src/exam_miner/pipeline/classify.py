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

    def run(self, subject: SubjectConfig, limit: int | None = None) -> ClassifyResult:
        approved = 0
        needs_review = 0
        failed = 0
        skipped = 0
        errors = []

        problems = self._storage.list_problems(subject.id, ProblemStatus.EXTRACTED, limit)
        for problem in problems:
            try:
                existing = self._storage.get_classification(problem.id)
                if existing and existing.source == DataSource.HUMAN:
                    skipped += 1
                    continue

                status = self._classify_one(problem, subject)
                
                if status == ProblemStatus.CLASSIFICATION_APPROVED:
                    approved += 1
                elif status == ProblemStatus.NEEDS_CLASSIFICATION_REVIEW:
                    needs_review += 1
            except Exception as e:
                failed += 1
                errors.append(f"{problem.id}: {e}")

        return ClassifyResult(
            approved=approved,
            needs_review=needs_review,
            failed=failed,
            skipped=skipped,
            errors=errors
        )

    def _classify_one(self, problem: Problem, subject: SubjectConfig) -> ProblemStatus:
        classification = self._llm.classify_problem(problem, subject)
        (cf, status) = self._hook.on_classified(problem, classification, subject)
        self._storage.save_classification(cf)
        self._storage.update_problem_status(problem.id, status)
        return status