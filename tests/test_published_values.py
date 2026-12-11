"""Every number the tool starts from, checked against its published source,
and the volunteers analysed two ways. See content/drug.py CHECKS."""

import math

import numpy as np
import pytest
from scipy.optimize import least_squares

from workshop.content.course import STEPS
from workshop.content.drug import ADULT, CHALLENGE, INTERVALS, TABLETS, VOLUNTEERS
from workshop.pk.grading import working_functions
from workshop.pk.model import area_to_last, terminal_rate
from workshop.pk.tool import check_plan, score_plan

V, CL = ADULT["V"], ADULT["CL"]


def test_the_adult_matches_the_fda_label() -> None:
    assert 0.27 <= CL / 70 * 1000 / 60 <= 1.03  # clearance, mL/kg/min: label 0.65 (0.27-1.03)
    assert 6.1 <= math.log(2) / (CL / V) <= 12.8  # half-life, h: label 8.7 (6.1-12.8)
    assert 0.3 <= V / 70 <= 0.7  # volume, L/kg: label 0.45 (0.3-0.7), Ogilvie 0.5


def test_a_5_mg_per_kg_tablet_peaks_where_the_label_says() -> None:
    t = np.linspace(0, 24, 24001)
    k, ka = CL / V, TABLETS["quick"]["ka"]
    c = 350 * ka / (V * (ka - k)) * (np.exp(-k * t) - np.exp(-ka * t))
    assert 5 <= c.max() <= 15 and 1 <= t[c.argmax()] <= 2  # label: about 10 (5-15) mg/L at 1-2 h


def test_the_smoker_factor_is_within_the_published_range() -> None:
    assert 1.5 <= CHALLENGE["CL"] / CL <= 2.2  # Jusko 1976: 100 vs 45 mL/min per 1.73 m2


@pytest.mark.parametrize("volunteer", VOLUNTEERS, ids=lambda v: f"volunteer-{v['id']}")
def test_each_volunteers_clearance_agrees_with_a_fit_of_their_samples(volunteer) -> None:
    s = np.array(volunteer["samples"])
    tt, cc, dose = s[:, 0], s[:, 1], volunteer["dose"]
    k = terminal_rate(volunteer["samples"])
    cl_nca = dose / (area_to_last(volunteer["samples"]) + cc[-1] / k)

    def resid(p):
        v, cl, a = np.exp(p)
        kk = cl / v
        return (dose * a / (v * (a - kk)) * (np.exp(-kk * tt) - np.exp(-a * tt)) - cc)[1:]

    cl_fit = float(np.exp(least_squares(resid, np.log([35, 3, 1.5])).x[1]))
    assert abs(cl_nca - cl_fit) / cl_fit < 0.08


def test_the_volunteers_average_matches_the_published_fit_of_the_same_data() -> None:
    per_kg = []
    for v in VOLUNTEERS:
        k = terminal_rate(v["samples"])
        per_kg.append(v["dose"] / (area_to_last(v["samples"]) + v["samples"][-1][1] / k) / v["weight"])
    assert 0.036 <= float(np.mean(per_kg)) <= 0.044  # Pinheiro and Bates: exp(-3.22) = 0.040 L/h/kg
    assert 1.5 <= max(per_kg) / min(per_kg) <= 2.5  # "about twice", as the Part 3 poll says


def test_a_students_check_and_the_servers_score_agree_on_every_plan() -> None:
    fns = working_functions({step.fn: step.code for step in STEPS})
    for kind in TABLETS:
        for every in INTERVALS:
            for dose in range(CHALLENGE["dose_min"], CHALLENGE["dose_max"] + 1, CHALLENGE["dose_step"]):
                assert check_plan(kind, dose, every, fns)["percent"] == score_plan(kind, dose, every)["percent"], (
                    kind,
                    dose,
                    every,
                )
