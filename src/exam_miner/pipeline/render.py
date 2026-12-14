from pathlib import Path

from pydantic import BaseModel

from exam_miner.core.config import SubjectConfig
from exam_miner.ports.renderer import DocumentRenderer
from exam_miner.ports.storage import StorageRepository


class RenderResult(BaseModel):
    output_path: Path
    problem_count: int

class RenderStage:
    def __init__(self, storage: StorageRepository, renderer: DocumentRenderer):
        self._storage = storage
        self._renderer = renderer

    def run(self, subject: SubjectConfig, output_path: Path) -> RenderResult:
        items = self._storage.list_classified_problems(subject.id)
        if not items:
            raise ValueError(f"No classified problems found for subject '{subject.id}'")
        pdf_path = self._renderer.render_problems_pdf(subject, items, output_path)
        return RenderResult(output_path=pdf_path, problem_count=len(items))