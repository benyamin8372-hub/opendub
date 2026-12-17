from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
import time
from pathlib import Path
from typing import Iterator


class JobStore:
    """SQLite persistence for job metadata and completed transcripts."""

    def __init__(self, database_path: str | Path, retention_seconds: int = 86400):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.retention_seconds = max(3600, retention_seconds)
        self.initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    filename TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    transcript_json TEXT,
                    error TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    expires_at REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_jobs_owner_created
                    ON jobs(owner_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_jobs_status
                    ON jobs(status);
                CREATE INDEX IF NOT EXISTS idx_jobs_expires
                    ON jobs(expires_at);
                """
            )

    def create(self, job) -> None:
        now = time.time()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO jobs
                    (id, owner_id, filename, size_bytes, status, transcript_json,
                     error, created_at, updated_at, expires_at)
                VALUES (?, ?, ?, ?, ?, NULL, NULL, ?, ?, ?)
                """,
                (
                    job.id,
                    job.owner_id,
                    job.filename,
                    job.size_bytes,
                    job.status,
                    now,
                    now,
                    now + self.retention_seconds,
                ),
            )

    def update(
        self,
        job_id: str,
        status: str,
        transcript: dict | None = None,
        error: str | None = None,
    ) -> None:
        now = time.time()
        serialized = json.dumps(transcript, ensure_ascii=False) if transcript is not None else None
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE jobs
                SET status = ?,
                    transcript_json = COALESCE(?, transcript_json),
                    error = ?,
                    updated_at = ?,
                    expires_at = CASE
                        WHEN ? IN ('completed', 'failed') THEN ?
                        ELSE expires_at
                    END
                WHERE id = ?
                """,
                (status, serialized, error, now, status, now + self.retention_seconds, job_id),
            )

    def get(self, job_id: str) -> dict | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, owner_id, filename, size_bytes, status,
                       transcript_json, error, created_at, updated_at, expires_at
                FROM jobs WHERE id = ?
                """,
                (job_id,),
            ).fetchone()
        if row is None:
            return None
        result = dict(row)
        raw_transcript = result.pop("transcript_json")
        result["transcript"] = json.loads(raw_transcript) if raw_transcript else None
        return result

    def count_active(self, owner_id: str) -> int:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT COUNT(*) AS count FROM jobs
                WHERE owner_id = ? AND status IN ('queued', 'processing')
                """,
                (owner_id,),
            ).fetchone()
        return int(row["count"])


    def list_for_owner(
        self,
        owner_id: str,
        limit: int = 20,
        before_created_at: float | None = None,
        before_id: str | None = None,
    ) -> list[dict]:
        """Return a bounded, newest-first page without transcript payloads."""
        safe_limit = max(1, min(int(limit), 50))
        sql = """
            SELECT id, filename, size_bytes, status, error,
                   created_at, updated_at, expires_at
            FROM jobs
            WHERE owner_id = ?
        """
        params: list[object] = [owner_id]
        if before_created_at is not None and before_id is not None:
            sql += " AND (created_at < ? OR (created_at = ? AND id < ?))"
            params.extend([before_created_at, before_created_at, before_id])
        sql += " ORDER BY created_at DESC, id DESC LIMIT ?"
        params.append(safe_limit)
        with self._connect() as connection:
            rows = connection.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def recover_interrupted(self) -> int:
        """Mark non-terminal jobs failed after a restart; raw uploads are ephemeral."""
        now = time.time()
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE jobs
                SET status = 'failed',
                    error = 'Server restarted while this job was running. Please submit it again.',
                    updated_at = ?
                WHERE status IN ('queued', 'processing')
                """,
                (now,),
            )
            return cursor.rowcount

    def delete(self, job_id: str, owner_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM jobs WHERE id = ? AND owner_id = ?",
                (job_id, owner_id),
            )
            return cursor.rowcount == 1

    def cleanup_expired(self) -> list[str]:
        now = time.time()
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id FROM jobs WHERE expires_at <= ? AND status IN ('completed', 'failed')",
                (now,),
            ).fetchall()
            expired_ids = [row["id"] for row in rows]
            connection.executemany(
                "DELETE FROM jobs WHERE id = ?",
                [(job_id,) for job_id in expired_ids],
            )
            return expired_ids
