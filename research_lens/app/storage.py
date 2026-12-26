"""Persistent storage for analysis results and markdown reports (SQLite + UTF-8 disk)."""
import json
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from threading import Lock

from . import config

_VALID_RID = re.compile(r"^[a-f0-9]{8,32}$")


def is_valid_report_id(rid: str) -> bool:
    return bool(_VALID_RID.match(rid or ""))


class ReportStore:
    """Stores analysis payloads in SQLite and markdown reports under REPORT_DIR."""

    def __init__(self, db_path: str | None = None, report_dir: str | None = None):
        self.db_path = db_path or config.DB_PATH
        self.report_dir = report_dir or config.REPORT_DIR
        self._lock = Lock()
        self._ensure_dirs()
        self._init_db()

    def _ensure_dirs(self) -> None:
        db_parent = os.path.dirname(os.path.abspath(self.db_path))
        if db_parent:
            os.makedirs(db_parent, exist_ok=True)
        os.makedirs(self.report_dir, exist_ok=True)

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=15, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS analyses (
                    id TEXT PRIMARY KEY,
                    project_title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    paper_count INTEGER NOT NULL,
                    error_count INTEGER NOT NULL,
                    gap_count INTEGER NOT NULL,
                    payload_json TEXT NOT NULL,
                    report_md TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_analyses_created_at ON analyses(created_at DESC)"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS paper_chunks (
                    report_id TEXT NOT NULL,
                    paper_id TEXT NOT NULL,
                    paper_name TEXT NOT NULL,
                    chunk_id INTEGER NOT NULL,
                    text TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_paper_chunks_rid ON paper_chunks(report_id)"
            )

    def _report_path(self, rid: str) -> str:
        if not is_valid_report_id(rid):
            raise ValueError("Invalid report id")
        return os.path.join(self.report_dir, f"{rid}.md")

    def save(self, rid: str, project_title: str, payload: dict) -> dict:
        if not is_valid_report_id(rid):
            raise ValueError("Invalid report id")
        created_at = datetime.now(timezone.utc).isoformat()
        report_md = payload.get("report", "")
        paper_count = len(payload.get("papers", {}))
        error_count = len(payload.get("errors", []))
        gap_count = len(payload.get("gaps", []))

        self._ensure_dirs()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO analyses (
                    id, project_title, created_at, paper_count,
                    error_count, gap_count, payload_json, report_md
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rid,
                    project_title,
                    created_at,
                    paper_count,
                    error_count,
                    gap_count,
                    json.dumps(payload),
                    report_md,
                ),
            )

        with open(self._report_path(rid), "w", encoding="utf-8") as fh:
            fh.write(report_md)

        return {
            "id": rid,
            "project_title": project_title,
            "created_at": created_at,
            "paper_count": paper_count,
            "error_count": error_count,
            "gap_count": gap_count,
        }

    def get(self, rid: str) -> dict | None:
        if not is_valid_report_id(rid):
            return None
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, project_title, created_at, paper_count, error_count, gap_count, payload_json "
                "FROM analyses WHERE id = ?",
                (rid,),
            ).fetchone()
        if row is None:
            return None
        data = json.loads(row["payload_json"])
        return {
            "id": row["id"],
            "project_title": row["project_title"],
            "created_at": row["created_at"],
            "paper_count": row["paper_count"],
            "error_count": row["error_count"],
            "gap_count": row["gap_count"],
            **data,
        }

    def get_markdown(self, rid: str) -> str | None:
        if not is_valid_report_id(rid):
            return None
        with self._connect() as conn:
            row = conn.execute(
                "SELECT report_md FROM analyses WHERE id = ?",
                (rid,),
            ).fetchone()
        if row is not None:
            return row["report_md"]
        path = self._report_path(rid)
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as fh:
                return fh.read()
        return None

    def list_recent(self, limit: int = 20) -> list[dict]:
        bounded = max(1, min(int(limit), 100))
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, project_title, created_at, paper_count, error_count, gap_count "
                "FROM analyses ORDER BY created_at DESC LIMIT ?",
                (bounded,),
            ).fetchall()
        return [dict(r) for r in rows]

    def save_chunks(self, rid: str, papers: list[dict]) -> None:
        """Persist document chunks so follow-up RAG Q&A survives server restarts."""
        if not is_valid_report_id(rid):
            raise ValueError("Invalid report id")
        rows = [
            (rid, p["id"], p["name"], idx, chunk)
            for p in papers
            for idx, chunk in enumerate(p.get("chunks", []))
        ]
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM paper_chunks WHERE report_id = ?", (rid,))
            if rows:
                conn.executemany(
                    "INSERT INTO paper_chunks (report_id, paper_id, paper_name, chunk_id, text) "
                    "VALUES (?, ?, ?, ?, ?)",
                    rows,
                )

    def get_chunks(self, rid: str) -> list[dict]:
        if not is_valid_report_id(rid):
            return []
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT paper_id, paper_name, chunk_id, text FROM paper_chunks "
                "WHERE report_id = ? ORDER BY paper_name, chunk_id",
                (rid,),
            ).fetchall()
        return [
            {
                "paper_id": r["paper_id"],
                "paper": r["paper_name"],
                "chunk_id": r["chunk_id"],
                "text": r["text"],
            }
            for r in rows
        ]

    def delete(self, rid: str) -> bool:
        if not is_valid_report_id(rid):
            return False
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM paper_chunks WHERE report_id = ?", (rid,))
            cur = conn.execute("DELETE FROM analyses WHERE id = ?", (rid,))
            removed = cur.rowcount > 0
        path = self._report_path(rid)
        if os.path.isfile(path):
            os.unlink(path)
            removed = True
        return removed

    def healthcheck(self) -> tuple[bool, str]:
        try:
            self._ensure_dirs()
            with self._connect() as conn:
                conn.execute("SELECT 1").fetchone()
            probe = os.path.join(self.report_dir, ".healthcheck.tmp")
            with open(probe, "w", encoding="utf-8") as fh:
                fh.write("ok")
            os.unlink(probe)
            return True, "ok"
        except Exception as exc:
            return False, str(exc)
