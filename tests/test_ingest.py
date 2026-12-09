from pathlib import Path
import pytest

from exam_miner.pipeline.ingest import IngestStage, IngestResult
from exam_miner.core.config import SubjectConfig, SubjectPaths
from exam_miner.adapters.storage.sqlite_repo import SQLiteRepository

@pytest.mark.parametrize(
        ("rel_path", "expected"),
        [
            (Path("kolokvijumi/rti/IR3KDP_2024_K.pdf"), ("kolokvijum", 2024, "K")),
            (Path("rokovi/2023-24/IR3KDP_2024_jan.pdf"), ("rok", 2024, "jan")),
            (Path("rokovi/random_file.pdf"), ("nepoznato", None, None)),
            (Path("rokovi/2024-25/KDP_2025_jul1.pdf"), ("rok", 2025, "jul1")),
        ]
)
def test_parse_metadata(rel_path: Path, expected: tuple[str, int | None, str | None]) -> None:
    assert IngestStage._parse_metadata(rel_path) == expected

def test_ingest_skips_excluded_and_duplicates(tmp_path: Path) -> None:
    p1 = tmp_path / "rokovi" / "IR3KDP_2024_jan.pdf"
    p1.parent.mkdir(parents=True, exist_ok=True)
    p1.write_bytes(b"pdf 1")

    p2 = tmp_path / "kolokvijumi" / "IR3KDP_2024_K.pdf"
    p2.parent.mkdir(parents=True, exist_ok=True)
    p2.write_bytes(b"pdf 2")

    p3 = tmp_path / "rokovi" / "resenja" / "resenje.pdf"
    p3.parent.mkdir(parents=True, exist_ok=True)
    p3.write_bytes(b"pdf 3")

    p4 = tmp_path / "rokovi" / "kod.c"
    p4.parent.mkdir(parents=True, exist_ok=True)
    p4.write_bytes(b"int main(){}")

    p5 = tmp_path / "kolokvijumi" / "IR3KDP_2025_K.pdf"
    p5.parent.mkdir(parents=True, exist_ok=True)
    p5.write_bytes(b"pdf 2")

    cfg = SubjectConfig(
        id="kdp",
        name="kdp",
        paths=SubjectPaths(
            exams=["rokovi", "kolokvijumi"],
            exclude_patterns=["**/resenja/**"],
        ),
        hierarchy=[]
    )
    repo = SQLiteRepository(tmp_path / "test.db")
    stage = IngestStage(repo)
    result = stage.run(cfg, tmp_path)

    assert result.added == 2
    assert result.skipped == 1

    repo.close()