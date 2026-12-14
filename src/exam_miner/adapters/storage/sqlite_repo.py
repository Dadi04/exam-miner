from datetime import datetime
import json
from pathlib import Path
import sqlite3

from exam_miner.core.models import Classification, ExamFile, Problem
from exam_miner.core.states import DataSource, ProblemStatus

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS exams (
    id TEXT PRIMARY KEY,
    subject_id TEXT NOT NULL,
    file_path TEXT NOT NULL,
    file_hash TEXT NOT NULL UNIQUE,
    exam_type TEXT NOT NULL,
    year INTEGER,
    term TEXT,
    processed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS problems (
    id TEXT PRIMARY KEY,
    exam_id TEXT NOT NULL REFERENCES exams(id),
    subject_id TEXT NOT NULL,
    number INTEGER NOT NULL,
    part TEXT,
    points REAL,
    text TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS classifications (
    problem_id TEXT PRIMARY KEY REFERENCES problems(id),
    area_id TEXT NOT NULL,
    subarea_id TEXT NOT NULL,
    tags TEXT NOT NULL,
    confidence REAL NOT NULL,
    reasoning TEXT NOT NULL,
    source TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

class SQLiteRepository:
    def __init__(self, db_path: Path) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON;")
        self._conn.execute("PRAGMA journal_mode = WAL;")
        self._conn.executescript(SCHEMA_SQL)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def save_exam(self, exam: ExamFile) -> None:
        self._conn.execute(
            """
            INSERT OR IGNORE INTO exams (id, subject_id, file_path, file_hash, exam_type, year, term, processed, created_at) 
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (exam.id, exam.subject_id, exam.file_path, exam.file_hash, exam.exam_type, exam.year, exam.term, int(exam.processed), exam.created_at.isoformat()),
        )
        self._conn.commit()

    def get_exam_by_hash(self, file_hash: str) -> ExamFile | None:
        row = self._conn.execute(
            "SELECT * FROM exams WHERE file_hash = ?", (file_hash, )
        ).fetchone()
        return self._row_to_exam(row) if row else None

    def list_unprocessed_exams(self, subject_id: str, limit: int | None = None) -> list[ExamFile]:
        sql = "SELECT * FROM exams WHERE subject_id = ? AND processed = 0 ORDER BY year DESC, term, file_path"
        params: list[object] = [subject_id]
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_exam(r) for r in rows]

    def mark_exam_processed(self, exam_id: str) -> None:
        self._conn.execute("UPDATE exams SET processed = 1 WHERE id = ?", (exam_id, ))
        self._conn.commit()

    def save_problems(self, problems: list[Problem]) -> None:
        stmt = "INSERT OR IGNORE INTO problems (id, exam_id, subject_id, number, part, points, text, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
        problems_tuple = []
        for problem in problems:
            problems_tuple.append((problem.id, problem.exam_id, problem.subject_id, 
                                   problem.number, problem.part, problem.points, 
                                   problem.text, problem.status, problem.created_at.isoformat()))
        self._conn.executemany(stmt, problems_tuple)
        self._conn.commit()

    def list_problems(self, subject_id: str, status: ProblemStatus | None = None, limit: int | None = None) -> list[Problem]: 
        sql = "SELECT * FROM problems WHERE subject_id = ?"
        params: list[object] = [subject_id]
        if status is not None:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY number ASC"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_problem(r) for r in rows]

    def update_problem_status(self, problem_id: str, status: ProblemStatus) -> None: 
        self._conn.execute("UPDATE problems SET status = ? WHERE id = ?", (status, problem_id, ))
        self._conn.commit()

    def save_classification(self, classification: Classification) -> None: 
        stmt = """
            INSERT INTO classifications (problem_id, area_id, subarea_id, tags, confidence, reasoning, source, updated_at) 
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(problem_id) DO UPDATE SET
                area_id = excluded.area_id,
                subarea_id = excluded.subarea_id,
                tags = excluded.tags,
                confidence = excluded.confidence,
                reasoning = excluded.reasoning,
                source = excluded.source,
                updated_at = excluded.updated_at
            """
        self._conn.execute(stmt, (classification.problem_id, classification.area_id, classification.subarea_id, 
                                  json.dumps(classification.tags), classification.confidence, classification.reasoning, 
                                  classification.source, classification.updated_at.isoformat()))
        self._conn.commit()

    def get_classification(self, problem_id: str) -> Classification | None: 
        sql = "SELECT * FROM classifications WHERE problem_id = ?"
        row = self._conn.execute(sql, (problem_id, )).fetchone()
        return self._row_to_classification(row) if row else None

    def list_classified_problems(self, subject_id: str, limit: int | None = None) -> list[tuple[Problem, Classification, ExamFile]]: 
        sql = """
            SELECT
                p.id AS p_id, 
                p.exam_id AS p_exam_id, 
                p.subject_id AS p_subject_id,
                p.number AS p_number, 
                p.part AS p_part, 
                p.points AS p_points,
                p.text AS p_text, 
                p.status AS p_status, 
                p.created_at AS p_created_at,

                c.area_id AS c_area_id, 
                c.subarea_id AS c_subarea_id, 
                c.tags AS c_tags,
                c.confidence AS c_confidence, 
                c.reasoning AS c_reasoning,
                c.source AS c_source, 
                c.updated_at AS c_updated_at,
                
                e.id AS e_id, 
                e.file_path AS e_file_path, 
                e.file_hash AS e_file_hash,
                e.exam_type AS e_exam_type, 
                e.year AS e_year, 
                e.term AS e_term,
                e.processed AS e_processed, 
                e.created_at AS e_created_at
            FROM problems p
            JOIN classifications c ON p.id = c.problem_id
            JOIN exams e ON p.exam_id = e.id
            WHERE p.subject_id = ?
            ORDER BY e.year ASC, e.term ASC, p.number ASC
            """
        params: list[object] = [subject_id]
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
            
        rows = self._conn.execute(sql, params).fetchall()
        result: list[tuple[Problem, Classification, ExamFile]] = []
        for r in rows:
            problem = Problem(
                id=r["p_id"],
                exam_id=r["p_exam_id"],
                subject_id=r["p_subject_id"],
                number=r["p_number"],
                part=r["p_part"],
                points=r["p_points"],
                text=r["p_text"],
                status=ProblemStatus(r["p_status"]),
                created_at=datetime.fromisoformat(r["p_created_at"]),
            )
            classification = Classification(
                problem_id=r["p_id"],
                area_id=r["c_area_id"],
                subarea_id=r["c_subarea_id"],
                tags=json.loads(r["c_tags"]),
                confidence=r["c_confidence"],
                reasoning=r["c_reasoning"],
                source=DataSource(r["c_source"]),
                updated_at=datetime.fromisoformat(r["c_updated_at"]),
            )
            exam = ExamFile(
                id=r["e_id"],
                subject_id=r["p_subject_id"],
                file_path=r["e_file_path"],
                file_hash=r["e_file_hash"],
                exam_type=r["e_exam_type"],
                year=r["e_year"],
                term=r["e_term"],
                processed=bool(r["e_processed"]),
                created_at=datetime.fromisoformat(r["e_created_at"]),
            )
            result.append((problem, classification, exam))
        return result
        
    @staticmethod
    def _row_to_exam(row: sqlite3.Row) -> ExamFile:
        return ExamFile(
            id = row["id"],
            subject_id = row["subject_id"],
            file_path = row["file_path"],
            file_hash = row["file_hash"],
            exam_type = row["exam_type"],
            year = row["year"],
            term = row["term"],
            processed = bool(row["processed"]),
            created_at = datetime.fromisoformat(row["created_at"]),
        )

    @staticmethod
    def _row_to_problem(row: sqlite3.Row) -> Problem:
        return Problem(
            id = row["id"],
            exam_id = row["exam_id"],
            subject_id = row["subject_id"],
            number = row["number"],
            part = row["part"],
            points = row["points"],
            text = row["text"],
            status = row["status"],
            created_at = row["created_at"],
        )
    
    @staticmethod
    def _row_to_classification(row: sqlite3.Row) -> Classification:
        return Classification(
            problem_id = row["problem_id"],
            area_id = row["area_id"],
            subarea_id = row["subarea_id"],
            tags = json.loads(row["tags"]),
            confidence = row["confidence"],
            reasoning = row["reasoning"],
            source = row["source"],
            updated_at = row["updated_at"],
        )

