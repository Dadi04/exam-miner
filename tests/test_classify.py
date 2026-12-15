from pathlib import Path

from exam_miner.adapters.interaction.auto_hook import AutoReviewHook
from exam_miner.adapters.storage.sqlite_repo import SQLiteRepository
from exam_miner.core.config import AreaConfig, SubareaConfig, SubjectConfig, SubjectPaths
from exam_miner.core.models import Classification, ExamFile, Problem
from exam_miner.core.states import DataSource, ProblemStatus
from exam_miner.pipeline.classify import ClassifyStage

class FakeClassifyLLM:
    def __init__(self, confidence_by_id: dict[str, float] | None = None, fail: bool = False) -> None:
        self._confidence = confidence_by_id or {}
        self._fail = fail

    def classify_problems_batch(self, problems: list[Problem], subject: SubjectConfig):
        return [self.classify_problem(p, subject) for p in problems]

    def classify_problem(self, problem: Problem, subject: SubjectConfig) -> Classification:
        if self._fail:
            raise RuntimeError("503 UNAVAILABLE")
        return Classification(
            problem_id=problem.id,
            area_id="konkurentno",
            subarea_id="semafori",
            tags=["semafori"],
            confidence=self._confidence.get(problem.id, 0.9),
            reasoning="Test reasoning",
        )

def _make_subject() -> SubjectConfig:
    return SubjectConfig(
        id="kdp",
        name="KDP",
        confidence_threshold=0.80,
        paths=SubjectPaths(exams=["rokovi"]),
        hierarchy=[
            AreaConfig(
                id="konkurentno",
                name="Konkurentno",
                subareas=[SubareaConfig(id="semafori", name="Semafori")],
            )
        ],
    )

def _seed_problems(repo: SQLiteRepository, count: int = 2) -> None:
    repo.save_exam(
        ExamFile(
            id="e1",
            subject_id="kdp",
            file_path="rokovi/2024_jan.pdf",
            file_hash="hash1",
            exam_type="rok",
            year=2024,
            term="jan",
        )
    )
    problems = [
        Problem(id=f"p{i}", exam_id="e1", subject_id="kdp", number=i, text=f"Zadatak {i}")
        for i in range(1, count + 1)
    ]
    repo.save_problems(problems)

def test_classify_approved_and_needs_review(tmp_path: Path) -> None:
    repo = SQLiteRepository(tmp_path / "test.db")
    _seed_problems(repo, count=2)

    llm = FakeClassifyLLM(confidence_by_id={"p1": 0.95, "p2": 0.50})
    stage = ClassifyStage(repo, llm, AutoReviewHook())

    res = stage.run(_make_subject())

    assert res.approved == 1
    assert res.needs_review == 1
    assert res.failed == 0
    assert len(repo.list_problems("kdp", ProblemStatus.CLASSIFICATION_APPROVED)) == 1
    assert len(repo.list_problems("kdp", ProblemStatus.NEEDS_CLASSIFICATION_REVIEW)) == 1
    repo.close()

def test_classify_skips_human_classification(tmp_path: Path) -> None:
    repo = SQLiteRepository(tmp_path / "test.db")
    _seed_problems(repo, count=1)
    repo.save_classification(
        Classification(
            problem_id="p1",
            area_id="konkurentno",
            subarea_id="monitori",
            confidence=1.0,
            source=DataSource.HUMAN,
        )
    )

    stage = ClassifyStage(repo, FakeClassifyLLM(), AutoReviewHook())
    res = stage.run(_make_subject())

    assert res.skipped == 1
    assert res.approved == 0
    saved = repo.get_classification("p1")
    assert saved is not None
    assert saved.subarea_id == "monitori"
    assert saved.source == DataSource.HUMAN
    repo.close()

def test_classify_handles_failure(tmp_path: Path) -> None:
    repo = SQLiteRepository(tmp_path / "test.db")
    _seed_problems(repo, count=1)

    stage = ClassifyStage(repo, FakeClassifyLLM(fail=True), AutoReviewHook())
    res = stage.run(_make_subject())

    assert res.failed == 1
    assert len(res.errors) == 1
    assert len(repo.list_problems("kdp", ProblemStatus.EXTRACTED)) == 1
    repo.close()