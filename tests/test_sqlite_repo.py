from pathlib import Path

from exam_miner.adapters.storage.sqlite_repo import SQLiteRepository
from exam_miner.core.models import Classification, ExamFile, Problem
from exam_miner.core.states import DataSource, ProblemStatus

def test_exam_lifecycle(tmp_path: Path) -> None:
    repo = SQLiteRepository(tmp_path / "test.db")
    exam = ExamFile(
        id="e1",
        subject_id="kdp",
        file_path="rokovi/2025-26/IR3KDP_2026_jan.pdf",
        file_hash="abc123",
        exam_type="rok",
        year=2026,
        term="jan",
    )

    repo.save_exam(exam)
    found = repo.get_exam_by_hash("abc123")
    assert found is not None
    assert found.id == "e1"
    assert found.processed is False

    assert len(repo.list_unprocessed_exams("kdp")) == 1

    repo.mark_exam_processed("e1")
    assert len(repo.list_unprocessed_exams("kdp")) == 0

    repo.close()

def test_problems_and_classification(tmp_path: Path) -> None:
    repo = SQLiteRepository(tmp_path / "test.db")
    exam = ExamFile(
        id="e1",
        subject_id="kdp",
        file_path="rokovi/2025-26/IR3KDP_2026_jan.pdf",
        file_hash="abc123",
        exam_type="rok",
        year=2026,
        term="jan",
    )
    repo.save_exam(exam)

    problem1 = Problem(
        id="p1",
        exam_id="e1",
        subject_id="kdp",
        number=1,
        part="I",
        points=20,
        text="This is problem number 1"
    )
    problem2 = Problem(
        id="p2",
        exam_id="e1",
        subject_id="kdp",
        number=2,
        part="I",
        points=20,
        text="This is problem number 2"
    )
    problem3 = Problem(
        id="p3",
        exam_id="e1",
        subject_id="kdp",
        number=3,
        part="I",
        points=12.5,
        text="This is problem number 3"
    )
    repo.save_problems([problem1, problem2, problem3])

    extracted_problems = repo.list_problems("kdp", ProblemStatus.EXTRACTED)
    assert len(extracted_problems) == 3

    classified_problems = repo.list_problems("kdp", ProblemStatus.CLASSIFIED)
    assert len(classified_problems) == 0

    repo.update_problem_status("p1", ProblemStatus.CLASSIFIED)
    updated_classified_problems = repo.list_problems("kdp", ProblemStatus.CLASSIFIED)
    assert len(updated_classified_problems) == 1
    assert updated_classified_problems[0].id == "p1"

    classification = Classification(
        problem_id="p1",
        area_id="semafori",
        subarea_id="raspodeljeni binarni semafori",
        tags=["a","b","c"],
        confidence=0.85,
        reasoning="random text",
    )
    repo.save_classification(classification)

    problem_classification = repo.get_classification("p1")
    assert problem_classification.problem_id == "p1"
    assert problem_classification.source == DataSource.AI

    classification.source = DataSource.HUMAN
    classification.subarea_id = "stafetna palica"
    repo.save_classification(classification)

    updated_classification = repo.get_classification("p1")
    assert updated_classification.problem_id == "p1"
    assert updated_classification.source == DataSource.HUMAN
    assert updated_classification.subarea_id == "stafetna palica"

    list_tuple = repo.list_classified_problems("kdp")
    assert len(list_tuple) > 0
    assert list_tuple[0][0].id == "p1"
    assert list_tuple[0][1].problem_id == "p1"
    assert list_tuple[0][2].id == "e1"

    assert len(repo.list_problems("kdp")) == 3

    repo.close()