from datetime import datetime, timezone
from pydantic import BaseModel, Field

from exam_miner.core.states import ProblemStatus, DataSource

def _utc_now() -> datetime:
    return datetime.now(timezone.utc)

class ExamFile(BaseModel):
    id: str
    subject_id: str
    file_path: str
    file_hash: str
    exam_type: str # "kolokvijum", "rok"
    year: int | None = None
    term: str | None = None # "jan", "feb", "K", etc
    processed: bool = False
    created_at: datetime = Field(default_factory=_utc_now)

class ExtractedProblemDraft(BaseModel):
    number: int
    part: str | None = None # "K", "I"
    points: float | None = None
    text: str

class Problem(BaseModel):
    id: str
    exam_id: str
    subject_id: str
    number: int
    part: str | None = None
    points: float | None = None
    text: str
    status: ProblemStatus = ProblemStatus.EXTRACTED
    created_at: datetime = Field(default_factory=_utc_now)

class Classification(BaseModel):
    problem_id: str
    area_id: str
    subarea_id: str
    tags: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str = ""
    source: DataSource = DataSource.AI
    updated_at: datetime = Field(default_factory=_utc_now)
