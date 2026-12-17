from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import time
from collections import OrderedDict, deque
from contextlib import contextmanager
import uuid
from pathlib import Path
from typing import Iterator


PASSWORD_SCRYPT_N = 2**14
PASSWORD_SCRYPT_R = 8
PASSWORD_SCRYPT_P = 1
PASSWORD_HASH_BYTES = 64
SESSION_TTL_SECONDS = 30 * 24 * 60 * 60
MAX_SESSIONS_PER_USER = 10


class AuthStore:
    """SQLite-backed users and opaque bearer sessions.

    Raw session tokens are returned once and never stored. Only SHA-256 token
    digests are persisted. Passwords are stored as salted scrypt hashes.
    """

    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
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
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    password_salt BLOB NOT NULL,
                    password_hash BLOB NOT NULL,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_sessions_user_id
                    ON sessions(user_id);
                CREATE INDEX IF NOT EXISTS idx_sessions_expires_at
                    ON sessions(expires_at);
                """
            )

    @staticmethod
    def _password_hash(password: str, salt: bytes) -> bytes:
        return hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=PASSWORD_SCRYPT_N,
            r=PASSWORD_SCRYPT_R,
            p=PASSWORD_SCRYPT_P,
            dklen=PASSWORD_HASH_BYTES,
        )

    @staticmethod
    def _token_digest(token: str) -> str:
        return hashlib.sha256(token.encode("ascii")).hexdigest()

    def create_user(self, username: str, password: str) -> dict:
        normalized = username.strip().lower()
        salt = secrets.token_bytes(16)
        password_hash = self._password_hash(password, salt)
        user_id = str(uuid.uuid4())
        now = time.time()
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    INSERT INTO users (id, username, password_salt, password_hash, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (user_id, normalized, salt, password_hash, now),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("Username is already registered") from exc
        return {"id": user_id, "username": normalized}

    def verify_credentials(self, username: str, password: str) -> dict | None:
        normalized = username.strip().lower()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT id, username, password_salt, password_hash FROM users WHERE username = ?",
                (normalized,),
            ).fetchone()

        # Perform a scrypt operation even for unknown usernames to reduce
        # account-enumeration timing differences.
        salt = bytes(row["password_salt"]) if row else b"OpenDubDummySalt"
        expected = bytes(row["password_hash"]) if row else b"\x00" * PASSWORD_HASH_BYTES
        actual = self._password_hash(password, salt)
        if not hmac.compare_digest(actual, expected) or row is None:
            return None
        return {"id": row["id"], "username": row["username"]}

    def issue_session(self, user_id: str) -> tuple[str, int]:
        now = time.time()
        expires_at = now + SESSION_TTL_SECONDS
        token = secrets.token_urlsafe(32)
        token_hash = self._token_digest(token)
        with self._connect() as connection:
            connection.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
            existing = connection.execute(
                """
                SELECT token_hash FROM sessions
                WHERE user_id = ?
                ORDER BY created_at ASC
                """,
                (user_id,),
            ).fetchall()
            excess = max(0, len(existing) - MAX_SESSIONS_PER_USER + 1)
            for session in existing[:excess]:
                connection.execute(
                    "DELETE FROM sessions WHERE token_hash = ?",
                    (session["token_hash"],),
                )
            connection.execute(
                """
                INSERT INTO sessions (token_hash, user_id, created_at, expires_at)
                VALUES (?, ?, ?, ?)
                """,
                (token_hash, user_id, now, expires_at),
            )
        return token, SESSION_TTL_SECONDS

    def authenticate(self, token: str) -> dict | None:
        try:
            token_hash = self._token_digest(token)
        except (UnicodeEncodeError, AttributeError):
            return None
        now = time.time()
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT users.id, users.username, sessions.expires_at
                FROM sessions
                JOIN users ON users.id = sessions.user_id
                WHERE sessions.token_hash = ?
                """,
                (token_hash,),
            ).fetchone()
            if row is None:
                return None
            if row["expires_at"] <= now:
                connection.execute(
                    "DELETE FROM sessions WHERE token_hash = ?",
                    (token_hash,),
                )
                return None
        return {"id": row["id"], "username": row["username"]}


    def delete_user(self, user_id: str) -> list[str] | None:
        """Delete a user and return their job IDs for temporary-file cleanup.

        The database transaction cascades through sessions and persisted jobs.
        Returns None when the account no longer exists.
        """
        with self._connect() as connection:
            job_rows = connection.execute(
                "SELECT id FROM jobs WHERE owner_id = ?",
                (user_id,),
            ).fetchall()
            cursor = connection.execute(
                "DELETE FROM users WHERE id = ?",
                (user_id,),
            )
            if cursor.rowcount != 1:
                return None
            return [row["id"] for row in job_rows]

    def revoke_session(self, token: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "DELETE FROM sessions WHERE token_hash = ?",
                (self._token_digest(token),),
            )


class RateLimiter:
    """Bounded single-process sliding-window limiter."""

    MAX_TRACKED_KEYS = 10000

    def __init__(self):
        self._events: dict[str, deque[float]] = {}
        self._recent: OrderedDict[str, float] = OrderedDict()

    def allow(self, key: str, limit: int, window_seconds: int) -> bool:
        now = time.monotonic()
        if key not in self._events and len(self._events) >= self.MAX_TRACKED_KEYS:
            oldest_key, _ = self._recent.popitem(last=False)
            self._events.pop(oldest_key, None)

        events = self._events.setdefault(key, deque())
        cutoff = now - window_seconds
        while events and events[0] <= cutoff:
            events.popleft()

        allowed = len(events) < limit
        if allowed:
            events.append(now)

        self._recent.pop(key, None)
        self._recent[key] = now
        return allowed
