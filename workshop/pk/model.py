"""The right answers, in plain code: what every test and question is checked
against. Never the student's code, so a test cannot pass by agreeing with a
mistake."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

import numpy as np

REFERENCE: dict[str, Callable[..., float]] = {
    "elimination_rate": lambda CL, V: CL / V,
    "half_life": lambda k: math.log(2) / k,
    "level_after_injection": lambda dose, V, k, t: dose / V * math.exp(-k * t),
    "level_after_tablet": lambda dose, F, ka, V, k, t: F * dose * ka / (V * (ka - k)) * (math.exp(-k * t) - math.exp(-ka * t)),
    "exposure": lambda F, dose, CL: F * dose / CL,
    "slice_area": lambda c1, c2, t1, t2: (c1 + c2) / 2 * (t2 - t1),
    "clearance": lambda F, dose, auc: F * dose / auc,
}


def area_to_last(samples: list[list[float]], slice_fn=REFERENCE["slice_area"]) -> float:
    """The area from the first sample to the last, slice by slice."""
    return float(sum(slice_fn(c1, c2, t1, t2) for (t1, c1), (t2, c2) in zip(samples, samples[1:], strict=False)))


def terminal_rate(points: list[list[float]]) -> float | None:
    """The fall at the end: a straight line through the logs of the last three
    samples, as non-compartmental analysis does. Its slope is -k."""
    last = [p for p in points if p[1] > 0][-3:]
    if len(last) < 3:
        return None
    xs = np.array([p[0] for p in last])
    if np.ptp(xs) == 0:
        return None
    slope = float(np.polyfit(xs, np.log([p[1] for p in last]), 1)[0])
    return -slope if slope < 0 else None


def tail_area(samples: list[list[float]]) -> float:
    k = terminal_rate(samples) or 0.0
    return samples[-1][1] / k if k > 0 else 0.0


def auc_to_infinity(volunteer: dict[str, Any]) -> float:
    """Rounded as the step-7 question gives it."""
    return round(area_to_last(volunteer["samples"]) + tail_area(volunteer["samples"]), 1)


def slice_samples(volunteer: dict[str, Any]) -> tuple[list[float], list[float]]:
    """The two samples the step-6 question asks about: the fifth and sixth."""
    return volunteer["samples"][4], volunteer["samples"][5]


def close(value: float, expected: float) -> bool:
    """Right within 1% (and within 0.001 near zero)."""
    return math.isfinite(value) and abs(value - expected) <= max(abs(expected) * 0.01, 1e-3)


def same(value: float, expected: float) -> bool:
    """A test passes when the value matches to 0.01%: rounding only."""
    return math.isfinite(value) and abs(value - expected) <= max(abs(expected) * 1e-4, 1e-9)
