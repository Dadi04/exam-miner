from pathlib import Path
from pydantic import BaseModel, Field

from exam_miner.core.config import SubjectConfig
from exam_miner.core.models import ExamFile, ExtractedProblemDraft, Problem
from exam_miner.ports.extractor import DocumentExtractor
from exam_miner.ports.llm import LLMProvider
from exam_miner.ports.storage import StorageRepository

class ExtractResult(BaseModel):
    exams_processed: int = 0
    exams_failed: int = 0
    problems_extracted: int = 0
    errors: list[str] = Field(default_factory=list)

class ExtractStage:
    def __init__(self, storage: StorageRepository, extractor: DocumentExtractor, llm: LLMProvider) -> None:
        self._storage = storage
        self._extractor = extractor
        self._llm = llm

    def run(self, subject: SubjectConfig, root_dir: Path = Path("."), limit: int | None = None) -> ExtractResult:
        exams_failed = 0
        exams_processed = 0
        problems_extracted = 0
        errors = []

        exams = self._storage.list_unprocessed_exams(subject.id, limit)
        for exam in exams:
            try:
                problems_extracted += self._extract_exam(exam, subject, root_dir)
                exams_processed += 1
            except Exception as e:
                exams_failed += 1
                errors.append(f"{exam.file_path}: {e}")

        return ExtractResult(
            exams_processed=exams_processed,
            exams_failed=exams_failed,
            problems_extracted=problems_extracted,
            errors=errors
        )

    @staticmethod 
    def _build_problems(exam: ExamFile, subject: SubjectConfig, drafts: list[ExtractedProblemDraft]) -> list[Problem]:
        seen: set[tuple[str | None, int]] = set()
        problems: list[Problem] = []

        for draft in drafts:
            key = (draft.part, draft.number)
            if key in seen:
                continue
            seen.add(key)

            if draft.part:
                problem_id = f"{exam.id}_{draft.part}_{draft.number}"
            else:
                problem_id = f"{exam.id}_{draft.number}"

            problem = Problem(
                id=problem_id,
                exam_id=exam.id,
                subject_id=subject.id,
                number=draft.number,
                part=draft.part,
                points=draft.points,
                text=draft.text, 
            )

            problems.append(problem)
        return problems

    def _extract_exam(self, exam: ExamFile, subject: SubjectConfig, root_dir: Path) -> int:
        page_images = self._extractor.load_pages(root_dir / exam.file_path)

        drafts = self._llm.extract_problems(page_images, subject)
        problems = self._build_problems(exam, subject, drafts)
        
        self._storage.save_problems(problems)
        self._storage.mark_exam_processed(exam.id)

        return len(problems)