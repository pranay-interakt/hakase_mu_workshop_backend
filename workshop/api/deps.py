"""What every route needs: the database, the settings, rate limits, and who
is asking (a student by their token, the instructor by their cookie)."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException, Request

from ..config import Settings
from ..db import Database, now
from ..security import hash_token

COOKIE = "hw_admin"
ADMIN_DAYS = 14


class Limiter:
    """A small sliding window per key, in memory."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window: float = 60.0) -> bool:
        stamp = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and stamp - hits[0] > window:
                hits.popleft()
            if len(hits) >= limit:
                return False
            hits.append(stamp)
            if len(self._hits) > 50_000:
                self._hits.clear()
            return True


def problem(status: int, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status_code=status, detail={"message": message, **extra})


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "?")


@dataclass
class Context:
    db: Database
    settings: Settings
    limiter: Limiter

    def student(self, request: Request) -> dict[str, Any]:
        """The student behind the x-student token, in a session still running."""
        token = request.headers.get("x-student", "")
        if not token or len(token) > 100:
            raise problem(401, "You are signed out. Join again with the code.")
        row = self.db.one(
            "SELECT p.*, s.ended_at AS s_ended, s.part AS s_part FROM participants p "
            "JOIN sessions s ON s.id = p.session_id WHERE p.token_hash = ?",
            (hash_token(token),),
        )
        if row is None or row["s_ended"]:
            raise problem(401, "You are signed out. Join again with the code.")
        if not self.limiter.allow(f"student:{row['id']}", 300):
            raise problem(429, "Slow down a little.", retry=5)
        return dict(row)

    def admin(self, request: Request) -> dict[str, Any]:
        token = request.cookies.get(COOKIE, "")
        row = (
            self.db.one(
                "SELECT a.id, a.email, a.name FROM admin_sessions t JOIN admins a ON a.id = t.admin_id "
                "WHERE t.token_hash = ? AND t.expires_at > ?",
                (hash_token(token), now()),
            )
            if token
            else None
        )
        if row is None:
            raise problem(401, "Sign in to continue.")
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = (request.headers.get("origin") or "").rstrip("/")
            if origin and origin not in self.settings.origins and origin.split("//", 1)[-1] != request.headers.get("host"):
                raise problem(403, "That request came from another site.")
        return dict(row)

    def session_row(self, session_id: int) -> dict[str, Any]:
        row = self.db.one("SELECT * FROM sessions WHERE id = ?", (session_id,))
        if row is None:
            raise problem(404, "That session does not exist.")
        return dict(row)
