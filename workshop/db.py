"""The database: one SQLite file, opened once, shared by every request.

SQLite in WAL mode lets many readers work while one writes; a single lock
serialises writes, which for a class of forty is far more than enough (each
write takes well under a millisecond). The schema is created on start and
versioned in `meta`, so a later version can add to it in place.
"""

from __future__ import annotations

import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS admins (
  id INTEGER PRIMARY KEY,
  email TEXT NOT NULL UNIQUE COLLATE NOCASE,
  name TEXT NOT NULL,
  password_hash TEXT NOT NULL,
  created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS admin_sessions (
  token_hash TEXT PRIMARY KEY,
  admin_id INTEGER NOT NULL REFERENCES admins(id) ON DELETE CASCADE,
  expires_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
  id INTEGER PRIMARY KEY,
  title TEXT NOT NULL,
  code TEXT NOT NULL UNIQUE,
  created_by INTEGER REFERENCES admins(id) ON DELETE SET NULL,
  created_at REAL NOT NULL,
  joining_open INTEGER NOT NULL DEFAULT 1,
  part INTEGER NOT NULL DEFAULT 0,
  part_opened_at REAL,
  poll TEXT,
  poll_revealed INTEGER NOT NULL DEFAULT 0,
  quiz TEXT,
  quiz_revealed INTEGER NOT NULL DEFAULT 0,
  challenge_open INTEGER NOT NULL DEFAULT 0,
  challenge_revealed INTEGER NOT NULL DEFAULT 0,
  names_on_board INTEGER NOT NULL DEFAULT 1,
  ended_at REAL,
  version INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS participants (
  id INTEGER PRIMARY KEY,
  session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  token_hash TEXT NOT NULL UNIQUE,
  volunteer INTEGER NOT NULL,
  joined_at REAL NOT NULL,
  last_seen REAL NOT NULL,
  step INTEGER NOT NULL DEFAULT 0,
  done TEXT NOT NULL DEFAULT '[]',
  progress TEXT NOT NULL DEFAULT '{}',
  stuck_since REAL,
  clearance REAL,
  plan TEXT,
  plan_percent REAL,
  plan_at REAL,
  UNIQUE (session_id, name)
);
CREATE INDEX IF NOT EXISTS participants_session ON participants(session_id);

CREATE TABLE IF NOT EXISTS votes (
  session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  poll TEXT NOT NULL,
  participant_id INTEGER NOT NULL REFERENCES participants(id) ON DELETE CASCADE,
  choice INTEGER NOT NULL,
  at REAL NOT NULL,
  PRIMARY KEY (session_id, poll, participant_id)
);

CREATE TABLE IF NOT EXISTS quiz_answers (
  session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  run TEXT NOT NULL,
  participant_id INTEGER NOT NULL REFERENCES participants(id) ON DELETE CASCADE,
  answers TEXT NOT NULL,
  score INTEGER NOT NULL,
  at REAL NOT NULL,
  PRIMARY KEY (session_id, run, participant_id)
);
"""


class Database:
    def __init__(self, path: str) -> None:
        self.path = path
        self._write = threading.Lock()
        self._local = threading.local()
        with self.connection() as db:
            db.executescript(SCHEMA)
            db.execute("INSERT OR IGNORE INTO meta (key, value) VALUES ('schema', ?)", (str(SCHEMA_VERSION),))

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None, check_same_thread=False)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=NORMAL")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=10000")
        return db

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """A connection for this thread, reused (one per worker thread)."""
        db = getattr(self._local, "db", None)
        if db is None:
            db = self._connect()
            self._local.db = db
        yield db

    def read(self, sql: str, args: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        with self.connection() as db:
            return db.execute(sql, args).fetchall()

    def one(self, sql: str, args: tuple[Any, ...] = ()) -> sqlite3.Row | None:
        rows = self.read(sql, args)
        return rows[0] if rows else None

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        """A write transaction: all or nothing, one writer at a time."""
        with self._write, self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
            except BaseException:
                db.execute("ROLLBACK")
                raise
            db.execute("COMMIT")


def now() -> float:
    return time.time()
