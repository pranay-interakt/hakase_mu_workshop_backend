"""Theophylline: the published values the tool starts from, the real
volunteers whose blood samples students analyse, the patients, and the input
sets for the finished tool.

The volunteers are the "Theoph" study: twelve adults took theophylline as a
tablet and were sampled 11 times over about 25 hours (Boeckmann, Sheiner and
Beal, 1994; R's `datasets::Theoph`). The numbers are that dataset's,
unchanged; the dose is the weight times the dose per kg it records.
Volunteer 1 is left out: their first sample, before the tablet, already
holds drug.

Every number here is checked against its published source by
tests/verify/check_pk.py. Units: dose mg, weight kg, volume L, clearance L/h,
ka 1/h, time h, concentration mg/L.
"""

from __future__ import annotations

from typing import Any

DRUG = "theophylline"
TITLE = "Build your own PK tool"

#: Published averages for a 70 kg adult who does not smoke (Ogilvie 1978; FDA label).
ADULT = {"V": 35.0, "CL": 2.8}

#: Works from about 5 mg/L; peaks of 10-15 give most of the benefit with the
#: least risk; above 20, side effects become more frequent (FDA label).
RANGE = {"low": 5.0, "high": 15.0}

VOLUNTEERS: list[dict[str, Any]] = [
    {
        "id": 2,
        "weight": 72.4,
        "dose": 318.6,
        "samples": [
            [0.0, 0.0],
            [0.27, 1.72],
            [0.52, 7.91],
            [1.0, 8.31],
            [1.92, 8.33],
            [3.5, 6.85],
            [5.02, 6.08],
            [7.03, 5.4],
            [9.0, 4.55],
            [12.0, 3.01],
            [24.3, 0.9],
        ],
    },
    {
        "id": 3,
        "weight": 70.5,
        "dose": 319.4,
        "samples": [
            [0.0, 0.0],
            [0.27, 4.4],
            [0.58, 6.9],
            [1.02, 8.2],
            [2.02, 7.8],
            [3.62, 7.5],
            [5.08, 6.2],
            [7.07, 5.3],
            [9.0, 4.9],
            [12.15, 3.7],
            [24.17, 1.05],
        ],
    },
    {
        "id": 4,
        "weight": 72.7,
        "dose": 319.9,
        "samples": [
            [0.0, 0.0],
            [0.35, 1.89],
            [0.6, 4.6],
            [1.07, 8.6],
            [2.13, 8.38],
            [3.5, 7.54],
            [5.02, 6.88],
            [7.02, 5.78],
            [9.02, 5.33],
            [11.98, 4.19],
            [24.65, 1.15],
        ],
    },
    {
        "id": 5,
        "weight": 54.6,
        "dose": 320.0,
        "samples": [
            [0.0, 0.0],
            [0.3, 2.02],
            [0.52, 5.63],
            [1.0, 11.4],
            [2.02, 9.33],
            [3.5, 8.74],
            [5.02, 7.56],
            [7.02, 7.09],
            [9.1, 5.9],
            [12.0, 4.37],
            [24.35, 1.57],
        ],
    },
    {
        "id": 6,
        "weight": 80.0,
        "dose": 320.0,
        "samples": [
            [0.0, 0.0],
            [0.27, 1.29],
            [0.58, 3.08],
            [1.15, 6.44],
            [2.03, 6.32],
            [3.57, 5.53],
            [5.0, 4.94],
            [7.0, 4.02],
            [9.22, 3.46],
            [12.1, 2.78],
            [23.85, 0.92],
        ],
    },
    {
        "id": 7,
        "weight": 64.6,
        "dose": 319.8,
        "samples": [
            [0.0, 0.15],
            [0.25, 0.85],
            [0.5, 2.35],
            [1.02, 5.02],
            [2.02, 6.58],
            [3.48, 7.09],
            [5.0, 6.66],
            [6.98, 5.25],
            [9.0, 4.39],
            [12.05, 3.53],
            [24.22, 1.15],
        ],
    },
    {
        "id": 8,
        "weight": 70.5,
        "dose": 319.4,
        "samples": [
            [0.0, 0.0],
            [0.25, 3.05],
            [0.52, 3.05],
            [0.98, 7.31],
            [2.02, 7.56],
            [3.53, 6.59],
            [5.05, 5.88],
            [7.15, 4.73],
            [9.07, 4.57],
            [12.1, 3.0],
            [24.12, 1.25],
        ],
    },
    {
        "id": 9,
        "weight": 86.4,
        "dose": 267.8,
        "samples": [
            [0.0, 0.0],
            [0.3, 7.37],
            [0.63, 9.03],
            [1.05, 7.14],
            [2.02, 6.33],
            [3.53, 5.66],
            [5.02, 5.67],
            [7.17, 4.24],
            [8.8, 4.11],
            [11.6, 3.16],
            [24.43, 1.12],
        ],
    },
    {
        "id": 10,
        "weight": 58.2,
        "dose": 320.1,
        "samples": [
            [0.0, 0.24],
            [0.37, 2.89],
            [0.77, 5.22],
            [1.02, 6.41],
            [2.05, 7.83],
            [3.55, 10.21],
            [5.05, 9.18],
            [7.08, 8.02],
            [9.38, 7.14],
            [12.1, 5.68],
            [23.7, 2.42],
        ],
    },
    {
        "id": 11,
        "weight": 65.0,
        "dose": 319.8,
        "samples": [
            [0.0, 0.0],
            [0.25, 4.86],
            [0.5, 7.24],
            [0.98, 8.0],
            [1.98, 6.81],
            [3.6, 5.87],
            [5.02, 5.22],
            [7.03, 4.45],
            [9.03, 3.62],
            [12.12, 2.69],
            [24.08, 0.86],
        ],
    },
    {
        "id": 12,
        "weight": 60.5,
        "dose": 320.6,
        "samples": [
            [0.0, 0.0],
            [0.25, 1.25],
            [0.5, 3.96],
            [1.0, 7.82],
            [2.0, 9.72],
            [3.52, 9.75],
            [5.07, 8.57],
            [7.07, 6.59],
            [9.03, 6.11],
            [12.05, 4.57],
            [24.15, 1.17],
        ],
    },
]
VOLUNTEER_IDS = [one["id"] for one in VOLUNTEERS]


def volunteer(vid: int) -> dict[str, Any]:
    return next((one for one in VOLUNTEERS if one["id"] == vid), VOLUNTEERS[0])


#: Smoking makes clearance about 1.6 times faster; heart failure about half.
PATIENTS: list[dict[str, Any]] = [
    {"id": "arjun", "name": "Arjun", "about": "45, 70 kg, does not smoke", "why": "the published average", "CL": 2.8, "V": 35.0},
    {
        "id": "meera",
        "name": "Meera",
        "about": "38, 70 kg, smokes 20 a day",
        "why": "smoking makes clearance 1.6 times faster",
        "CL": 4.48,
        "V": 35.0,
    },
    {
        "id": "rao",
        "name": "Mr Rao",
        "about": "67, 70 kg, heart failure",
        "why": "heart failure halves clearance",
        "CL": 1.4,
        "V": 35.0,
    },
]
PATIENT_IDS = [one["id"] for one in PATIENTS]

#: Quick-release is absorbed within an hour or two; slow-release over most of a
#: day. The slow rate is the model's assumption, a typical stand-in.
TABLETS: dict[str, dict[str, Any]] = {
    "quick": {"label": "Quick-release", "ka": 2.0, "F": 1.0, "about": "absorbed in an hour or two"},
    "slow": {"label": "Slow-release", "ka": 0.3, "F": 1.0, "about": "absorbed over most of a day"},
}

INTERVALS = [6, 8, 12, 24]

#: The challenge: keep Meera, who smokes, in range on days 2 and 3.
#: Slow-release tablets come in 100 mg steps.
CHALLENGE: dict[str, Any] = {
    "patient": PATIENTS[1],
    "V": 35.0,
    "CL": 4.48,
    "low": RANGE["low"],
    "high": RANGE["high"],
    "from": 24,
    "to": 72,
    "points": 2401,
    "dose_min": 100,
    "dose_max": 1500,
    "dose_step": 100,
}

#: Input sets for the finished tool: use one, copy it, or download all three.
INPUT_SETS: list[dict[str, Any]] = [
    {
        "id": "A",
        "title": "Set A · an adult who does not smoke",
        "about": "Arjun, 45, 70 kg. The published average.",
        "simulate": {"CL": 2.8, "V": 35.0, "F": 1.0, "ka": 2.0, "route": "tablet", "dose": 300, "every": 8, "days": 3},
        "analyse": {"from": "volunteer 3 of the published study", "dose": 319.4, "samples": volunteer(3)["samples"]},
    },
    {
        "id": "B",
        "title": "Set B · a heavy smoker",
        "about": "Meera, 38, 70 kg, 20 a day. Clears the drug 1.6 times faster.",
        "simulate": {"CL": 4.48, "V": 35.0, "F": 1.0, "ka": 0.3, "route": "tablet", "dose": 600, "every": 12, "days": 3},
        "analyse": {"from": "volunteer 6, the fastest clearer in the study", "dose": 320.0, "samples": volunteer(6)["samples"]},
    },
    {
        "id": "C",
        "title": "Set C · heart failure",
        "about": "Mr Rao, 67, 70 kg. Clears the drug half as fast.",
        "simulate": {"CL": 1.4, "V": 35.0, "F": 1.0, "ka": 2.0, "route": "tablet", "dose": 200, "every": 12, "days": 3},
        "analyse": {"from": "volunteer 10, the slowest clearer in the study", "dose": 320.1, "samples": volunteer(10)["samples"]},
    },
]

LABEL = "https://www.accessdata.fda.gov/drugsatfda_docs/label/2009/019211s042lbl.pdf"
#: Each number next to its published value and source, as the tool shows it.
CHECKS: list[dict[str, str]] = [
    {
        "what": "Clearance, adult who does not smoke",
        "ours": "0.04 L/h per kg (2.8 L/h at 70 kg)",
        "published": "0.65 mL/min per kg = 0.039 L/h per kg (range 0.016–0.062)",
        "source": "FDA theophylline label, Table I",
        "url": LABEL,
    },
    {
        "what": "Half-life, same adult",
        "ours": "8.7 h",
        "published": "8.7 h (range 6.1–12.8)",
        "source": "FDA theophylline label, Table I",
        "url": LABEL,
    },
    {
        "what": "Volume",
        "ours": "0.5 L per kg",
        "published": "0.5 L/kg (Ogilvie); 0.45, range 0.3–0.7 (label)",
        "source": "Ogilvie 1978; FDA label",
        "url": "https://www.doi.org/10.2165/00003088-197803040-00002",
    },
    {
        "what": "Peak after a 5 mg/kg tablet",
        "ours": "8.7 mg/L at 1.7 h",
        "published": "about 10 mg/L (5–15) at 1–2 h",
        "source": "FDA theophylline label",
        "url": "https://www.drugs.com/pro/theophylline.html",
    },
    {
        "what": "Smokers",
        "ours": "clearance 1.6 times faster",
        "published": "100 vs 45 mL/min per 1.73 m² (2.2 times); half-life 4.3 vs 7.0 h",
        "source": "Jusko et al. 1976",
        "url": "https://doi.org/10.1002/cpt1976195part1546",
    },
    {
        "what": "Heart failure",
        "ours": "clearance halved (1.4 L/h)",
        "published": "0.33 mL/min per kg, median (acute pulmonary oedema)",
        "source": "FDA theophylline label, Table I",
        "url": LABEL,
    },
    {
        "what": "Target range",
        "ours": "5–15 mg/L",
        "published": "works from 5 mg/L; peaks of 10–15 best; more side effects above 20",
        "source": "FDA theophylline label",
        "url": "https://www.drugs.com/pro/theophylline.html",
    },
    {
        "what": "The volunteers",
        "ours": "the class's clearances average about 0.042 L/h per kg",
        "published": "0.040 L/h per kg, fitted to the same 12 people",
        "source": "Pinheiro and Bates, the Theoph data",
        "url": "https://search.r-project.org/R/refmans/datasets/html/Theoph.html",
    },
]

CHECKS_NOTE = (
    "The formulas are the standard one-compartment model and the trapezoid rule used in every PK "
    "textbook. The slow-release absorption rate (0.3 per hour) is a typical value chosen for the model: "
    "real products differ. Real patients vary widely, which is why doctors measure blood levels."
)
