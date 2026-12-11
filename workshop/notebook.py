"""The take-home notebook: the student's seven functions, as they wrote them,
in a Jupyter notebook that runs in Google Colab, with the tool's two halves
around them."""

from __future__ import annotations

import json
import re
from typing import Any

from .content.course import STEPS
from .content.drug import RANGE, TABLETS
from .pk.expr import clean_line


def _lines(text: str) -> list[str]:
    parts = text.split("\n")
    return [line + "\n" for line in parts[:-1]] + [parts[-1]]


def _md(text: str) -> dict[str, Any]:
    return {"cell_type": "markdown", "metadata": {}, "source": _lines(text)}


def _py(text: str) -> dict[str, Any]:
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": _lines(text)}


def notebook_for(work: dict[str, Any], name: str, samples: list[list[float]], dose: float) -> str:
    sim = work["tool"]["sim"]
    own = sim["patient"] == "custom"
    F = sim["F"] if own else TABLETS[sim["tablet"]]["F"]
    ka = sim["ka"] if own else TABLETS[sim["tablet"]]["ka"]

    def body(step) -> str:
        return clean_line(work["code"].get(step.fn, "")) or step.code

    functions = "\n\n\n".join(
        f"def {step.fn}({', '.join(step.params)}):\n    # {step.doc}\n    return {body(step)}" for step in STEPS
    )
    safe_name = re.sub(r"[<>`*_#\[\]]", "", name)
    cells = [
        _md(
            f"# My PK tool\n\nBuilt by {safe_name} in the Hakase AI workshop: seven functions, written step by step, "
            "and a tool that uses them.\n\nIn Google Colab: File → Upload notebook, then Runtime → Run all."
        ),
        _py("import math\nfrom math import exp, log, log10, sqrt, pi\nimport numpy as np\nimport matplotlib.pyplot as plt"),
        _md("## My seven functions"),
        _py(functions),
        _md("## Simulate a dosing plan\n\nChange the numbers and run the cell again."),
        _py(
            "\n".join(
                [
                    f"V, CL = {sim['V']:g}, {sim['CL']:g}          # volume (L), clearance (L/h)",
                    f'route = "{sim["route"]}"            # "tablet" or "injection"',
                    f"F, ka = {F:g}, {ka:g}            # tablet only: share absorbed, absorption rate",
                    f"dose, every, days = {sim['dose']:g}, {sim['every']}, {sim['days']}   # mg, hours apart (0 = once), days",
                    f"low, high = {RANGE['low']:g}, {RANGE['high']:g}         # target range, mg/L (FDA label)",
                    "",
                    "k = elimination_rate(CL, V)",
                    "hours = days * 24",
                    "t = np.linspace(0, hours, 2001)",
                    "starts = np.arange(0, hours, every) if every > 0 else np.array([0.0])",
                    "",
                    "def one_dose(s):",
                    "    if route == 'tablet':",
                    "        return np.array([level_after_tablet(dose, F, ka, V, k, x) if x > 0 else 0.0 for x in s])",
                    "    return np.array([level_after_injection(dose, V, k, x) if x > 0 else 0.0 for x in s])",
                    "",
                    "level = sum(one_dose(t - start) for start in starts)",
                    "",
                    "print(f'Half-life {half_life(k):.2f} h')",
                    "print(f'Highest level {level.max():.2f} mg/L at {t[level.argmax()]:.2f} h')",
                    "inside = ((level >= low) & (level <= high)).mean() * 100",
                    "print(f'Time inside {low}-{high} mg/L: {inside:.0f}%')",
                    "",
                    "plt.plot(t, level)",
                    "plt.axhspan(low, high, color='green', alpha=0.1)",
                    "plt.xlabel('hours'); plt.ylabel('mg/L'); plt.show()",
                ]
            )
        ),
        _md("## Analyse blood samples\n\nPut your own samples in the lists and run the cell again."),
        _py(
            "\n".join(
                [
                    f"times = [{', '.join(f'{t:g}' for t, _ in samples)}]",
                    f"levels = [{', '.join(f'{c:g}' for _, c in samples)}]",
                    f"dose, F = {dose:g}, 1",
                    "",
                    "auc_last = sum(slice_area(levels[i - 1], levels[i], times[i - 1], times[i]) for i in range(1, len(times)))",
                    "# The fall at the end: a straight line through the logs of the last three samples",
                    "k = -np.polyfit(times[-3:], np.log(levels[-3:]), 1)[0]",
                    "auc_inf = auc_last + levels[-1] / k",
                    "cl = clearance(F, dose, auc_inf)",
                    "",
                    "print(f'AUC to the last sample: {auc_last:.1f} mg·h/L')",
                    "print(f'Half-life: {half_life(k):.2f} h')",
                    "print(f'AUC to infinity: {auc_inf:.1f} mg·h/L')",
                    "print(f'Clearance: {cl:.2f} L/h')",
                    "",
                    "plt.plot(times, levels, 'o-')",
                    "plt.xlabel('hours'); plt.ylabel('mg/L'); plt.show()",
                ]
            )
        ),
    ]
    return json.dumps(
        {
            "nbformat": 4,
            "nbformat_minor": 5,
            "metadata": {
                "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                "language_info": {"name": "python"},
            },
            "cells": [{**cell, "id": f"cell-{index}"} for index, cell in enumerate(cells)],
        },
        indent=1,
        ensure_ascii=False,
    )
