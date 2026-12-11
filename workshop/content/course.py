"""The workshop itself: four parts, seven steps, the questions, the polls and
the quiz. Students are sent the text; the right answers stay here until the
instructor reveals them or a student gets there."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ..pk.model import REFERENCE, auc_to_infinity, slice_samples
from .drug import ADULT

V_ = dict[str, Any]


@dataclass(frozen=True)
class Question:
    id: str
    use: str  # the function that must be called
    ask: Callable[[V_], str]
    answer: Callable[[V_], float]
    units: str
    hint: str
    lesson: Callable[[V_], str]


@dataclass(frozen=True)
class Step:
    n: int
    part: int
    fn: str
    params: tuple[str, ...]
    doc: str
    title: str
    read: list[str]
    formula: str
    code: str
    tests: list[tuple[list[float], str | None]]
    question: Question
    formula_note: str | None = None


@dataclass(frozen=True)
class Part:
    n: int
    title: str
    steps: list[int] = field(default_factory=list)
    poll: str | None = None
    say: str = ""
    answers: list[list[str]] = field(default_factory=list)


R = REFERENCE


def _q7_lesson(v: V_) -> str:
    cl = R["clearance"](1, v["dose"], auc_to_infinity(v))
    near = abs(cl - ADULT["CL"]) / ADULT["CL"] < 0.1
    tail = ": yours is close to it." if near else f": yours is {'faster' if cl > ADULT['CL'] else 'slower'}."
    return f"Measured from one real person's blood. The published average is {ADULT['CL']:g} L/h{tail} Look at the big screen to see the whole class."


def _q6_ask(v: V_) -> str:
    (t1, c1), (t2, c2) = slice_samples(v)
    return (
        f"Your volunteer, number {v['id']}, had {c1:g} mg/L at {t1:g} hours and {c2:g} mg/L at {t2:g} hours. "
        "What is the area of that slice, in mg·h/L?"
    )


def _q6_answer(v: V_) -> float:
    (t1, c1), (t2, c2) = slice_samples(v)
    return R["slice_area"](c1, c2, t1, t2)


STEPS: list[Step] = [
    Step(
        1,
        1,
        "elimination_rate",
        ("CL", "V"),
        "share of the drug removed each hour",
        "How fast the drug leaves",
        [
            "Theophylline is an asthma medicine. The liver cleans a fixed volume of blood of it every hour. That volume is the **clearance**, CL, in litres per hour.",
            "The drug is spread through a volume **V**. So each hour, the share removed is CL divided by V. We call that share **k**.",
        ],
        "k = CL ÷ V",
        "CL / V",
        [([2.8, 35], "a 70 kg adult"), ([5, 50], None), ([4.48, 35], "a smoker")],
        Question(
            "q1",
            "elimination_rate",
            lambda v: "A child has a clearance of 1.2 L/h and a volume of 10 L. What share of the drug leaves each hour?",
            lambda v: R["elimination_rate"](1.2, 10),
            "per hour",
            "elimination_rate(CL, V)",
            lambda v: "12% an hour. A child clears theophylline faster for their size than an adult does.",
        ),
    ),
    Step(
        2,
        1,
        "half_life",
        ("k",),
        "hours for the level to halve",
        "The half-life",
        [
            "The **half-life** is how long the level of a drug in the blood takes to fall by half.",
            "It comes straight from **k**, the share that leaves each hour, which you wrote in step 1.",
        ],
        "half-life = ln 2 ÷ k",
        "log(2) / k",
        [([0.08], "a 70 kg adult"), ([0.1], None), ([0.128], "a smoker")],
        Question(
            "q2",
            "half_life",
            lambda v: "A 70 kg adult who does not smoke: clearance 2.8 L/h, volume 35 L. What is their half-life, in hours?",
            lambda v: R["half_life"](R["elimination_rate"](2.8, 35)),
            "hours",
            "half_life(elimination_rate(CL, V)): one function inside the other",
            lambda v: "Every 8.66 hours, half of the drug is gone. You used two of your functions together.",
        ),
        formula_note="In Python, ln is written log",
    ),
    Step(
        3,
        2,
        "level_after_injection",
        ("dose", "V", "k", "t"),
        "mg/L in the blood, t hours after an injection",
        "The level after an injection",
        [
            "Straight after an injection into a vein, the level is the dose divided by V.",
            "Then a share k leaves every hour, so the level falls along a curve. In Python, e to the power x is written **exp(x)**.",
        ],
        "level = dose ÷ V × e^(−k × t)",
        "dose / V * exp(-k * t)",
        [
            ([350, 35, 0.08, 0], "at the moment of the injection"),
            ([350, 35, 0.08, 12], "12 hours later"),
            ([500, 50, 0.1, 24], None),
        ],
        Question(
            "q3",
            "level_after_injection",
            lambda v: "The 70 kg adult gets a 350 mg injection (V 35 L, k 0.08). What is the level 24 hours later, in mg/L?",
            lambda v: R["level_after_injection"](350, 35, 0.08, 24),
            "mg/L",
            "level_after_injection(dose, V, k, t)",
            lambda v: (
                "About 1.5 mg/L after a day: below the 5 mg/L where it starts to work. That is why patients take a dose every few hours."
            ),
        ),
    ),
    Step(
        4,
        2,
        "level_after_tablet",
        ("dose", "F", "ka", "V", "k", "t"),
        "mg/L in the blood, t hours after a tablet",
        "The level after a tablet",
        [
            "A tablet first dissolves in the gut. The drug moves into the blood at a rate **ka** per hour, and only a fraction **F** of it gets in. So the level rises, peaks, then falls.",
            "The formula is long. Copy it below and paste it into the editor.",
        ],
        "level = F × dose × ka ÷ (V × (ka − k)) × (e^(−k×t) − e^(−ka×t))",
        "F * dose * ka / (V * (ka - k)) * (exp(-k * t) - exp(-ka * t))",
        [
            ([350, 1, 2, 35, 0.08, 0], "the moment it is swallowed"),
            ([350, 1, 2, 35, 0.08, 2], "2 hours later"),
            ([350, 0.5, 2, 35, 0.08, 2], "half of it absorbed"),
        ],
        Question(
            "q4",
            "level_after_tablet",
            lambda v: (
                "The 70 kg adult takes a 350 mg tablet (F 1, ka 2, V 35 L, k 0.08). What is the level 12 hours later, in mg/L?"
            ),
            lambda v: R["level_after_tablet"](350, 1, 2, 35, 0.08, 12),
            "mg/L",
            "level_after_tablet(dose, F, ka, V, k, t): six numbers, in that order",
            lambda v: "Higher than the injection at 12 hours: the tablet was still being absorbed at first.",
        ),
    ),
    Step(
        5,
        2,
        "exposure",
        ("F", "dose", "CL"),
        "AUC: total exposure, mg·h/L",
        "Total exposure",
        [
            "**Exposure** is all the drug the body sees over time: the area under the curve, or **AUC**, in mg·h/L. It decides how well a drug works over a day.",
            "For one dose it is simple: the amount that gets in, F × dose, divided by the clearance.",
        ],
        "AUC = F × dose ÷ CL",
        "F * dose / CL",
        [([1, 350, 2.8], "a 350 mg tablet"), ([0.5, 350, 2.8], "half absorbed"), ([1, 700, 4.48], "a smoker")],
        Question(
            "q5",
            "exposure",
            lambda v: "Double the dose: the 70 kg adult takes 700 mg (F 1, CL 2.8 L/h). What is the AUC, in mg·h/L?",
            lambda v: R["exposure"](1, 700, 2.8),
            "mg·h/L",
            "exposure(F, dose, CL)",
            lambda v: "Twice 125. Double the dose, double the exposure.",
        ),
    ),
    Step(
        6,
        3,
        "slice_area",
        ("c1", "c2", "t1", "t2"),
        "area of one slice between two samples",
        "Area from real blood samples",
        [
            "Real patients come with blood samples, not formulas. To get the AUC, you add up the area under the samples one slice at a time.",
            "Between two samples, a slice is the average of the two levels times the hours between them. You will use it on **your volunteer**, a real person from a published study of theophylline.",
        ],
        "slice = (level₁ + level₂) ÷ 2 × (time₂ − time₁)",
        "(c1 + c2) / 2 * (t2 - t1)",
        [([0, 4, 0, 1], None), ([8, 6, 2, 4], None), ([5.4, 4.55, 7.03, 9], "two real samples")],
        Question(
            "q6",
            "slice_area",
            _q6_ask,
            _q6_answer,
            "mg·h/L",
            "slice_area(c1, c2, t1, t2): both levels first, then both times",
            lambda v: "Your function now works out every slice of your volunteer's samples. Their total is below.",
        ),
    ),
    Step(
        7,
        3,
        "clearance",
        ("F", "dose", "auc"),
        "L/h, from a measured AUC",
        "Clearance from blood samples",
        [
            "Turn step 5 around. If AUC = F × dose ÷ CL, then CL = F × dose ÷ AUC. This is how clearance is measured in real studies.",
            "Your slices add up to the AUC to the last sample. A small piece after it, the tail, gives the AUC to infinity.",
        ],
        "CL = F × dose ÷ AUC",
        "F * dose / auc",
        [([1, 350, 125], "the 70 kg adult"), ([1, 320, 100], None), ([0.5, 350, 62.5], None)],
        Question(
            "q7",
            "clearance",
            lambda v: (
                f"Your volunteer took a {v['dose']:g} mg tablet (take F as 1). Their AUC to infinity is {auc_to_infinity(v):g} mg·h/L. What is their clearance, in L/h?"
            ),
            lambda v: R["clearance"](1, v["dose"], auc_to_infinity(v)),
            "L/h",
            "clearance(F, dose, auc)",
            _q7_lesson,
        ),
    ),
]
STEP_BY_N = {step.n: step for step in STEPS}
STEP_BY_FN = {step.fn: step for step in STEPS}

#: "While you wait": for whoever finishes a part early. Not scored.
BONUS: dict[int, Question] = {
    1: Question(
        "b1",
        "half_life",
        lambda v: (
            "Smoking makes the liver clear theophylline faster. A smoker has a clearance of 4.48 L/h and a volume of 35 L. What is their half-life?"
        ),
        lambda v: R["half_life"](R["elimination_rate"](4.48, 35)),
        "hours",
        "half_life(elimination_rate(CL, V))",
        lambda v: "About 5.4 hours instead of 8.7. Remember this for the challenge at the end.",
    ),
    2: Question(
        "b2",
        "exposure",
        lambda v: (
            "Mr Rao has heart failure, which halves his clearance to 1.4 L/h. He takes the usual 350 mg tablet (F 1). What is his AUC?"
        ),
        lambda v: R["exposure"](1, 350, 1.4),
        "mg·h/L",
        "exposure(F, dose, CL)",
        lambda v: "Twice the usual 125 from the same tablet. His dose has to come down.",
    ),
    3: Question(
        "b3",
        "clearance",
        lambda v: "A 350 mg tablet gave Mr Rao an AUC of 250 mg·h/L (F 1). Measure his clearance.",
        lambda v: R["clearance"](1, 350, 250),
        "L/h",
        "clearance(F, dose, auc)",
        lambda v: "1.4 L/h: half the average. This is how his doctor would find out.",
    ),
}
QUESTIONS: dict[str, Question] = {**{step.question.id: step.question for step in STEPS}, **{q.id: q for q in BONUS.values()}}

#: 0 is the lobby; 1-4 the parts; 5 the wrap-up.
LOBBY, WRAP_UP = 0, 5

PARTS: list[Part] = [
    Part(
        1,
        "How fast a drug leaves",
        [1, 2],
        "p1",
        "The half-life depends on how fast the body clears the drug, not on how much you give.",
        [
            ["Step 1", "CL / V"],
            ["Step 2", "log(2) / k"],
            ["Use it, step 1", "elimination_rate(1.2, 10) = 0.12"],
            ["Use it, step 2", "half_life(elimination_rate(2.8, 35)) = 8.66 h"],
        ],
    ),
    Part(
        2,
        "The level over time",
        [3, 4, 5],
        "p2",
        "A tablet peaks later and lower than an injection, but if all of it gets in, the total exposure is the same.",
        [
            ["Step 3", "dose / V * exp(-k * t)"],
            ["Step 4", "F * dose * ka / (V * (ka - k)) * (exp(-k * t) - exp(-ka * t))"],
            ["Step 5", "F * dose / CL"],
            ["Use it, step 3", "level_after_injection(350, 35, 0.08, 24) = 1.47 mg/L"],
            ["Use it, step 4", "level_after_tablet(350, 1, 2, 35, 0.08, 12) = 3.99 mg/L"],
            ["Use it, step 5", "exposure(1, 700, 2.8) = 250 mg·h/L"],
        ],
    ),
    Part(
        3,
        "Real blood samples",
        [6, 7],
        "p3",
        "Same drug, same dose, different people: their clearances differ, so their doses must too.",
        [
            ["Step 6", "(c1 + c2) / 2 * (t2 - t1)"],
            ["Step 7", "F * dose / auc"],
            ["Use it, steps 6 and 7", "each student's own volunteer: the screen shows the numbers"],
        ],
    ),
    Part(
        4,
        "Your PK tool",
        [],
        None,
        "Their tool now runs on their own seven functions. Open the challenge when most have tried both tabs.",
        [
            ["Challenge, best", "Slow-release 600 mg every 12 h (two 300 mg tablets): always 7.0 to 13.6 mg/L"],
            ["Also 100%", "Slow-release 400 mg every 8 h; quick-release 300 mg every 6 h (more doses a day)"],
            ["Why", "Quick-release twice a day swings too far: her half-life is only 5.4 h"],
        ],
    ),
]
PART_BY_N = {part.n: part for part in PARTS}

#: What to do now, for the control room, by part (0 the lobby, 5 the wrap-up).
GUIDE = {
    0: "Put the projector view up so students can join. When most are in, ask the warm-up poll, then run the quiz.",
    1: "Ask the poll first, then let them work. Open Part 2 when most are done; whoever finishes early gets a question to wait with.",
    2: "Ask the poll first. Step 4's formula is long: tell them to copy it. Open Part 3 when most are done.",
    3: "Ask the poll first. As clearances come in, the projector draws the whole class. Open Part 4 when most are done.",
    4: "Let them try Simulate, Analyse and the input sets for a few minutes, then open the challenge. Show the leaderboard at the end.",
    5: "Run the same quiz again and show the answers: the projector compares before and after. Remind them to download their notebook.",
}


POLLS: dict[str, dict[str, Any]] = {
    "p0": {
        "part": 0,
        "kind": "Warm-up",
        "question": "You swallow a tablet. Where does the drug go first?",
        "options": ["Straight into the blood", "Into the stomach and gut", "Into the liver"],
        "correct": 1,
        "explain": "It dissolves in the gut first, then passes into the blood. That delay is why a tablet peaks later.",
    },
    "p1": {
        "part": 1,
        "kind": "Predict first",
        "question": "Double the dose. Does the half-life change?",
        "options": ["It gets longer", "It stays the same", "It gets shorter"],
        "correct": 1,
        "explain": "The half-life depends on the body (clearance and volume), not on the dose.",
    },
    "p2": {
        "part": 2,
        "kind": "Predict first",
        "question": "The same dose as an injection or as a tablet. Which gives the higher peak?",
        "options": ["The injection", "The tablet", "Both the same"],
        "correct": 0,
        "explain": "An injection is in the blood at once; a tablet arrives gradually while some is already leaving.",
    },
    "p3": {
        "part": 3,
        "kind": "Predict first",
        "question": "Eleven healthy adults take the same tablet. How different are their clearances?",
        "options": ["Almost the same", "Up to about twice as different", "More than ten times different"],
        "correct": 1,
        "explain": "In the published study they range from about 1.9 to 3.8 L/h: about twice. Same dose, different people.",
    },
}

QUIZ: list[dict[str, Any]] = [
    {
        "question": "What does clearance (CL) measure?",
        "options": [
            "How much drug is in a tablet",
            "How many litres of blood are cleaned of the drug each hour",
            "How long a tablet takes to dissolve",
            "How strong the drug is",
        ],
        "correct": 1,
    },
    {
        "question": "A drug's half-life is 8 hours. 100 mg is injected. About how much is left 16 hours later?",
        "options": ["50 mg", "25 mg", "12.5 mg", "None"],
        "correct": 1,
    },
    {
        "question": "You double the dose. What happens to the total exposure (AUC)?",
        "options": ["It stays the same", "It doubles", "It halves", "It goes up four times"],
        "correct": 1,
    },
    {
        "question": "Compared with an injection of the same dose, a tablet's peak is usually…",
        "options": ["Higher and earlier", "Lower and later", "Exactly the same", "Higher and later"],
        "correct": 1,
    },
    {
        "question": "Two patients take the same dose but end up with different blood levels. The main reason?",
        "options": [
            "The tablets were different",
            "Their bodies clear the drug at different speeds",
            "Blood tests are random",
            "They cannot: the same dose gives the same level",
        ],
        "correct": 1,
    },
]
QUIZ_RUNS = ("before", "after")


def public_poll(poll_id: str) -> dict[str, Any]:
    poll = POLLS[poll_id]
    return {"id": poll_id, "kind": poll["kind"], "question": poll["question"], "options": poll["options"]}


def public_quiz() -> list[dict[str, Any]]:
    return [{"question": q["question"], "options": q["options"]} for q in QUIZ]


def quiz_score(answers: list[int]) -> int:
    return sum(1 for q, a in zip(QUIZ, answers, strict=False) if a == q["correct"])
