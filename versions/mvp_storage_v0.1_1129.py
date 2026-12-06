"""SQLite persistence for the local-first MVP skeleton.

No third-party database driver is required. Every request opens a short-lived
connection, which keeps the threading HTTP server simple and safe.
"""

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterator, List, Tuple

from ris_parser import dedupe_key, normalize_doi, title_year_key


class NotFoundError(LookupError):
    """Raised when a requested project or paper does not exist."""


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _json_list(value: str) -> List[str]:
    try:
        parsed = json.loads(value or "[]")
    except (TypeError, ValueError):
        return []
    if not isinstance(parsed, list):
        return []
    return [str(item) for item in parsed]


class Database:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.db_path.parent.chmod(0o700)
        except OSError:
            pass
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.db_path), timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    @contextmanager
    def session(self) -> Iterator[sqlite3.Connection]:
        """Open a transaction-scoped connection and always close it."""
        connection = self.connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.session() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    research_question TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS papers (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                    title TEXT NOT NULL,
                    authors_json TEXT NOT NULL DEFAULT '[]',
                    year TEXT NOT NULL DEFAULT '',
                    journal TEXT NOT NULL DEFAULT '',
                    abstract_text TEXT NOT NULL DEFAULT '',
                    keywords_json TEXT NOT NULL DEFAULT '[]',
                    doi TEXT NOT NULL DEFAULT '',
                    source_type TEXT NOT NULL DEFAULT 'RIS',
                    source_filename TEXT NOT NULL DEFAULT '',
                    missing_abstract INTEGER NOT NULL DEFAULT 0,
                    dedupe_key TEXT NOT NULL,
                    title_year_key TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    UNIQUE(project_id, dedupe_key)
                );

                CREATE INDEX IF NOT EXISTS idx_papers_project
                    ON papers(project_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_papers_project_missing
                    ON papers(project_id, missing_abstract);
                """
            )
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(papers)").fetchall()
            }
            if "title_year_key" not in columns:
                connection.execute(
                    "ALTER TABLE papers ADD COLUMN title_year_key TEXT NOT NULL DEFAULT ''"
                )
            connection.execute("PRAGMA user_version = 1")
        try:
            self.db_path.chmod(0o600)
        except OSError:
            pass

    def health(self) -> bool:
        with self.session() as connection:
            row = connection.execute("SELECT 1 AS ok").fetchone()
        return bool(row and row["ok"] == 1)

    # ------------------------------------------------------------------
    # Projects
    # ------------------------------------------------------------------
    def _project_row(self, connection: sqlite3.Connection, project_id: str):
        row = connection.execute(
            """
            SELECT p.*,
                   (SELECT COUNT(*) FROM papers x WHERE x.project_id = p.id)
                       AS paper_count,
                   (SELECT COUNT(*) FROM papers x
                     WHERE x.project_id = p.id AND x.missing_abstract = 1)
                       AS missing_abstract_count
            FROM projects p
            WHERE p.id = ?
            """,
            (project_id,),
        ).fetchone()
        if not row:
            raise NotFoundError("项目不存在。")
        return self._project_dict(row)

    @staticmethod
    def _project_dict(row: sqlite3.Row) -> Dict:
        return {
            "id": row["id"],
            "name": row["name"],
            "topic": row["topic"],
            "research_question": row["research_question"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "paper_count": row["paper_count"],
            "missing_abstract_count": row["missing_abstract_count"],
        }

    def list_projects(self) -> List[Dict]:
        with self.session() as connection:
            rows = connection.execute(
                """
                SELECT p.*,
                       (SELECT COUNT(*) FROM papers x WHERE x.project_id = p.id)
                           AS paper_count,
                       (SELECT COUNT(*) FROM papers x
                         WHERE x.project_id = p.id AND x.missing_abstract = 1)
                           AS missing_abstract_count
                FROM projects p
                ORDER BY p.updated_at DESC, p.created_at DESC
                """
            ).fetchall()
        return [self._project_dict(row) for row in rows]

    def create_project(
        self, name: str, topic: str, research_question: str
    ) -> Dict:
        project_id = uuid.uuid4().hex
        now = utc_now()
        with self.session() as connection:
            connection.execute(
                """
                INSERT INTO projects
                    (id, name, topic, research_question, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (project_id, name, topic, research_question, now, now),
            )
        return self.get_project(project_id)

    def get_project(self, project_id: str) -> Dict:
        with self.session() as connection:
            return self._project_row(connection, project_id)

    def update_project(self, project_id: str, fields: Dict[str, str]) -> Dict:
        allowed = {"name", "topic", "research_question"}
        updates = {key: value for key, value in fields.items() if key in allowed}
        if not updates:
            raise ValueError("没有可更新的项目字段。")
        now = utc_now()
        assignments = ", ".join("%s = ?" % key for key in updates)
        params = list(updates.values()) + [now, project_id]
        with self.session() as connection:
            cursor = connection.execute(
                "UPDATE projects SET %s, updated_at = ? WHERE id = ?" % assignments,
                params,
            )
            if cursor.rowcount == 0:
                raise NotFoundError("项目不存在。")
            return self._project_row(connection, project_id)

    # ------------------------------------------------------------------
    # Papers
    # ------------------------------------------------------------------
    @staticmethod
    def _paper_dict(row: sqlite3.Row) -> Dict:
        return {
            "id": row["id"],
            "project_id": row["project_id"],
            "title": row["title"],
            "authors": _json_list(row["authors_json"]),
            "year": row["year"],
            "journal": row["journal"],
            "abstract": row["abstract_text"],
            "keywords": _json_list(row["keywords_json"]),
            "doi": row["doi"],
            "source_type": row["source_type"],
            "source_filename": row["source_filename"],
            "missing_abstract": bool(row["missing_abstract"]),
            "created_at": row["created_at"],
        }

    def add_papers(
        self, project_id: str, candidates: List[Dict]
    ) -> Tuple[int, int]:
        """Insert parsed papers, ignoring duplicates. Return (new, duplicate).

        DOI is the primary key for deduplication. When one record has no DOI,
        its normalized title + year is also checked against DOI-bearing records
        so the same paper is not counted twice.
        """
        now = utc_now()
        inserted = 0
        duplicates = 0
        with self.session() as connection:
            self._project_row(connection, project_id)
            existing = connection.execute(
                "SELECT title, year, doi, title_year_key FROM papers WHERE project_id = ?",
                (project_id,),
            ).fetchall()
            existing_dois = set()
            title_year_dois: Dict[str, List[str]] = {}
            for row in existing:
                doi = normalize_doi(row["doi"]) if row["doi"] else ""
                ty_key = row["title_year_key"] or title_year_key(
                    row["title"], row["year"]
                )
                if doi:
                    existing_dois.add(doi)
                if ty_key:
                    title_year_dois.setdefault(ty_key, []).append(doi)

            for candidate in candidates:
                doi = normalize_doi(candidate.get("doi", ""))
                ty_key = title_year_key(
                    candidate.get("title", ""), candidate.get("year", "")
                )
                is_duplicate = False
                if doi:
                    if doi in existing_dois:
                        is_duplicate = True
                    elif ty_key and any(
                        existing_doi == ""
                        for existing_doi in title_year_dois.get(ty_key, [])
                    ):
                        is_duplicate = True
                elif ty_key and ty_key in title_year_dois:
                    is_duplicate = True

                if is_duplicate:
                    duplicates += 1
                    continue

                key = dedupe_key(
                    candidate.get("title", ""),
                    candidate.get("year", ""),
                    doi,
                )
                cursor = connection.execute(
                    """
                    INSERT OR IGNORE INTO papers
                        (id, project_id, title, authors_json, year, journal,
                         abstract_text, keywords_json, doi, source_type,
                         source_filename, missing_abstract, dedupe_key,
                         title_year_key, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        uuid.uuid4().hex,
                        project_id,
                        candidate["title"],
                        json.dumps(
                            candidate.get("authors", []), ensure_ascii=False
                        ),
                        candidate.get("year", ""),
                        candidate.get("journal", ""),
                        candidate.get("abstract", ""),
                        json.dumps(
                            candidate.get("keywords", []), ensure_ascii=False
                        ),
                        doi,
                        candidate.get("source_type", "RIS"),
                        candidate.get("source_filename", ""),
                        1 if candidate.get("missing_abstract") else 0,
                        key,
                        ty_key,
                        now,
                    ),
                )
                if cursor.rowcount:
                    inserted += 1
                    if doi:
                        existing_dois.add(doi)
                    if ty_key:
                        title_year_dois.setdefault(ty_key, []).append(doi)
                else:
                    duplicates += 1
            connection.execute(
                "UPDATE projects SET updated_at = ? WHERE id = ?",
                (now, project_id),
            )
        return inserted, duplicates

    def list_papers(
        self, project_id: str, query: str = "", filter_name: str = "all"
    ) -> Dict:
        if filter_name not in {"all", "missing_abstract", "with_doi"}:
            raise ValueError("未知的文献筛选条件。")

        conditions = ["project_id = ?"]
        params: List[str] = [project_id]

        if query:
            escaped = (
                query.replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
            )
            pattern = "%" + escaped + "%"
            search_fields = [
                "title",
                "authors_json",
                "year",
                "journal",
                "abstract_text",
                "keywords_json",
                "doi",
            ]
            conditions.append(
                "("
                + " OR ".join(
                    "%s LIKE ? ESCAPE '\\'" % field for field in search_fields
                )
                + ")"
            )
            params.extend([pattern] * len(search_fields))

        if filter_name == "missing_abstract":
            conditions.append("missing_abstract = 1")
        elif filter_name == "with_doi":
            conditions.append("doi <> ''")

        where = " AND ".join(conditions)
        with self.session() as connection:
            self._project_row(connection, project_id)
            rows = connection.execute(
                """
                SELECT * FROM papers
                WHERE %s
                ORDER BY created_at DESC, rowid DESC
                """ % where,
                params,
            ).fetchall()
            stats = connection.execute(
                """
                SELECT COUNT(*) AS total,
                       SUM(CASE WHEN missing_abstract = 1 THEN 1 ELSE 0 END)
                           AS missing_abstract,
                       SUM(CASE WHEN doi <> '' THEN 1 ELSE 0 END) AS with_doi
                FROM papers
                WHERE project_id = ?
                """,
                (project_id,),
            ).fetchone()

        return {
            "items": [self._paper_dict(row) for row in rows],
            "total": stats["total"] or 0,
            "missing_abstract": stats["missing_abstract"] or 0,
            "with_doi": stats["with_doi"] or 0,
            "filtered_total": len(rows),
            "query": query,
            "filter": filter_name,
        }

    def get_paper(self, project_id: str, paper_id: str) -> Dict:
        with self.session() as connection:
            self._project_row(connection, project_id)
            row = connection.execute(
                "SELECT * FROM papers WHERE id = ? AND project_id = ?",
                (paper_id, project_id),
            ).fetchone()
        if not row:
            raise NotFoundError("文献不存在。")
        return self._paper_dict(row)

    def delete_paper(self, project_id: str, paper_id: str) -> None:
        now = utc_now()
        with self.session() as connection:
            self._project_row(connection, project_id)
            cursor = connection.execute(
                "DELETE FROM papers WHERE id = ? AND project_id = ?",
                (paper_id, project_id),
            )
            if cursor.rowcount == 0:
                raise NotFoundError("文献不存在。")
            connection.execute(
                "UPDATE projects SET updated_at = ? WHERE id = ?",
                (now, project_id),
            )
