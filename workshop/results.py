"""Results the class sees together: poll counts, quiz results, the leaderboard."""

from __future__ import annotations

import json
from typing import Any

from .content.course import POLLS, QUIZ
from .db import Database
from .pk.tool import rank_key


def short_name(name: str) -> str:
    """For the leaderboard: "Asha Rao" shows as "Asha R."."""
    parts = name.split(" ")
    return f"{parts[0]} {parts[-1][0]}." if len(parts) > 1 and parts[-1] else parts[0]


def board(db: Database, session_id: int, names: bool, limit: int = 10) -> list[dict[str, Any]]:
    rows = db.read("SELECT id, name, plan FROM participants WHERE session_id = ? AND plan IS NOT NULL", (session_id,))
    ranked = [{"id": row["id"], "name": short_name(row["name"]), **json.loads(row["plan"])} for row in rows]
    ranked.sort(key=rank_key)
    for index, entry in enumerate(ranked):
        entry["rank"] = index + 1
        if not names:
            entry["name"] = f"Student {index + 1}"
    return ranked[:limit] if limit else ranked


def poll_counts(db: Database, session_id: int, poll_id: str) -> dict[str, Any]:
    options = len(POLLS[poll_id]["options"])
    counts = [0] * options
    for row in db.read(
        "SELECT choice, COUNT(*) AS n FROM votes WHERE session_id = ? AND poll = ? GROUP BY choice", (session_id, poll_id)
    ):
        if 0 <= row["choice"] < options:
            counts[row["choice"]] = row["n"]
    total = sum(counts)
    return {"counts": counts, "answered": total, "shares": [round(100 * c / total) if total else 0 for c in counts]}


def quiz_results(db: Database, session_id: int, run: str) -> dict[str, Any]:
    rows = db.read("SELECT answers, score FROM quiz_answers WHERE session_id = ? AND run = ?", (session_id, run))
    n = len(rows)
    right = [0] * len(QUIZ)
    for row in rows:
        for index, answer in enumerate(json.loads(row["answers"])[: len(QUIZ)]):
            if answer == QUIZ[index]["correct"]:
                right[index] += 1
    average = (sum(row["score"] for row in rows) / (n * len(QUIZ)) * 100) if n else None
    return {
        "answered": n,
        "percent": round(average) if average is not None else None,
        "per_question": [round(100 * r / n) if n else None for r in right],
    }
