"""Open to anyone: the health check, joining a session, and the input sets."""

from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from ..content.drug import INPUT_SETS, VOLUNTEER_IDS
from ..db import now
from ..security import clean_code, clean_name, hash_token, new_token
from .deps import Context, client_ip, problem

MAX_PARTICIPANTS = 150


class JoinIn(BaseModel):
    code: str = Field(max_length=40)
    name: str = Field(max_length=200)
    resume: bool = False


def input_sets_csv() -> str:
    """All three sets in one file: the simulate inputs, then every sample."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["set", "what", "value", "units"])
    units = {"CL": "L/h", "V": "L", "F": "share", "ka": "per hour", "dose": "mg", "every": "hours", "days": "days"}
    names = {
        "CL": "clearance",
        "V": "volume",
        "F": "share absorbed",
        "ka": "absorption rate",
        "route": "how it is given",
        "dose": "dose",
        "every": "every",
        "days": "days",
    }
    for one in INPUT_SETS:
        for key, value in one["simulate"].items():
            writer.writerow([one["id"], names[key], value, units.get(key, "")])
        writer.writerow([one["id"], f"samples: {one['analyse']['from']}, dose", one["analyse"]["dose"], "mg"])
    writer.writerow([])
    writer.writerow(["set", "hours", "mg/L"])
    for one in INPUT_SETS:
        for t, c in one["analyse"]["samples"]:
            writer.writerow([one["id"], t, c])
    return out.getvalue()


def router(ctx: Context) -> APIRouter:
    api = APIRouter(prefix="/api")
    db = ctx.db

    @api.get("/health")
    def health() -> dict[str, Any]:
        db.one("SELECT 1")
        return {"ok": True}

    @api.get("/input-sets")
    def input_sets() -> dict[str, Any]:
        return {"sets": INPUT_SETS}

    @api.get("/input-sets.csv")
    def input_sets_file() -> Response:
        return Response(
            input_sets_csv(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="input-sets-A-B-C.csv"'},
        )

    @api.get("/join/{code}")
    def join_info(code: str, request: Request) -> dict[str, Any]:
        if not ctx.limiter.allow(f"join:{client_ip(request)}", 600):
            raise problem(429, "Too many tries from this network. Wait a minute.")
        row = db.one(
            "SELECT s.title, s.joining_open, s.ended_at, a.name AS instructor FROM sessions s "
            "LEFT JOIN admins a ON a.id = s.created_by WHERE s.code = ?",
            (clean_code(code),),
        )
        if row is None or row["ended_at"]:
            raise problem(404, "No session has that code. Check it on the screen.")
        return {"title": row["title"], "joining_open": bool(row["joining_open"]), "instructor": row["instructor"]}

    @api.post("/join", status_code=201)
    def join(body: JoinIn, request: Request) -> dict[str, Any]:
        if not ctx.limiter.allow(f"join:{client_ip(request)}", 600):
            raise problem(429, "Too many tries from this network. Wait a minute.")
        code = clean_code(body.code)
        name = clean_name(body.name)
        if not name:
            raise problem(422, "Type your name.", field="name")
        session = db.one("SELECT id, title, joining_open, ended_at FROM sessions WHERE code = ?", (code,))
        if session is None or session["ended_at"]:
            raise problem(404, "No session has that code. Check it on the screen.", field="code")
        token = new_token()
        with db.write() as dbx:
            existing = dbx.execute(
                "SELECT id, joined_at FROM participants WHERE session_id = ? AND name = ? COLLATE NOCASE", (session["id"], name)
            ).fetchone()
            if existing and not body.resume:
                raise problem(409, "Someone with that name has already joined.", joined_at=existing["joined_at"])
            if existing:
                dbx.execute(
                    "UPDATE participants SET token_hash = ?, last_seen = ? WHERE id = ?",
                    (hash_token(token), now(), existing["id"]),
                )
                pid = existing["id"]
            else:
                if not session["joining_open"]:
                    raise problem(403, "Joining is closed for this session. Ask your instructor.")
                count = dbx.execute("SELECT COUNT(*) FROM participants WHERE session_id = ?", (session["id"],)).fetchone()[0]
                if count >= MAX_PARTICIPANTS:
                    raise problem(403, "This session is full.")
                volunteer = VOLUNTEER_IDS[count % len(VOLUNTEER_IDS)]
                cursor = dbx.execute(
                    "INSERT INTO participants (session_id, name, token_hash, volunteer, joined_at, last_seen) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (session["id"], name, hash_token(token), volunteer, now(), now()),
                )
                pid = cursor.lastrowid
            dbx.execute("UPDATE sessions SET version = version + 1 WHERE id = ?", (session["id"],))
        person = db.one("SELECT id, name, volunteer FROM participants WHERE id = ?", (pid,))
        assert person is not None
        return {"token": token, "me": dict(person), "title": session["title"]}

    return api
