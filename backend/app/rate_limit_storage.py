"""
Shared SQLite-backed storage backend for `limits` / Flask-Limiter.

Registers the ``sqlite://`` URI scheme (e.g. ``sqlite:////tmp/nexlab_rl.db``)
so multi-worker Gunicorn deployments without an external Redis server still
enforce atomic, cross-worker rate limits using SQLite WAL mode.
"""
from __future__ import annotations

import math
import sqlite3
import threading
import time
from typing import Optional
from urllib.parse import urlparse

from limits.storage import Storage


class SQLiteRateLimitStorage(Storage):
    """Process-safe, WAL-backed SQLite fixed-window rate-limit storage."""

    STORAGE_SCHEME = ["sqlite"]
    DEPENDENCIES = []

    def __init__(self, uri: str, wrap_exceptions: bool = False, **options) -> None:
        super().__init__(uri, wrap_exceptions=wrap_exceptions, **options)
        parsed = urlparse(uri)
        # sqlite:////tmp/foo.db -> path='/tmp/foo.db'; sqlite:///rel.db -> 'rel.db'
        raw_path = parsed.path or ":memory:"
        if raw_path.startswith("//"):
            raw_path = raw_path[1:]
        self._db_path = raw_path
        self._local = threading.local()
        self._incr_count = 0
        self._prune_lock = threading.Lock()
        self._init_schema()

    @property
    def base_exceptions(self):
        return (sqlite3.Error,)

    def _conn(self) -> sqlite3.Connection:
        conn: Optional[sqlite3.Connection] = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(self._db_path, timeout=5.0, isolation_level=None)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA busy_timeout=5000")
            self._local.conn = conn
        return conn

    def _init_schema(self) -> None:
        conn = self._conn()
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS rate_limits (
                k TEXT PRIMARY KEY,
                val INTEGER NOT NULL,
                expires_at REAL NOT NULL
            )
            """
        )

    def incr(
        self,
        key: str,
        expiry: int,
        elastic_expiry: bool = False,
        amount: int = 1,
    ) -> int:
        now = time.time()
        new_exp = now + float(expiry)
        conn = self._conn()
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT val, expires_at FROM rate_limits WHERE k = ?", (key,)
            ).fetchone()
            if row is None or float(row[1]) <= now:
                val = int(amount)
                exp = new_exp
                conn.execute(
                    "INSERT OR REPLACE INTO rate_limits (k, val, expires_at) VALUES (?, ?, ?)",
                    (key, val, exp),
                )
            else:
                val = int(row[0]) + int(amount)
                exp = new_exp if elastic_expiry else float(row[1])
                conn.execute(
                    "UPDATE rate_limits SET val = ?, expires_at = ? WHERE k = ?",
                    (val, exp, key),
                )
            should_prune = False
            with self._prune_lock:
                self._incr_count += 1
                if self._incr_count >= 100:
                    self._incr_count = 0
                    should_prune = True
            if should_prune:
                conn.execute("DELETE FROM rate_limits WHERE expires_at <= ?", (now,))
            conn.execute("COMMIT")
            return val
        except Exception:
            conn.execute("ROLLBACK")
            raise

    def get(self, key: str) -> int:
        now = time.time()
        row = self._conn().execute(
            "SELECT val, expires_at FROM rate_limits WHERE k = ?", (key,)
        ).fetchone()
        if row is None or float(row[1]) <= now:
            return 0
        return int(row[0])

    def get_expiry(self, key: str) -> int:
        now = time.time()
        row = self._conn().execute(
            "SELECT expires_at FROM rate_limits WHERE k = ?", (key,)
        ).fetchone()
        if row is None or float(row[0]) <= now:
            return int(math.ceil(now))
        return int(math.ceil(float(row[0])))

    def clear(self, key: str) -> None:
        conn = self._conn()
        conn.execute("DELETE FROM rate_limits WHERE k = ?", (key,))

    def check(self) -> bool:
        try:
            self._conn().execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error:
            return False

    def reset(self) -> Optional[int]:
        conn = self._conn()
        cur = conn.execute("DELETE FROM rate_limits")
        return cur.rowcount
