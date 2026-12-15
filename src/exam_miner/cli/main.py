from pathlib import Path
from rich.console import Console
from rich.table import Table
import typer

from exam_miner.adapters.extractors.page_loader import PageImageLoader
from exam_miner.adapters.interaction.auto_hook import AutoReviewHook
from exam_miner.adapters.llm.gemini import GeminiLLMProvider
from exam_miner.adapters.renderers.typst_renderer import TypstRenderer
from exam_miner.adapters.storage.sqlite_repo import SQLiteRepository
from exam_miner.core.config import AppSettings, SubjectConfig, load_subject_config
from exam_miner.core.states import ProblemStatus
from exam_miner.pipeline.classify import ClassifyStage
from exam_miner.pipeline.extract import ExtractStage
from exam_miner.pipeline.ingest import IngestStage
from exam_miner.pipeline.render import RenderStage

settings = AppSettings()
console = Console()
app = typer.Typer(help="Exam Miner - extract, classify and compile exam problems.")

def _load_subject(subject: str) -> SubjectConfig:
    if '/' in subject:
        return load_subject_config(Path(subject))
    path = Path("subjects") / f"{subject}.yaml"
    return load_subject_config(path)    

def _open_repo(subject_id: str) -> SQLiteRepository:
    return SQLiteRepository(settings.data_dir / f"{subject_id}.db")

@app.command()
def ingest(subject: str):
    subject_cfg = _load_subject(subject)
    repo = _open_repo(subject_cfg.id)

    res = IngestStage(repo).run(subject_cfg)

    print(f"exams added: {res.added}, exams skipped: {res.skipped}")
    repo.close()

@app.command()
def extract(subject: str, limit: int | None = typer.Option(None, help="Max exams to process")):
    subject_cfg = _load_subject(subject)
    repo = _open_repo(subject_cfg.id)

    extractor = PageImageLoader()
    llm = GeminiLLMProvider(settings.gemini_api_key, settings.gemini_extract_model, settings.gemini_classify_model, settings.gemini_extract_rpm, settings.gemini_classify_rpm)
    res = ExtractStage(repo, extractor, llm).run(subject_cfg, limit=limit)

    print(f"exams processed: {res.exams_processed}, exams failed: {res.exams_failed}, problems extracted: {res.problems_extracted}")
    for e in res.errors:
        print(e)

    repo.close()

@app.command()
def classify(subject: str, limit: int | None = typer.Option(None, help="Max problems to classify"), batch_size: int = typer.Option(10, help="Problems per LLM request")):
    subject_cfg = _load_subject(subject)
    repo = _open_repo(subject_cfg.id)

    llm = GeminiLLMProvider(settings.gemini_api_key, settings.gemini_extract_model, settings.gemini_classify_model, settings.gemini_extract_rpm, settings.gemini_classify_rpm)
    hook = AutoReviewHook()
    res = ClassifyStage(repo, llm, hook).run(subject_cfg, limit, batch_size)

    print(f"problems approved: {res.approved}, problems failed: {res.failed}, problems skipped: {res.skipped}, review needed for: {res.needs_review} problems")
    for e in res.errors:
        print(e)

    repo.close()

@app.command()
def render(subject: str, output: Path | None = typer.Option(None, help="Output PDF path")):
    subject_cfg = _load_subject(subject)
    repo = _open_repo(subject_cfg.id)

    renderer = TypstRenderer()
    output_path = output or (settings.data_dir / f"{subject_cfg.id}_problems.pdf")
    res = RenderStage(repo, renderer).run(subject_cfg, output_path)

    print(f"problems rendered: {res.problem_count} to pdf on: {res.output_path}")

    repo.close()

@app.command()
def status(subject: str):
    subject_cfg = _load_subject(subject)
    repo = _open_repo(subject_cfg.id)

    unprocessed_exams = repo.list_unprocessed_exams(subject)
    extracted_problems = repo.list_problems(subject, ProblemStatus.EXTRACTED)
    approved_problems = repo.list_problems(subject, ProblemStatus.CLASSIFICATION_APPROVED)
    needs_review_problems = repo.list_problems(subject, ProblemStatus.NEEDS_CLASSIFICATION_REVIEW)

    table = Table(title=f"Status: {subject_cfg.name}")
    table.add_column("Item", style="cyan")
    table.add_column("Number", justify="right", style="bold")

    table.add_row("Unprocessed exams", str(len(unprocessed_exams)))
    table.add_row("Extracted problems", str(len(extracted_problems)))
    table.add_row("Approved problems", str(len(approved_problems)))
    table.add_row("Problems for manual review", str(len(needs_review_problems)))

    console.print(table)