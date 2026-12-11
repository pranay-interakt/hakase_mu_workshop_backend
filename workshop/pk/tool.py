"""The finished PK tool, on the server: simulate a dosing plan, analyse blood
samples, check a challenge plan. Every PK formula used is one the student
wrote; the tool only adds up, searches and counts. The challenge is scored
with the reference formulas, on the same grid, so the student's check and the
server's score agree."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from ..content.drug import CHALLENGE, RANGE, TABLETS
from .model import terminal_rate

GRID = 721


def _need(fns: dict[str, Any], *names: str) -> str | None:
    missing = [name for name in names if name not in fns]
    if not missing:
        return None
    return f"Your tool needs {' and '.join(f'{name}()' for name in missing)}. Finish that step first."


def _finite(value: float) -> float | None:
    return float(value) if math.isfinite(value) else None


def _r(values: np.ndarray, digits: int = 4) -> list[float]:
    return [round(float(v), digits) for v in values]


def _levels(
    fns: dict[str, Any], route: str, dose: float, F: float, ka: float, V: float, k: float, every: float, count: int, t: np.ndarray
) -> np.ndarray:
    """The level at each time from repeated doses: each dose's curve, added up."""
    if route == "tablet" and abs(ka - k) < 1e-6:  # the formula divides by (ka - k)
        ka += 1e-6
    total = np.zeros_like(t)
    with np.errstate(all="ignore"):
        for n in range(count):
            since = t - n * every
            if route == "tablet":
                one = fns["level_after_tablet"](dose, F, ka, V, k, since)
            else:
                one = fns["level_after_injection"](dose, V, k, since)
            total = total + np.where(since > 0, np.broadcast_to(np.asarray(one, dtype=float), t.shape), 0.0)
    return total


def simulate(sim: dict[str, Any], fns: dict[str, Any]) -> dict[str, Any]:
    route = sim["route"]
    level_name = "level_after_tablet" if route == "tablet" else "level_after_injection"
    hours = round(sim["days"] * 24)
    count = max(1, math.ceil(hours / sim["every"])) if sim["every"] > 0 else 1
    doses = [n * sim["every"] for n in range(count)]
    missing = _need(fns, "elimination_rate", "half_life", level_name, "exposure", "slice_area")
    if missing:
        return {"error": missing, "points": [], "doses": doses, "hours": hours, "out": []}
    with np.errstate(all="ignore"):
        k = float(fns["elimination_rate"](sim["CL"], sim["V"]))
        half = float(fns["half_life"](k))
    if sim["patient"] == "custom":
        F, ka = sim["F"], sim["ka"]
    else:
        F, ka = TABLETS[sim["tablet"]]["F"], TABLETS[sim["tablet"]]["ka"]
    if route != "tablet":
        F = 1.0
    t = np.linspace(0, hours, GRID)
    y = _levels(fns, route, sim["dose"], F, ka, sim["V"], k, sim["every"], count, t)
    if not np.all(np.isfinite(y)):
        return {
            "error": "Your functions give something that is not a number for these inputs. Check every input is above zero.",
            "points": [],
            "doses": doses,
            "hours": hours,
            "out": [],
        }
    with np.errstate(all="ignore"):
        area = float(np.sum(np.asarray(fns["slice_area"](y[:-1], y[1:], t[:-1], t[1:]), dtype=float)))
        once_auc = float(fns["exposure"](F, sim["dose"], sim["CL"]))
    peak_index = int(np.argmax(y))
    inside = float(np.mean((y >= RANGE["low"]) & (y <= RANGE["high"])) * 100)
    once = count == 1
    out = [
        {"label": "Half-life", "value": _finite(half), "units": "h", "by": "half_life"},
        {"label": "Peak level" if once else "Highest level", "value": _finite(y[peak_index]), "units": "mg/L", "by": level_name},
        {
            "label": "Time of the peak" if once else "Time of the highest level",
            "value": _finite(t[peak_index]),
            "units": "h",
            "by": level_name,
        },
        (
            {"label": "Total exposure (AUC)", "value": _finite(once_auc), "units": "mg·h/L", "by": "exposure"}
            if once
            else {
                "label": f"Exposure over {hours} h",
                "value": _finite(area),
                "units": "mg·h/L",
                "by": "slice_area",
                "note": "slice by slice",
            }
        ),
        {"label": f"Time in {RANGE['low']:g}–{RANGE['high']:g} mg/L", "value": inside, "units": "%", "by": "tool"},
    ]
    return {
        "error": None,
        "points": [[round(float(a), 3), round(float(b), 4)] for a, b in zip(t, y, strict=True)],
        "doses": doses,
        "hours": hours,
        "out": out,
        "range": RANGE,
    }


def analyse(inputs: dict[str, Any], fns: dict[str, Any]) -> dict[str, Any]:
    samples = sorted([s for s in inputs["samples"] if s[0] >= 0 and s[1] >= 0], key=lambda s: s[0])
    empty = {"out": [], "samples": samples, "tail": [], "slices": [], "clearance": None}
    missing = _need(fns, "slice_area", "half_life", "clearance")
    if missing:
        return {"error": missing, **empty}
    if len(samples) < 4:
        return {"error": "Enter at least four samples: a time and a level on each row.", **empty}
    if not inputs["dose"] > 0:
        return {"error": "Enter the dose that was given.", **empty}
    peak_time, peak = max(samples, key=lambda s: s[1])
    slices = []
    with np.errstate(all="ignore"):
        for (t1, c1), (t2, c2) in zip(samples, samples[1:], strict=False):
            slices.append({"t1": t1, "t2": t2, "c1": c1, "c2": c2, "area": _finite(float(fns["slice_area"](c1, c2, t1, t2)))})
    area_last = sum(s["area"] or 0 for s in slices)
    after_peak = [s for s in samples if s[0] > peak_time]
    k = terminal_rate(after_peak if len(after_peak) >= 3 else samples)
    last_time, last_level = samples[-1]
    with np.errstate(all="ignore"):
        half = float(fns["half_life"](k)) if k else math.nan
        area_inf = area_last + last_level / k if k else math.nan
        cl = float(fns["clearance"](1.0, inputs["dose"], area_inf)) if k else math.nan
    tail = [[t, round(last_level * math.exp(-k * (t - last_time)), 4)] for t, _ in samples[-3:]] if k else []
    out = [
        {"label": "Peak level", "value": peak, "units": "mg/L", "by": "tool", "note": "the highest sample"},
        {"label": "Time of the peak", "value": peak_time, "units": "h", "by": "tool"},
        {
            "label": f"AUC to {last_time:g} h",
            "value": _finite(area_last),
            "units": "mg·h/L",
            "by": "slice_area",
            "note": "your slices, added up",
        },
        {
            "label": "Half-life",
            "value": _finite(half),
            "units": "h",
            "by": "half_life",
            "note": "from the fall of the last three samples",
        },
        {
            "label": "AUC to infinity",
            "value": _finite(area_inf),
            "units": "mg·h/L",
            "by": "tool",
            "note": "your slices plus the tail",
        },
        {"label": "Clearance", "value": _finite(cl), "units": "L/h", "by": "clearance", "note": "taking F as 1"},
    ]
    return {
        "error": None if k else "The last three samples do not fall, so the half-life cannot be worked out. Check the last rows.",
        "out": out,
        "samples": samples,
        "tail": tail,
        "slices": slices,
        "clearance": _finite(cl),
    }


# -- the challenge ----------------------------------------------------------------------------


def _reference_tablet(dose, F, ka, V, k, t):
    return F * dose * ka / (V * (ka - k)) * (np.exp(-k * t) - np.exp(-ka * t))


def _plan_levels(fns: dict[str, Any], kind: str, dose: float, every: int, t: np.ndarray) -> np.ndarray:
    tablet = TABLETS[kind]
    with np.errstate(all="ignore"):
        k = float(fns["elimination_rate"](CHALLENGE["CL"], CHALLENGE["V"]))
    count = int(CHALLENGE["to"] // every)
    return _levels(fns, "tablet", dose, tablet["F"], tablet["ka"], CHALLENGE["V"], k, every, count, t)


def _score(levels: np.ndarray) -> dict[str, float]:
    inside = int(np.sum((levels >= CHALLENGE["low"]) & (levels <= CHALLENGE["high"])))
    # Rounded down: a plan shows 100 only when it never leaves the range.
    percent = math.floor(1000 * inside / len(levels)) / 10
    peak, lowest = float(np.max(levels)), float(np.min(levels))
    stars = 3 if percent >= 95 else 2 if percent >= 80 else 1 if percent >= 50 else 0
    margin = min(lowest - CHALLENGE["low"], CHALLENGE["high"] - peak)
    return {"percent": percent, "stars": stars, "peak": round(peak, 2), "lowest": round(lowest, 2), "margin": round(margin, 2)}


def _window() -> np.ndarray:
    return np.linspace(CHALLENGE["from"], CHALLENGE["to"], CHALLENGE["points"])


def score_plan(kind: str, dose: float, every: int) -> dict[str, float]:
    """The server's score, with the reference formulas."""
    reference = {"elimination_rate": lambda CL, V: CL / V, "level_after_tablet": _reference_tablet}
    return _score(_plan_levels(reference, kind, dose, every, _window()))


def check_plan(kind: str, dose: float, every: int, fns: dict[str, Any]) -> dict[str, Any]:
    """The same plan worked out by the student's own functions, with the curve to draw."""
    missing = _need(fns, "elimination_rate", "level_after_tablet")
    if missing:
        return {"error": missing}
    window = _plan_levels(fns, kind, dose, every, _window())
    t = np.linspace(0, CHALLENGE["to"], 433)
    curve = _plan_levels(fns, kind, dose, every, t)
    if not (np.all(np.isfinite(window)) and np.all(np.isfinite(curve))):
        return {"error": "Your functions give something that is not a number for this plan."}
    return {
        "error": None,
        **_score(window),
        "points": [[round(float(a), 3), round(float(b), 4)] for a, b in zip(t, curve, strict=True)],
        "doses": [n * every for n in range(int(CHALLENGE["to"] // every))],
        "window": {"from": CHALLENGE["from"], "to": CHALLENGE["to"]},
        "range": RANGE,
    }


def rank_key(plan: dict[str, Any]) -> tuple[float, float, float, float]:
    """Best first: most time in range, fewest doses a day, widest margin, earliest."""
    return (-plan["percent"], -plan["every"], -plan.get("margin", -99), plan["at"])
