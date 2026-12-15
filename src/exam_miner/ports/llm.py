from typing import Protocol

from exam_miner.core.config import SubjectConfig
from exam_miner.core.models import Classification, ExtractedProblemDraft, Problem

class LLMProvider(Protocol):
    def extract_problems(
        self,
        page_images: list[bytes],
        subject: SubjectConfig
    ) -> list[ExtractedProblemDraft]: ...

    def classify_problem(
        self,
        problem: Problem,
        subject: SubjectConfig
    ) -> Classification: ...

    def classify_problems_batch(
        self,
        problems: list[Problem],
        subject: SubjectConfig
    ) -> list[Classification]: ...