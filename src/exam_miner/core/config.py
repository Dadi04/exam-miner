from pathlib import Path
import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class SubareaConfig(BaseModel):
    id: str
    name: str
    description: str = ""

class AreaConfig(BaseModel):
    id: str
    name: str
    subareas: list[SubareaConfig]

class SubjectPaths(BaseModel):
    exams: list[str]
    exclude_patterns: list[str] = Field(default_factory=list)
    solutions: list[str] = Field(default_factory=list)
    materials: list[str] = Field(default_factory=list)

class SubjectConfig(BaseModel):
    id: str
    name: str
    subtitle: str = ""
    authors: str = ""
    date: str = ""
    language: str = "sr"
    confidence_threshold: float = Field(default=0.80, ge=0.0, le=1.0)
    paths: SubjectPaths
    hierarchy: list[AreaConfig]

    def valid_pairs(self) -> set[tuple[str, str]]:
        return {
            (area.id, sub.id)
            for area in self.hierarchy
            for sub in area.subareas
        }

class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""
    gemini_extract_model: str = "gemini-3.5-flash-lite"
    gemini_classify_model: str = "gemini-3.5-flash-lite"
    gemini_solve_model: str = "gemini-3.8-flash"

    gemini_extract_rpm: int = 10
    gemini_classify_rpm: int = 10
    gemini_solve_rpm: int = 5

    data_dir: Path = Path("data")

def load_subject_config(subject_path: Path) -> SubjectConfig:
    with subject_path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    return SubjectConfig.model_validate(raw)
