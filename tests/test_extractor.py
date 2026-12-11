from pathlib import Path

from exam_miner.adapters.storage.sqlite_repo import SQLiteRepository
from exam_miner.core.config import SubjectConfig, SubjectPaths
from exam_miner.core.models import ExamFile, ExtractedProblemDraft
from exam_miner.pipeline.extract import ExtractStage

class FakeExtractor:
    def load_pages(self, path: Path) -> list[bytes]:
        return [b"fake-page"]

class FakeLLM:
    def __init__(self, drafts: list[ExtractedProblemDraft] | None = None, fail: bool = False) -> None:
        self._drafts = drafts or []
        self._fail = fail

    def extract_problems(self, page_images: list[bytes], subject: SubjectConfig) -> list[ExtractedProblemDraft]:
        if self._fail:
            raise RuntimeError("503 UNAVAILABLE")
        return self._drafts

def _make_subject() -> SubjectConfig:
    return SubjectConfig(
        id="kdp",
        name="KDP",
        paths=SubjectPaths(exams=["rokovi"]),
        hierarchy=[],
    )

def _make_exam() -> ExamFile:
    return ExamFile(
        id="e1",
        subject_id="kdp",
        file_path="rokovi/IR3KDP_2024_jan.pdf",
        file_hash="abc123",
        exam_type="rok",
        year=2024,
        term="jan",
    )

def test_extract_deduplicates_and_marks_processed(tmp_path: Path) -> None:
    repo = SQLiteRepository(tmp_path / "test.db")
    repo.save_exam(_make_exam())

    drafts = [
        ExtractedProblemDraft(number=1, part="K", points=20, text="Zadatak 1"),
        ExtractedProblemDraft(number=2, part="K", points=20, text="Zadatak 2"),
        ExtractedProblemDraft(number=1, part="K", points=20, text="Zadatak 1 duplikat"),
    ]
    stage = ExtractStage(repo, FakeExtractor(), FakeLLM(drafts=drafts))

    res = stage.run(_make_subject(), root_dir=tmp_path)

    assert res.exams_processed == 1
    assert res.exams_failed == 0
    assert res.problems_extracted == 2
    assert len(repo.list_problems("kdp")) == 2
    assert len(repo.list_unprocessed_exams("kdp")) == 0

    repo.close()


def test_extract_handles_failure_without_marking_processed(tmp_path: Path) -> None:
    repo = SQLiteRepository(tmp_path / "test.db")
    repo.save_exam(_make_exam())

    stage = ExtractStage(repo, FakeExtractor(), FakeLLM(fail=True))

    res = stage.run(_make_subject(), root_dir=tmp_path)

    assert res.exams_processed == 0
    assert res.exams_failed == 1
    assert res.problems_extracted == 0
    assert len(res.errors) == 1
    assert "503 UNAVAILABLE" in res.errors[0]
    assert len(repo.list_unprocessed_exams("kdp")) == 1      
    
    repo.close()