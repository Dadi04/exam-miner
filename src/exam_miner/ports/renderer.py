from pathlib import Path
from typing import Protocol

from exam_miner.core.config import SubjectConfig
from exam_miner.core.models import Classification, ExamFile, Problem

class DocumentRenderer(Protocol):
    def render_problems_pdf(
        self, 
        subject: SubjectConfig, 
        items: list[tuple[Problem, Classification, ExamFile]], 
        output_path: Path
    ) -> Path: ...