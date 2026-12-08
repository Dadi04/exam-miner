import hashlib
import re
from pathlib import Path
from pydantic import BaseModel

from exam_miner.ports.storage import StorageRepository
from exam_miner.core.config import SubjectConfig
from exam_miner.core.models import ExamFile

SUPPORTED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
EXAM_TERMS = {"jan", "feb", "mart", "april", "maj", "jun", "jul", "avg", "sep", "okt", "nov", "dec", "apsolventski_rok", "predrok", "jul1", "sep1", "sep2", "okt1", "okt2", "okt3"}
MID_TERMS = {"K1", "K2", "K"}

class IngestResult(BaseModel):
    added: int = 0
    skipped: int = 0

class IngestStage():
    _storage: StorageRepository

    def __init__(self, storage: StorageRepository):
        self._storage = storage

    def run(self, subject: SubjectConfig, root_dir: Path = Path(".")) -> IngestResult:
        added = 0
        skipped = 0

        for exam_dir in subject.paths.exams:
            folder = root_dir / exam_dir
            if not folder.exists():
                continue
            for path in folder.rglob("*"):
                if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                    continue
                rel_path = path.relative_to(root_dir)
                if self._is_excluded(rel_path, subject.paths.exclude_patterns):
                    continue
                file_hash = self._sha256(path)
                if self._storage.get_exam_by_hash(file_hash):
                    skipped += 1
                    continue
                exam_type, year, term = self._parse_metadata(rel_path)
                exam = ExamFile(
                    id=file_hash[:12], 
                    subject_id=subject.id, 
                    file_path=rel_path.as_posix(), 
                    file_hash=file_hash, 
                    exam_type=exam_type, 
                    year=year, 
                    term=term
                )
                self._storage.save_exam(exam)
                added += 1
        return IngestResult(added=added, skipped=skipped)

    @staticmethod
    def _is_excluded(rel_path: Path, patterns: list[str]) -> bool:
        return any(rel_path.full_match(p) for p in patterns)

    @staticmethod
    def _sha256(path: Path) -> str:
        data = path.read_bytes()
        return hashlib.sha256(data).hexdigest()

    @staticmethod
    def _parse_metadata(rel_path: Path) -> tuple[str, int | None, str | None]:
        stem = rel_path.stem
        match = re.search(r"((?:19|20)\d{2})(?:[_-](.+))?", stem) # temporary
        if match:
            year = int(match.group(1))
            term = match.group(2)
            if term in MID_TERMS:
                exam_type = "kolokvijum"
            elif term in EXAM_TERMS:
                exam_type = "rok"
            else:
                exam_type = "nepoznato"
            return (exam_type, year, term)
        return ("nepoznato", None, None)

