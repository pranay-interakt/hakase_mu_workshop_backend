"""The instructor's routes: sign in, sessions, pacing, polls, the quiz, the
challenge, the class's live state, the QR code and the results file."""

from __future__ import annotations

import csv
import io
import json
import re
import time
from typing import Any

import segno
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from ..content import course
from ..content.drug import ADULT, CHALLENGE, RANGE, TABLETS, TITLE
from ..db import now
from ..results import board, poll_counts, quiz_results
from ..security import check_password, hash_token, new_code, new_token
from .deps import ADMIN_DAYS, COOKIE, Context, client_ip, problem

ONLINE_SECONDS = 12


class LoginIn(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class SessionIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)


class SessionPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    joining_open: bool | None = None
    names_on_board: bool | None = None


class PartIn(BaseModel):
    part: int = Field(ge=0, le=course.WRAP_UP)


class PollIn(BaseModel):
    poll: str | None = Field(default=None, max_length=10)


class RevealIn(BaseModel):
    revealed: bool = True


class QuizRunIn(BaseModel):
    run: str | None = Field(default=None, max_length=10)


class ChallengeIn(BaseModel):
    open: bool | None = None
    revealed: bool | None = None


def content_view() -> dict[str, Any]:
    """Everything, answers included, for the control room and the projector."""
    return {
        "title": TITLE,
        "guide": {str(k): v for k, v in course.GUIDE.items()},
        "parts": [
            {
                "n": p.n,
                "title": p.title,
                "poll": p.poll,
                "say": p.say,
                "answers": p.answers,
                "steps": [{"n": n, "title": course.STEP_BY_N[n].title, "fn": course.STEP_BY_N[n].fn} for n in p.steps],
            }
            for p in course.PARTS
        ],
        "polls": course.POLLS,
        "quiz": course.QUIZ,
        "challenge": {
            "name": CHALLENGE["patient"]["name"],
            "about": CHALLENGE["patient"]["about"],
            "CL": CHALLENGE["CL"],
            "low": CHALLENGE["low"],
            "high": CHALLENGE["high"],
            "dose_step": CHALLENGE["dose_step"],
            "times_faster": round(CHALLENGE["CL"] / ADULT["CL"], 2),
        },
        "adult": ADULT,
        "range": RANGE,
        "tablets": {kind: {"label": t["label"]} for kind, t in TABLETS.items()},
    }


def router(ctx: Context) -> APIRouter:
    api = APIRouter(prefix="/api/admin")
    db = ctx.db
    admin = ctx.admin

    def bump(dbx: Any, session_id: int) -> None:
        dbx.execute("UPDATE sessions SET version = version + 1 WHERE id = ?", (session_id,))

    def summary(row: dict[str, Any]) -> dict[str, Any]:
        joined = db.one("SELECT COUNT(*) AS n FROM participants WHERE session_id = ?", (row["id"],))
        return {
            "id": row["id"],
            "title": row["title"],
            "code": row["code"],
            "created_at": row["created_at"],
            "joining_open": bool(row["joining_open"]),
            "part": row["part"],
            "ended_at": row["ended_at"],
            "names_on_board": bool(row["names_on_board"]),
            "joined": joined["n"] if joined else 0,
        }

    @api.post("/login")
    def login(body: LoginIn, request: Request, response: Response) -> dict[str, Any]:
        if not ctx.limiter.allow(f"login:{client_ip(request)}", 10):
            raise problem(429, "Too many tries. Wait a minute.")
        row = db.one("SELECT id, email, name, password_hash FROM admins WHERE email = ?", (body.email.strip(),))
        if row is None or not check_password(body.password, row["password_hash"]):
            raise problem(401, "That email and password do not match.")
        token = new_token()
        with db.write() as dbx:
            dbx.execute("DELETE FROM admin_sessions WHERE expires_at < ?", (now(),))
            dbx.execute(
                "INSERT INTO admin_sessions (token_hash, admin_id, expires_at) VALUES (?, ?, ?)",
                (hash_token(token), row["id"], now() + ADMIN_DAYS * 86400),
            )
        # Secure over https (behind Caddy); plain http still works on a local network.
        secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
        response.set_cookie(COOKIE, token, max_age=ADMIN_DAYS * 86400, httponly=True, samesite="lax", secure=secure, path="/")
        return {"id": row["id"], "email": row["email"], "name": row["name"]}

    @api.post("/logout")
    def logout(request: Request, response: Response) -> dict[str, Any]:
        token = request.cookies.get(COOKIE)
        if token:
            with db.write() as dbx:
                dbx.execute("DELETE FROM admin_sessions WHERE token_hash = ?", (hash_token(token),))
        response.delete_cookie(COOKIE, path="/")
        return {"ok": True}

    @api.get("/me")
    def me(who: dict[str, Any] = Depends(admin)) -> dict[str, Any]:
        return who

    @api.get("/content")
    def content(_: dict[str, Any] = Depends(admin)) -> dict[str, Any]:
        return content_view()

    @api.get("/sessions")
    def sessions(_: dict[str, Any] = Depends(admin)) -> dict[str, Any]:
        return {"sessions": [summary(dict(row)) for row in db.read("SELECT * FROM sessions ORDER BY created_at DESC")]}

    def free_code(dbx: Any) -> str:
        for _ in range(50):
            code = new_code()
            if not dbx.execute("SELECT 1 FROM sessions WHERE code = ?", (code,)).fetchone():
                return code
        raise problem(500, "A code could not be made. Try again.")

    @api.post("/sessions", status_code=201)
    def create_session(body: SessionIn, who: dict[str, Any] = Depends(admin)) -> dict[str, Any]:
        with db.write() as dbx:
            cursor = dbx.execute(
                "INSERT INTO sessions (title, code, created_by, created_at) VALUES (?, ?, ?, ?)",
                (" ".join(body.title.split()), free_code(dbx), who["id"], now()),
            )
            sid = int(cursor.lastrowid or 0)
        return summary(ctx.session_row(sid))

    @api.patch("/sessions/{sid}")
    def change_session(sid: int, body: SessionPatch, _: dict[str, Any] = Depends(admin)) -> dict[str, Any]:
        ctx.session_row(sid)
        with db.write() as dbx:
            if body.title is not None:
                dbx.execute("UPDATE sessions SET title = ? WHERE id = ?", (" ".join(body.title.split()), sid))
            if body.joining_open is not None:
                dbx.execute("UPDATE sessions SET joining_open = ? WHERE id = ?", (int(body.joining_open), sid))
            if body.names_on_board is not None:
                dbx.execute("UPDATE sessions SET names_on_board = ? WHERE id = ?", (int(body.names_on_board), sid))
            bump(dbx, sid)
        return summary(ctx.session_row(sid))

    @api.post("/sessions/{sid}/new-code")
    def renew_code(sid: int, _: dict[str, Any] = Depends(admin)) -> dict[str, Any]:
        ctx.session_row(sid)
        with db.write() as dbx:
            dbx.execute("UPDATE sessions SET code = ? WHERE id = ?", (free_code(dbx), sid))
        return summary(ctx.session_row(sid))

    @api.post("/sessions/{sid}/end")
    def end_session(sid: int, _: dict[str, Any] = Depends(admin)) -> dict[str, Any]:
        ctx.session_row(sid)
        with db.write() as dbx:
            dbx.execute("UPDATE sessions SET ended_at = ?, joining_open = 0, part = ? WHERE id = ?", (now(), course.WRAP_UP, sid))
            bump(dbx, sid)
        return summary(ctx.session_row(sid))

    @api.post("/sessions/{sid}/reopen")
    def reopen_session(sid: int, _: dict[str, Any] = Depends(admin)) -> dict[str, Any]:
        ctx.session_row(sid)
        with db.write() as dbx:
            dbx.execute("UPDATE sessions SET ended_at = NULL WHERE id = ?", (sid,))
            bump(dbx, sid)
        return summary(ctx.session_row(sid))

    @api.delete("/sessions/{sid}")
    def delete_session(sid: int, _: dict[str, Any] = Depends(admin)) -> dict[str, Any]:
        ctx.session_row(sid)
        with db.write() as dbx:
            dbx.execute("DELETE FROM sessions WHERE id = ?", (sid,))
        return {"deleted": sid}

    @api.get("/sessions/{sid}/live")
    def live(sid: int, _: dict[str, Any] = Depends(admin)) -> dict[str, Any]:
        s = ctx.session_row(sid)
        t = now()
        part_steps = course.PART_BY_N[s["part"]].steps if s["part"] in course.PART_BY_N else []
        voted = {
            row["participant_id"]
            for row in db.read("SELECT participant_id FROM votes WHERE session_id = ? AND poll = 'p0'", (sid,))
        }
        roster, finished_count, stuck_count, built = [], 0, 0, 0
        for row in db.read("SELECT * FROM participants WHERE session_id = ? ORDER BY joined_at", (sid,)):
            done = json.loads(row["done"] or "[]")
            if s["part"] == 0:
                finished = row["id"] in voted
            elif s["part"] == 4:
                finished = row["plan"] is not None
            elif s["part"] >= course.WRAP_UP:
                finished = True
            else:
                finished = all(n in done for n in part_steps)
            is_stuck = row["stuck_since"] is not None
            built += len(done) == len(course.STEPS)
            finished_count += finished
            stuck_count += is_stuck and not finished
            roster.append(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "volunteer": row["volunteer"],
                    "step": row["step"],
                    # The step they are working on: the first one not done yet (8: the tool).
                    "on_step": next((n for n in range(1, len(course.STEPS) + 1) if n not in done), len(course.STEPS) + 1),
                    "done": done,
                    "finished": finished,
                    "stuck_since": row["stuck_since"],
                    "online": t - row["last_seen"] < ONLINE_SECONDS,
                    "joined_at": row["joined_at"],
                    "state": "done" if finished else "stuck" if is_stuck else "working",
                }
            )
        joined = len(roster)
        help_list = sorted(
            [
                {
                    "id": r["id"],
                    "name": r["name"],
                    "step": r["on_step"],
                    "since": r["stuck_since"],
                    "waiting": max(0, int((t - r["stuck_since"]) // 60)),
                }
                for r in roster
                if r["stuck_since"]
            ],
            key=lambda r: r["since"],
        )
        poll = None
        if s["poll"] in course.POLLS:
            poll = {"id": s["poll"], "revealed": bool(s["poll_revealed"]), **poll_counts(db, sid, s["poll"])}
        ranked = board(db, sid, bool(s["names_on_board"]), limit=0)
        clearances = [
            {"volunteer": r["volunteer"], "value": r["clearance"]}
            for r in db.read(
                "SELECT volunteer, clearance FROM participants WHERE session_id = ? AND clearance IS NOT NULL", (sid,)
            )
        ]
        rows: dict[int, list[float]] = {}
        for one in clearances:
            if 0 < one["value"] < 50:
                rows.setdefault(one["volunteer"], []).append(one["value"])
        clearance_rows: list[dict[str, Any]] = sorted(
            (
                {"volunteer": v, "values": vals, "students": len(vals), "mid": round(sum(vals) / len(vals), 2)}
                for v, vals in rows.items()
            ),
            key=lambda r: float(r["mid"]),
        )
        share = (lambda n: round(100 * n / joined, 1)) if joined else (lambda n: 0)
        return {
            "session": {
                **summary(s),
                "poll": s["poll"],
                "poll_revealed": bool(s["poll_revealed"]),
                "quiz": s["quiz"],
                "quiz_revealed": bool(s["quiz_revealed"]),
                "challenge_open": bool(s["challenge_open"]),
                "challenge_revealed": bool(s["challenge_revealed"]),
                "part_opened_at": s["part_opened_at"],
                "open_minutes": max(0, int((t - s["part_opened_at"]) // 60)) if s["part_opened_at"] else None,
                "version": s["version"],
            },
            "counts": {
                "joined": joined,
                "online": sum(r["online"] for r in roster),
                "done": finished_count,
                "stuck": stuck_count,
                "working": joined - finished_count - stuck_count,
                "built": built,
            },
            "shares": {
                "done": share(finished_count),
                "stuck": share(stuck_count),
                "working": share(joined - finished_count - stuck_count),
            },
            "roster": roster,
            "help": help_list,
            "poll": poll,
            "quizzes": {run: quiz_results(db, sid, run) for run in course.QUIZ_RUNS},
            "challenge": {"entries": len(ranked), "board": ranked[:10]},
            "clearances": {
                "rows": clearance_rows,
                "count": len(clearances),
                "low": clearance_rows[0]["mid"] if clearance_rows else None,
                "high": clearance_rows[-1]["mid"] if clearance_rows else None,
                "axis": max(6, int(max((v for r in clearance_rows for v in r["values"]), default=0)) + 1),
            },
            "now": t,
        }

    @api.get("/sessions/{sid}/qr.svg")
    def qr(sid: int, request: Request, base: str = "", _: dict[str, Any] = Depends(admin)) -> Response:
        """The join link as a QR code, for the projector."""
        s = ctx.session_row(sid)
        origin = base.rstrip("/") or ctx.settings.public_url or str(request.base_url).rstrip("/")
        if not re.fullmatch(r"https?://[A-Za-z0-9.\-:\[\]]{1,100}", origin):
            raise problem(422, "That address cannot go in a QR code.")
        url = f"{origin}/j/{s['code']}"
        buffer = io.BytesIO()
        segno.make(url, error="m").save(buffer, kind="svg", scale=10, border=2, dark="#0b1530", light="#ffffff", xmldecl=False)
        return Response(buffer.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})

    @api.post("/sessions/{sid}/part")
    def open_part(sid: int, body: PartIn, _: dict[str, Any] = Depends(admin)) -> dict[str, Any]:
        ctx.session_row(sid)
        with db.write() as dbx:
            dbx.execute(
                "UPDATE sessions SET part = ?, part_opened_at = ?, poll = NULL, poll_revealed = 0 WHERE id = ?",
                (body.part, now(), sid),
            )
            bump(dbx, sid)
        return {"part": body.part}

    @api.post("/sessions/{sid}/poll")
    def launch_poll(sid: int, body: PollIn, _: dict[str, Any] = Depends(admin)) -> dict[str, Any]:
        ctx.session_row(sid)
        if body.poll is not None and body.poll not in course.POLLS:
            raise problem(422, "There is no such poll.")
        with db.write() as dbx:
            dbx.execute(
                "UPDATE sessions SET poll = ?, poll_revealed = 0, quiz = NULL, quiz_revealed = 0 WHERE id = ?", (body.poll, sid)
            )
            bump(dbx, sid)
        return {"poll": body.poll}

    @api.post("/sessions/{sid}/poll/reveal")
    def reveal_poll(sid: int, body: RevealIn, _: dict[str, Any] = Depends(admin)) -> dict[str, Any]:
        ctx.session_row(sid)
        with db.write() as dbx:
            dbx.execute("UPDATE sessions SET poll_revealed = ? WHERE id = ?", (int(body.revealed), sid))
            bump(dbx, sid)
        return {"revealed": body.revealed}

    @api.post("/sessions/{sid}/quiz")
    def launch_quiz(sid: int, body: QuizRunIn, _: dict[str, Any] = Depends(admin)) -> dict[str, Any]:
        ctx.session_row(sid)
        if body.run is not None and body.run not in course.QUIZ_RUNS:
            raise problem(422, "The quiz runs before or after.")
        with db.write() as dbx:
            dbx.execute(
                "UPDATE sessions SET quiz = ?, quiz_revealed = 0, poll = NULL, poll_revealed = 0 WHERE id = ?", (body.run, sid)
            )
            bump(dbx, sid)
        return {"quiz": body.run}

    @api.post("/sessions/{sid}/quiz/reveal")
    def reveal_quiz(sid: int, body: RevealIn, _: dict[str, Any] = Depends(admin)) -> dict[str, Any]:
        ctx.session_row(sid)
        with db.write() as dbx:
            dbx.execute("UPDATE sessions SET quiz_revealed = ? WHERE id = ?", (int(body.revealed), sid))
            bump(dbx, sid)
        return {"revealed": body.revealed}

    @api.post("/sessions/{sid}/challenge")
    def challenge(sid: int, body: ChallengeIn, _: dict[str, Any] = Depends(admin)) -> dict[str, Any]:
        ctx.session_row(sid)
        with db.write() as dbx:
            if body.open is not None:
                dbx.execute("UPDATE sessions SET challenge_open = ? WHERE id = ?", (int(body.open), sid))
            if body.revealed is not None:
                dbx.execute("UPDATE sessions SET challenge_revealed = ? WHERE id = ?", (int(body.revealed), sid))
            bump(dbx, sid)
        return {"ok": True}

    @api.post("/sessions/{sid}/help/{pid}/done")
    def helped(sid: int, pid: int, _: dict[str, Any] = Depends(admin)) -> dict[str, Any]:
        with db.write() as dbx:
            dbx.execute("UPDATE participants SET stuck_since = NULL WHERE id = ? AND session_id = ?", (pid, sid))
        return {"ok": True}

    @api.delete("/sessions/{sid}/participants/{pid}")
    def remove(sid: int, pid: int, _: dict[str, Any] = Depends(admin)) -> dict[str, Any]:
        with db.write() as dbx:
            dbx.execute("DELETE FROM participants WHERE id = ? AND session_id = ?", (pid, sid))
            bump(dbx, sid)
        return {"removed": pid}

    @api.get("/sessions/{sid}/results.csv")
    def results(sid: int, _: dict[str, Any] = Depends(admin)) -> Response:
        s = ctx.session_row(sid)
        quiz = {
            (r["run"], r["participant_id"]): r["score"]
            for r in db.read("SELECT run, participant_id, score FROM quiz_answers WHERE session_id = ?", (sid,))
        }
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(
            [
                "Name",
                "Joined",
                "Steps done (of 7)",
                "Volunteer",
                "Clearance worked out (L/h)",
                "Quiz before (of 5)",
                "Quiz after (of 5)",
                "Challenge plan",
                "Challenge time in range (%)",
            ]
        )
        for row in db.read("SELECT * FROM participants WHERE session_id = ? ORDER BY name COLLATE NOCASE", (sid,)):
            plan = json.loads(row["plan"]) if row["plan"] else None
            label = TABLETS[plan["kind"]]["label"] if plan else ""
            writer.writerow(
                [
                    row["name"],
                    time.strftime("%Y-%m-%d %H:%M", time.localtime(row["joined_at"])),
                    len(json.loads(row["done"] or "[]")),
                    row["volunteer"],
                    "" if row["clearance"] is None else round(row["clearance"], 2),
                    quiz.get(("before", row["id"]), ""),
                    quiz.get(("after", row["id"]), ""),
                    f"{label} {plan['dose']:g} mg every {plan['every']} h" if plan else "",
                    plan["percent"] if plan else "",
                ]
            )
        safe = "".join(ch if ch.isalnum() else "-" for ch in s["title"]).strip("-")[:60] or "session"
        return Response(
            out.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{safe}-results.csv"'},
        )

    return api
