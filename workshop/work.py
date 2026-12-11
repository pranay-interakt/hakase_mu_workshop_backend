"""A student's saved work, as one small object in their row: what they typed,
which questions they answered (the line that answered each), where they are,
and their tool's inputs. Anything read back is checked here."""

from __future__ import annotations

import json
import math
from typing import Any

from .content.course import QUESTIONS, STEPS
from .content.drug import CHALLENGE, INTERVALS, PATIENT_IDS, TABLETS

TOOL_SCREEN = 8

SIM_DEFAULT: dict[str, Any] = {
    "patient": "arjun",
    "V": 35.0,
    "CL": 2.8,
    "F": 1.0,
    "ka": 2.0,
    "route": "tablet",
    "tablet": "quick",
    "dose": 300.0,
    "every": 8,
    "days": 3,
}
PLAN_DEFAULT: dict[str, Any] = {"kind": "quick", "dose": 300, "every": 8}
FNS = {step.fn for step in STEPS}


def fresh() -> dict[str, Any]:
    return {
        "v": 2,
        "screen": 1,
        "code": {},
        "solved": {},
        "tool": {"tab": "simulate", "sim": dict(SIM_DEFAULT), "analyse": {"dose": 0.0, "samples": []}},
        "plan": dict(PLAN_DEFAULT),
    }


def _num(value: Any, fallback: float, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return fallback
    return float(min(high, max(low, value)))


def clean_sim(value: Any) -> dict[str, Any]:
    saved = value if isinstance(value, dict) else {}
    d = SIM_DEFAULT
    return {
        "patient": saved.get("patient") if saved.get("patient") in [*PATIENT_IDS, "custom"] else d["patient"],
        "V": _num(saved.get("V"), d["V"], 0.1, 50000),
        "CL": _num(saved.get("CL"), d["CL"], 0.01, 1000),
        "F": _num(saved.get("F"), d["F"], 0.01, 1),
        "ka": _num(saved.get("ka"), d["ka"], 0.01, 50),
        "route": "injection" if saved.get("route") == "injection" else "tablet",
        "tablet": saved.get("tablet") if saved.get("tablet") in TABLETS else d["tablet"],
        "dose": _num(saved.get("dose"), d["dose"], 0.1, 100000),
        "every": saved.get("every") if saved.get("every") in [0, *INTERVALS] else d["every"],
        "days": round(_num(saved.get("days"), d["days"], 1, 7)),
    }


def clean_analyse(value: Any) -> dict[str, Any]:
    saved = value if isinstance(value, dict) else {}
    rows: list[Any] = saved["samples"] if isinstance(saved.get("samples"), list) else []
    samples = [
        [float(r[0]), float(r[1])]
        for r in rows[:40]
        if isinstance(r, list)
        and len(r) == 2
        and all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and abs(x) < 1e6 for x in r)
    ]
    return {"dose": _num(saved.get("dose"), 0.0, 0, 100000), "samples": samples}


def clean_plan(value: Any) -> dict[str, Any]:
    saved = value if isinstance(value, dict) else {}
    step = CHALLENGE["dose_step"]
    dose = _num(saved.get("dose"), PLAN_DEFAULT["dose"], CHALLENGE["dose_min"], CHALLENGE["dose_max"])
    return {
        "kind": saved.get("kind") if saved.get("kind") in TABLETS else PLAN_DEFAULT["kind"],
        "dose": int(round(dose / step) * step),
        "every": saved.get("every") if saved.get("every") in INTERVALS else PLAN_DEFAULT["every"],
    }


def read(raw: str | None) -> dict[str, Any]:
    """A saved copy, checked; a fresh one when it is not usable."""
    try:
        saved = json.loads(raw or "{}")
    except ValueError:
        saved = {}
    if not isinstance(saved, dict) or saved.get("v") != 2:
        return fresh()
    code = {fn: text[:300] for fn, text in (saved.get("code") or {}).items() if fn in FNS and isinstance(text, str)}
    solved = {qid: line[:200] for qid, line in (saved.get("solved") or {}).items() if qid in QUESTIONS and isinstance(line, str)}
    tool: dict[str, Any] = saved["tool"] if isinstance(saved.get("tool"), dict) else {}
    screen = saved.get("screen")
    return {
        "v": 2,
        "screen": screen if isinstance(screen, int) and 1 <= screen <= TOOL_SCREEN else 1,
        "code": code,
        "solved": solved,
        "tool": {
            "tab": tool.get("tab") if tool.get("tab") in ("simulate", "analyse") else "simulate",
            "sim": clean_sim(tool.get("sim")),
            "analyse": clean_analyse(tool.get("analyse")),
        },
        "plan": clean_plan(saved.get("plan")),
    }


def dump(work: dict[str, Any]) -> str:
    return json.dumps(work, separators=(",", ":"), allow_nan=False)
