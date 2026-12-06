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
from typing import Dict, Iterator, List, Optional, Tuple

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

                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS privacy_consent (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    policy_version TEXT NOT NULL,
                    accepted_at TEXT NOT NULL,
                    revoked_at TEXT,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS analysis_runs (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    prompt_version TEXT NOT NULL,
                    is_stub INTEGER NOT NULL DEFAULT 0,
                    scope TEXT NOT NULL,
                    status TEXT NOT NULL,
                    total_papers INTEGER NOT NULL DEFAULT 0,
                    success_count INTEGER NOT NULL DEFAULT 0,
                    low_confidence_count INTEGER NOT NULL DEFAULT 0,
                    failure_count INTEGER NOT NULL DEFAULT 0,
                    input_tokens INTEGER NOT NULL DEFAULT 0,
                    output_tokens INTEGER NOT NULL DEFAULT 0,
                    cost_estimate REAL,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    error_message TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS paper_dimensions (
                    paper_id TEXT PRIMARY KEY
                        REFERENCES papers(id) ON DELETE CASCADE,
                    project_id TEXT NOT NULL
                        REFERENCES projects(id) ON DELETE CASCADE,
                    run_id TEXT REFERENCES analysis_runs(id) ON DELETE SET NULL,
                    dimensions_json TEXT NOT NULL,
                    source TEXT NOT NULL,
                    is_stub INTEGER NOT NULL DEFAULT 0,
                    model TEXT NOT NULL DEFAULT '',
                    prompt_version TEXT NOT NULL DEFAULT '',
                    analysis_status TEXT NOT NULL DEFAULT 'low_confidence',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS dimension_history (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL
                        REFERENCES projects(id) ON DELETE CASCADE,
                    paper_id TEXT NOT NULL
                        REFERENCES papers(id) ON DELETE CASCADE,
                    run_id TEXT,
                    old_json TEXT,
                    new_json TEXT NOT NULL,
                    changed_by TEXT NOT NULL,
                    reason TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS llm_audit (
                    id TEXT PRIMARY KEY,
                    project_id TEXT,
                    run_id TEXT,
                    operation TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    prompt_version TEXT NOT NULL,
                    is_stub INTEGER NOT NULL DEFAULT 0,
                    success INTEGER NOT NULL DEFAULT 0,
                    input_summary TEXT NOT NULL DEFAULT '',
                    output_summary TEXT NOT NULL DEFAULT '',
                    prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    completion_tokens INTEGER NOT NULL DEFAULT 0,
                    cost_estimate REAL,
                    error_message TEXT NOT NULL DEFAULT '',
                    duration_ms INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_papers_project
                    ON papers(project_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_papers_project_missing
                    ON papers(project_id, missing_abstract);
                CREATE INDEX IF NOT EXISTS idx_dimensions_project
                    ON paper_dimensions(project_id, updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_dimension_history
                    ON dimension_history(project_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_analysis_runs_project
                    ON analysis_runs(project_id, started_at DESC);
                CREATE INDEX IF NOT EXISTS idx_llm_audit_created
                    ON llm_audit(created_at DESC);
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
            connection.execute("PRAGMA user_version = 2")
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
                       AS missing_abstract_count,
                   (SELECT COUNT(*) FROM paper_dimensions d
                     WHERE d.project_id = p.id) AS analyzed_count,
                   (SELECT COUNT(*) FROM paper_dimensions d
                     WHERE d.project_id = p.id
                       AND d.analysis_status = 'low_confidence')
                       AS low_confidence_count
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
            "analyzed_count": row["analyzed_count"],
            "low_confidence_count": row["low_confidence_count"],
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
                           AS missing_abstract_count,
                       (SELECT COUNT(*) FROM paper_dimensions d
                         WHERE d.project_id = p.id) AS analyzed_count,
                       (SELECT COUNT(*) FROM paper_dimensions d
                         WHERE d.project_id = p.id
                           AND d.analysis_status = 'low_confidence')
                           AS low_confidence_count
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

    # ------------------------------------------------------------------
    # LLM settings and privacy consent
    # ------------------------------------------------------------------
    def get_settings_raw(self) -> Dict[str, str]:
        with self.session() as connection:
            rows = connection.execute("SELECT key, value FROM app_settings").fetchall()
        return {row["key"]: row["value"] for row in rows}

    def save_settings_raw(self, settings: Dict) -> None:
        now = utc_now()
        with self.session() as connection:
            for key, value in settings.items():
                if isinstance(value, bool):
                    stored = "true" if value else "false"
                elif value is None:
                    stored = ""
                else:
                    stored = str(value)
                connection.execute(
                    """
                    INSERT INTO app_settings (key, value, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET
                        value = excluded.value,
                        updated_at = excluded.updated_at
                    """,
                    (key, stored, now),
                )

    def get_consent(self) -> Dict:
        with self.session() as connection:
            row = connection.execute(
                "SELECT * FROM privacy_consent WHERE id = 1"
            ).fetchone()
        if not row:
            return {
                "accepted": False,
                "policy_version": "",
                "accepted_at": "",
                "revoked_at": "",
                "updated_at": "",
            }
        return {
            "accepted": bool(row["accepted_at"] and not row["revoked_at"]),
            "policy_version": row["policy_version"],
            "accepted_at": row["accepted_at"],
            "revoked_at": row["revoked_at"] or "",
            "updated_at": row["updated_at"],
        }

    def accept_consent(self, policy_version: str) -> Dict:
        now = utc_now()
        with self.session() as connection:
            connection.execute(
                """
                INSERT INTO privacy_consent
                    (id, policy_version, accepted_at, revoked_at, updated_at)
                VALUES (1, ?, ?, NULL, ?)
                ON CONFLICT(id) DO UPDATE SET
                    policy_version = excluded.policy_version,
                    accepted_at = excluded.accepted_at,
                    revoked_at = NULL,
                    updated_at = excluded.updated_at
                """,
                (policy_version, now, now),
            )
        return self.get_consent()

    def revoke_consent(self) -> Dict:
        now = utc_now()
        with self.session() as connection:
            connection.execute(
                """
                UPDATE privacy_consent
                SET revoked_at = ?, updated_at = ?
                WHERE id = 1 AND revoked_at IS NULL
                """,
                (now, now),
            )
        return self.get_consent()

    def monthly_cost_spend(self) -> float:
        month_prefix = datetime.now(timezone.utc).strftime("%Y-%m") + "%"
        with self.session() as connection:
            row = connection.execute(
                """
                SELECT COALESCE(SUM(cost_estimate), 0.0) AS total
                FROM llm_audit
                WHERE is_stub = 0 AND cost_estimate IS NOT NULL
                  AND created_at LIKE ?
                """,
                (month_prefix,),
            ).fetchone()
        return float(row["total"] or 0.0)

    # ------------------------------------------------------------------
    # Dimensions and revision history
    # ------------------------------------------------------------------
    @staticmethod
    def _json_object(value: str) -> Dict:
        try:
            parsed = json.loads(value or "{}")
        except (TypeError, ValueError):
            return {}
        return parsed if isinstance(parsed, dict) else {}

    @staticmethod
    def _dimension_record(row: sqlite3.Row) -> Dict:
        return {
            "paper_id": row["paper_id"],
            "project_id": row["project_id"],
            "run_id": row["run_id"],
            "dimensions": Database._json_object(row["dimensions_json"]),
            "source": row["source"],
            "is_stub": bool(row["is_stub"]),
            "model": row["model"],
            "prompt_version": row["prompt_version"],
            "analysis_status": row["analysis_status"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "paper": {
                "id": row["paper_id"],
                "title": row["paper_title"],
                "authors": _json_list(row["paper_authors_json"]),
                "year": row["paper_year"],
                "journal": row["paper_journal"],
                "abstract": row["paper_abstract_text"],
                "keywords": _json_list(row["paper_keywords_json"]),
                "doi": row["paper_doi"],
                "source_filename": row["paper_source_filename"],
                "missing_abstract": bool(row["paper_missing_abstract"]),
            },
        }

    _DIMENSION_SELECT = """
        SELECT d.*, p.title AS paper_title,
               p.authors_json AS paper_authors_json,
               p.year AS paper_year,
               p.journal AS paper_journal,
               p.abstract_text AS paper_abstract_text,
               p.keywords_json AS paper_keywords_json,
               p.doi AS paper_doi,
               p.source_filename AS paper_source_filename,
               p.missing_abstract AS paper_missing_abstract
        FROM paper_dimensions d
        JOIN papers p ON p.id = d.paper_id
    """

    def list_dimensions(self, project_id: str) -> List[Dict]:
        with self.session() as connection:
            self._project_row(connection, project_id)
            rows = connection.execute(
                self._DIMENSION_SELECT
                + " WHERE d.project_id = ? ORDER BY p.created_at DESC, p.rowid DESC",
                (project_id,),
            ).fetchall()
        return [self._dimension_record(row) for row in rows]

    def get_dimension(self, project_id: str, paper_id: str) -> Dict:
        with self.session() as connection:
            row = connection.execute(
                self._DIMENSION_SELECT
                + " WHERE d.project_id = ? AND d.paper_id = ?",
                (project_id, paper_id),
            ).fetchone()
        if not row:
            raise NotFoundError("该文献尚未产生四维标注。")
        return self._dimension_record(row)

    def save_dimension_result(
        self,
        project_id: str,
        paper_id: str,
        run_id: Optional[str],
        dimensions: Dict,
        analysis_status: str,
        source: str,
        is_stub: bool,
        model: str,
        prompt_version: str,
        changed_by: str,
        reason: str = "",
    ) -> Dict:
        now = utc_now()
        payload = json.dumps(dimensions, ensure_ascii=False, sort_keys=True)
        with self.session() as connection:
            self._project_row(connection, project_id)
            paper = connection.execute(
                "SELECT id FROM papers WHERE id = ? AND project_id = ?",
                (paper_id, project_id),
            ).fetchone()
            if not paper:
                raise NotFoundError("文献不存在。")
            previous = connection.execute(
                "SELECT * FROM paper_dimensions WHERE project_id = ? AND paper_id = ?",
                (project_id, paper_id),
            ).fetchone()

            if previous:
                connection.execute(
                    """
                    INSERT INTO dimension_history
                        (id, project_id, paper_id, run_id, old_json, new_json,
                         changed_by, reason, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        uuid.uuid4().hex,
                        project_id,
                        paper_id,
                        run_id or previous["run_id"],
                        previous["dimensions_json"],
                        payload,
                        changed_by,
                        reason,
                        now,
                    ),
                )
                connection.execute(
                    """
                    UPDATE paper_dimensions
                    SET run_id = ?, dimensions_json = ?, source = ?,
                        is_stub = ?, model = ?, prompt_version = ?,
                        analysis_status = ?, updated_at = ?
                    WHERE project_id = ? AND paper_id = ?
                    """,
                    (
                        run_id or previous["run_id"],
                        payload,
                        source,
                        1 if is_stub else 0,
                        model,
                        prompt_version,
                        analysis_status,
                        now,
                        project_id,
                        paper_id,
                    ),
                )
            else:
                connection.execute(
                    """
                    INSERT INTO paper_dimensions
                        (paper_id, project_id, run_id, dimensions_json, source,
                         is_stub, model, prompt_version, analysis_status,
                         created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        paper_id,
                        project_id,
                        run_id,
                        payload,
                        source,
                        1 if is_stub else 0,
                        model,
                        prompt_version,
                        analysis_status,
                        now,
                        now,
                    ),
                )
            connection.execute(
                "UPDATE projects SET updated_at = ? WHERE id = ?",
                (now, project_id),
            )
        return self.get_dimension(project_id, paper_id)

    def list_dimension_history(
        self, project_id: str, paper_id: Optional[str] = None, limit: int = 20
    ) -> List[Dict]:
        limit = max(1, min(int(limit), 100))
        with self.session() as connection:
            self._project_row(connection, project_id)
            if paper_id:
                rows = connection.execute(
                    """
                    SELECT * FROM dimension_history
                    WHERE project_id = ? AND paper_id = ?
                    ORDER BY created_at DESC, rowid DESC LIMIT ?
                    """,
                    (project_id, paper_id, limit),
                ).fetchall()
            else:
                rows = connection.execute(
                    """
                    SELECT * FROM dimension_history
                    WHERE project_id = ?
                    ORDER BY created_at DESC, rowid DESC LIMIT ?
                    """,
                    (project_id, limit),
                ).fetchall()
        return [
            {
                "id": row["id"],
                "project_id": row["project_id"],
                "paper_id": row["paper_id"],
                "run_id": row["run_id"],
                "old_dimensions": self._json_object(row["old_json"]),
                "new_dimensions": self._json_object(row["new_json"]),
                "changed_by": row["changed_by"],
                "reason": row["reason"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    # ------------------------------------------------------------------
    # Analysis runs
    # ------------------------------------------------------------------
    @staticmethod
    def _run_dict(row: sqlite3.Row) -> Dict:
        return {
            "id": row["id"],
            "project_id": row["project_id"],
            "provider": row["provider"],
            "model": row["model"],
            "prompt_version": row["prompt_version"],
            "is_stub": bool(row["is_stub"]),
            "scope": row["scope"],
            "status": row["status"],
            "total_papers": row["total_papers"],
            "success_count": row["success_count"],
            "low_confidence_count": row["low_confidence_count"],
            "failure_count": row["failure_count"],
            "input_tokens": row["input_tokens"],
            "output_tokens": row["output_tokens"],
            "cost_estimate": row["cost_estimate"],
            "started_at": row["started_at"],
            "finished_at": row["finished_at"],
            "error_message": row["error_message"],
        }

    def create_analysis_run(
        self,
        project_id: str,
        provider: str,
        model: str,
        prompt_version: str,
        is_stub: bool,
        scope: str,
        total_papers: int,
    ) -> str:
        run_id = uuid.uuid4().hex
        now = utc_now()
        with self.session() as connection:
            self._project_row(connection, project_id)
            connection.execute(
                """
                INSERT INTO analysis_runs
                    (id, project_id, provider, model, prompt_version, is_stub,
                     scope, status, total_papers, started_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'running', ?, ?)
                """,
                (
                    run_id,
                    project_id,
                    provider,
                    model,
                    prompt_version,
                    1 if is_stub else 0,
                    scope,
                    total_papers,
                    now,
                ),
            )
        return run_id

    def finish_analysis_run(
        self,
        run_id: str,
        status: str,
        success_count: int,
        low_confidence_count: int,
        failure_count: int,
        input_tokens: int,
        output_tokens: int,
        cost_estimate: Optional[float],
        error_message: str = "",
    ) -> Dict:
        now = utc_now()
        with self.session() as connection:
            cursor = connection.execute(
                """
                UPDATE analysis_runs
                SET status = ?, success_count = ?, low_confidence_count = ?,
                    failure_count = ?, input_tokens = ?, output_tokens = ?,
                    cost_estimate = ?, finished_at = ?, error_message = ?
                WHERE id = ?
                """,
                (
                    status,
                    success_count,
                    low_confidence_count,
                    failure_count,
                    input_tokens,
                    output_tokens,
                    cost_estimate,
                    now,
                    error_message,
                    run_id,
                ),
            )
            if cursor.rowcount == 0:
                raise NotFoundError("分析运行不存在。")
            row = connection.execute(
                "SELECT * FROM analysis_runs WHERE id = ?", (run_id,)
            ).fetchone()
        return self._run_dict(row)

    def get_analysis_run(self, run_id: str) -> Dict:
        with self.session() as connection:
            row = connection.execute(
                "SELECT * FROM analysis_runs WHERE id = ?", (run_id,)
            ).fetchone()
        if not row:
            raise NotFoundError("分析运行不存在。")
        return self._run_dict(row)

    def latest_analysis_run(self, project_id: str) -> Optional[Dict]:
        with self.session() as connection:
            self._project_row(connection, project_id)
            row = connection.execute(
                """
                SELECT * FROM analysis_runs
                WHERE project_id = ?
                ORDER BY started_at DESC, rowid DESC LIMIT 1
                """,
                (project_id,),
            ).fetchone()
        return self._run_dict(row) if row else None

    def get_analysis_state(self, project_id: str) -> Dict:
        with self.session() as connection:
            project = self._project_row(connection, project_id)
            rows = connection.execute(
                """
                SELECT analysis_status, COUNT(*) AS count
                FROM paper_dimensions WHERE project_id = ?
                GROUP BY analysis_status
                """,
                (project_id,),
            ).fetchall()
            last = connection.execute(
                """
                SELECT * FROM analysis_runs
                WHERE project_id = ?
                ORDER BY started_at DESC, rowid DESC LIMIT 1
                """,
                (project_id,),
            ).fetchone()
        status_counts = {row["analysis_status"]: row["count"] for row in rows}
        analyzed = sum(status_counts.values())
        return {
            "project_id": project_id,
            "paper_count": project["paper_count"],
            "analyzed_count": analyzed,
            "remaining_count": max(0, project["paper_count"] - analyzed),
            "verified_count": status_counts.get("verified", 0),
            "low_confidence_count": status_counts.get("low_confidence", 0),
            "manual_count": status_counts.get("manual", 0),
            "last_run": self._run_dict(last) if last else None,
        }

    # ------------------------------------------------------------------
    # LLM audit
    # ------------------------------------------------------------------
    def add_audit(
        self,
        operation: str,
        provider: str,
        model: str,
        prompt_version: str,
        is_stub: bool,
        success: bool,
        input_summary: str = "",
        output_summary: str = "",
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        cost_estimate: Optional[float] = None,
        error_message: str = "",
        duration_ms: int = 0,
        project_id: Optional[str] = None,
        run_id: Optional[str] = None,
    ) -> str:
        audit_id = uuid.uuid4().hex
        now = utc_now()
        with self.session() as connection:
            connection.execute(
                """
                INSERT INTO llm_audit
                    (id, project_id, run_id, operation, provider, model,
                     prompt_version, is_stub, success, input_summary,
                     output_summary, prompt_tokens, completion_tokens,
                     cost_estimate, error_message, duration_ms, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    audit_id,
                    project_id,
                    run_id,
                    operation,
                    provider,
                    model,
                    prompt_version,
                    1 if is_stub else 0,
                    1 if success else 0,
                    input_summary[:1200],
                    output_summary[:1200],
                    int(prompt_tokens or 0),
                    int(completion_tokens or 0),
                    cost_estimate,
                    error_message[:1200],
                    int(duration_ms or 0),
                    now,
                ),
            )
        return audit_id

    def list_audit(
        self, limit: int = 50, project_id: Optional[str] = None
    ) -> List[Dict]:
        limit = max(1, min(int(limit), 200))
        with self.session() as connection:
            if project_id:
                rows = connection.execute(
                    """
                    SELECT * FROM llm_audit WHERE project_id = ?
                    ORDER BY created_at DESC, rowid DESC LIMIT ?
                    """,
                    (project_id, limit),
                ).fetchall()
            else:
                rows = connection.execute(
                    """
                    SELECT * FROM llm_audit
                    ORDER BY created_at DESC, rowid DESC LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        return [
            {
                "id": row["id"],
                "project_id": row["project_id"],
                "run_id": row["run_id"],
                "operation": row["operation"],
                "provider": row["provider"],
                "model": row["model"],
                "prompt_version": row["prompt_version"],
                "is_stub": bool(row["is_stub"]),
                "success": bool(row["success"]),
                "input_summary": row["input_summary"],
                "output_summary": row["output_summary"],
                "prompt_tokens": row["prompt_tokens"],
                "completion_tokens": row["completion_tokens"],
                "cost_estimate": row["cost_estimate"],
                "error_message": row["error_message"],
                "duration_ms": row["duration_ms"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def clear_audit(self) -> int:
        with self.session() as connection:
            cursor = connection.execute("DELETE FROM llm_audit")
            deleted = cursor.rowcount
        return int(deleted or 0)
