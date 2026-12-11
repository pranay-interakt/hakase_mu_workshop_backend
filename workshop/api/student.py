"""What a student's screen asks for. The page shows; this works everything out:
the tests, the answers, which steps are done, the tool and the challenge."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field

from .. import work as works
from ..content import course
from ..content.drug import (
    ADULT,
    CHALLENGE,
    CHECKS,
    CHECKS_NOTE,
    INPUT_SETS,
    INTERVALS,
    PATIENTS,
    RANGE,
    TABLETS,
    TITLE,
    volunteer,
)
from ..db import now
from ..notebook import notebook_for
from ..pk import grading
from ..pk.expr import short, show
from ..pk.model import area_to_last, tail_area
from ..pk.tool import analyse, check_plan, score_plan, simulate
from ..results import board, poll_counts, quiz_results
from .deps import Context, problem

LAST_STEP = len(course.STEPS)


class CodeIn(BaseModel):
    step: int = Field(ge=1, le=LAST_STEP)
    code: str = Field(max_length=300)


class AskIn(BaseModel):
    question: str = Field(max_length=4)
    line: str = Field(max_length=200)


class ScreenIn(BaseModel):
    screen: int = Field(ge=1, le=works.TOOL_SCREEN)


class TabIn(BaseModel):
    tab: str = Field(pattern="^(simulate|analyse)$")


class SimIn(BaseModel):
    sim: dict[str, Any]


class AnalyseIn(BaseModel):
    analyse: dict[str, Any]


class PlanIn(BaseModel):
    kind: str = Field(max_length=10)
    dose: float
    every: int


class StuckIn(BaseModel):
    stuck: bool


class VoteIn(BaseModel):
    poll: str = Field(max_length=10)
    choice: int = Field(ge=0, le=10)


class QuizIn(BaseModel):
    run: str = Field(max_length=10)
    answers: list[int] = Field(max_length=20)


def _answer_view(question: course.Question, work: dict[str, Any], fns, vol) -> dict[str, Any] | None:
    line = work["solved"].get(question.id)
    if line is None:
        return None
    checked = grading.check_answer(question, line, fns, vol)
    if not checked["right"]:
        return None
    return {
        "line": line,
        "output": checked["output"],
        "display": short(checked["value"]),
        "units": question.units,
        "lesson": question.lesson(vol),
    }


def status(work: dict[str, Any], vol: dict[str, Any], part: int) -> dict[str, Any]:
    """Everything the screen shows about a student's progress, worked out here."""
    fns = grading.student_functions(work["code"])
    steps, done = {}, []
    for step in course.STEPS:
        code = work["code"].get(step.fn, "")
        passed = grading.tests_pass(step, code)
        answer = _answer_view(step.question, work, fns, vol) if passed else None
        if passed and answer:
            done.append(step.n)
        steps[step.n] = {"typed": bool(code.strip()), "passed": passed, "answer": answer}
    reachable = [n for n in range(1, LAST_STEP + 1) if course.STEP_BY_N[n].part <= part and all(m in done for m in range(1, n))]
    if part >= 4 and len(done) == LAST_STEP:
        reachable.append(works.TOOL_SCREEN)
    slices = None
    if steps[6]["passed"] and steps[6]["answer"] and "slice_area" in fns:
        slice_fn = fns["slice_area"].call
        samples = vol["samples"]
        rows = [
            {"t1": t1, "t2": t2, "c1": c1, "c2": c2, "area": show(float(slice_fn(c1, c2, t1, t2)))}
            for (t1, c1), (t2, c2) in zip(samples, samples[1:], strict=False)
        ]
        slices = {
            "rows": rows,
            "total": round(area_to_last(samples, lambda *a: float(slice_fn(*a))), 1),
            "tail": round(tail_area(samples), 1),
            "last": samples[-1][0],
        }
    return {
        "part": part,
        "done": done,
        "reachable": reachable,
        "steps": steps,
        "bonus": {q.id: _answer_view(q, work, fns, vol) for q in course.BONUS.values()},
        "slices": slices,
        "clearance": grading.solved_value(work, "q7") if 7 in done else None,
    }


def course_view(vol: dict[str, Any]) -> dict[str, Any]:
    """The text of the workshop for one student: their volunteer in the questions."""

    def question(q: course.Question) -> dict[str, Any]:
        return {"id": q.id, "use": q.use, "ask": q.ask(vol), "units": q.units, "hint": q.hint}

    return {
        "title": TITLE,
        "parts": [{"n": p.n, "title": p.title, "steps": p.steps} for p in course.PARTS],
        "steps": [
            {
                "n": s.n,
                "part": s.part,
                "fn": s.fn,
                "params": list(s.params),
                "doc": s.doc,
                "title": s.title,
                "read": s.read,
                "formula": s.formula,
                "formula_note": s.formula_note,
                "code": s.code,
                "question": question(s.question),
            }
            for s in course.STEPS
        ],
        "bonus": {str(part): question(q) for part, q in course.BONUS.items()},
        "volunteer": vol,
        "tool": {
            "patients": PATIENTS,
            "tablets": TABLETS,
            "intervals": INTERVALS,
            "range": RANGE,
            "adult": ADULT,
            "challenge": {
                "name": CHALLENGE["patient"]["name"],
                "about": CHALLENGE["patient"]["about"],
                "CL": CHALLENGE["CL"],
                "V": CHALLENGE["V"],
                "low": CHALLENGE["low"],
                "high": CHALLENGE["high"],
                "dose_min": CHALLENGE["dose_min"],
                "dose_max": CHALLENGE["dose_max"],
                "dose_step": CHALLENGE["dose_step"],
                "times_faster": round(CHALLENGE["CL"] / ADULT["CL"], 2),
            },
            "checks": CHECKS,
            "checks_note": CHECKS_NOTE,
            "input_sets": INPUT_SETS,
        },
    }


def router(ctx: Context) -> APIRouter:
    api = APIRouter(prefix="/api/me")
    db = ctx.db
    student = ctx.student

    def load(person: dict[str, Any]) -> dict[str, Any]:
        return works.read(person["progress"])

    def mutate(person: dict[str, Any], change: Callable[[dict[str, Any]], None]) -> dict[str, Any]:
        """Change a student's work and keep their done steps and clearance up to date, in one transaction."""
        vol = volunteer(person["volunteer"])
        with db.write() as dbx:
            row = dbx.execute("SELECT progress, done FROM participants WHERE id = ?", (person["id"],)).fetchone()
            work = works.read(row["progress"] if row else None)
            before = set(json.loads(row["done"] or "[]")) if row else set()
            change(work)
            done = grading.done_steps(work, vol)
            clearance = grading.solved_value(work, "q7") if 7 in done else None
            text = works.dump(work)
            dbx.execute(
                "UPDATE participants SET progress = ?, step = ?, done = ?, clearance = ?, last_seen = ? WHERE id = ?",
                (text, work["screen"], json.dumps(done), clearance, now(), person["id"]),
            )
            # A student who was stuck and has now finished a step has moved on: off the help list.
            if set(done) - before:
                dbx.execute("UPDATE participants SET stuck_since = NULL WHERE id = ?", (person["id"],))
        return work

    # -- live state --------------------------------------------------------------------------

    @api.get("")
    def me(person: dict[str, Any] = Depends(student)) -> dict[str, Any]:
        sid = person["session_id"]
        if now() - person["last_seen"] > 4:
            with db.write() as dbx:
                dbx.execute("UPDATE participants SET last_seen = ? WHERE id = ?", (now(), person["id"]))
        s = ctx.session_row(sid)
        poll = None
        if s["poll"] in course.POLLS:
            vote = db.one(
                "SELECT choice FROM votes WHERE session_id = ? AND poll = ? AND participant_id = ?",
                (sid, s["poll"], person["id"]),
            )
            poll = {
                **course.public_poll(s["poll"]),
                "mine": vote["choice"] if vote else None,
                "revealed": bool(s["poll_revealed"]),
            }
            if s["poll_revealed"]:
                source = course.POLLS[s["poll"]]
                poll.update(poll_counts(db, sid, s["poll"]), correct=source["correct"], explain=source["explain"])
        quiz = None
        if s["quiz"] in course.QUIZ_RUNS:
            mine = db.one(
                "SELECT answers, score FROM quiz_answers WHERE session_id = ? AND run = ? AND participant_id = ?",
                (sid, s["quiz"], person["id"]),
            )
            quiz = {
                "run": s["quiz"],
                "questions": course.public_quiz(),
                "revealed": bool(s["quiz_revealed"]),
                "mine": {"answers": json.loads(mine["answers"]), "score": mine["score"]} if mine else None,
            }
            if s["quiz_revealed"]:
                quiz["correct"] = [q["correct"] for q in course.QUIZ]
                quiz["results"] = quiz_results(db, sid, s["quiz"])
        plan = json.loads(person["plan"]) if person["plan"] else None
        challenge: dict[str, Any] = {"open": bool(s["challenge_open"]), "revealed": bool(s["challenge_revealed"]), "mine": plan}
        if s["challenge_revealed"]:
            ranked = board(db, sid, bool(s["names_on_board"]), limit=0)
            challenge.update(
                board=ranked[:10], rank=next((r["rank"] for r in ranked if r["id"] == person["id"]), None), entries=len(ranked)
            )
        return {
            "me": {
                "id": person["id"],
                "name": person["name"],
                "volunteer": person["volunteer"],
                "stuck": person["stuck_since"] is not None,
            },
            "session": {"title": s["title"], "part": s["part"], "version": s["version"]},
            "poll": poll,
            "quiz": quiz,
            "challenge": challenge,
        }

    @api.get("/course")
    def my_course(person: dict[str, Any] = Depends(student)) -> dict[str, Any]:
        return course_view(volunteer(person["volunteer"]))

    @api.get("/work")
    def my_work(person: dict[str, Any] = Depends(student)) -> dict[str, Any]:
        work = load(person)
        return {"work": work, "status": status(work, volunteer(person["volunteer"]), person["s_part"])}

    # -- the steps ---------------------------------------------------------------------------

    @api.put("/code")
    def save_code(body: CodeIn, person: dict[str, Any] = Depends(student)) -> dict[str, Any]:
        """Typing, saved as it goes; the tests run only on Run."""
        step = course.STEP_BY_N[body.step]
        mutate(person, lambda work: work["code"].__setitem__(step.fn, body.code))
        return {"saved": True}

    @api.post("/run")
    def run(body: CodeIn, person: dict[str, Any] = Depends(student)) -> dict[str, Any]:
        step = course.STEP_BY_N[body.step]
        work = mutate(person, lambda w: w["code"].__setitem__(step.fn, body.code))
        return {
            "run": grading.run_tests(step, body.code),
            "status": status(work, volunteer(person["volunteer"]), person["s_part"]),
        }

    @api.post("/ask")
    def ask(body: AskIn, person: dict[str, Any] = Depends(student)) -> dict[str, Any]:
        question = course.QUESTIONS.get(body.question)
        if question is None:
            raise problem(404, "There is no such question.")
        vol = volunteer(person["volunteer"])
        work = load(person)
        fns = grading.student_functions(work["code"])
        checked = grading.check_answer(question, body.line, fns, vol)
        if checked["right"]:
            work = mutate(person, lambda w: w["solved"].__setitem__(question.id, body.line.strip()))
        answer = {
            "output": checked["output"],
            "error": checked["error"],
            "right": checked["right"],
            "message": checked["message"],
        }
        if checked["right"]:
            answer.update(units=question.units, lesson=question.lesson(vol))
        return {"answer": answer, "status": status(work, vol, person["s_part"])}

    @api.put("/screen")
    def go(body: ScreenIn, person: dict[str, Any] = Depends(student)) -> dict[str, Any]:
        mutate(person, lambda w: w.__setitem__("screen", body.screen))
        return {"screen": body.screen}

    # -- the tool ----------------------------------------------------------------------------

    def tool_functions(person: dict[str, Any]) -> dict[str, Any]:
        return grading.working_functions(load(person)["code"])

    @api.put("/tool/tab")
    def tab(body: TabIn, person: dict[str, Any] = Depends(student)) -> dict[str, Any]:
        mutate(person, lambda w: w["tool"].__setitem__("tab", body.tab))
        return {"tab": body.tab}

    @api.post("/tool/simulate")
    def run_simulate(body: SimIn, person: dict[str, Any] = Depends(student)) -> dict[str, Any]:
        sim = works.clean_sim(body.sim)
        mutate(person, lambda w: w["tool"].__setitem__("sim", sim))
        return {"sim": sim, **simulate(sim, tool_functions(person))}

    @api.post("/tool/analyse")
    def run_analyse(body: AnalyseIn, person: dict[str, Any] = Depends(student)) -> dict[str, Any]:
        inputs = works.clean_analyse(body.analyse)
        mutate(person, lambda w: w["tool"].__setitem__("analyse", inputs))
        if not inputs["samples"]:
            vol = volunteer(person["volunteer"])
            inputs = {"dose": vol["dose"], "samples": vol["samples"]}
        return {"analyse": inputs, **analyse(inputs, tool_functions(person))}

    def checked_plan(body: PlanIn) -> dict[str, Any]:
        c = CHALLENGE
        if (
            body.kind not in TABLETS
            or body.every not in INTERVALS
            or not c["dose_min"] <= body.dose <= c["dose_max"]
            or body.dose % c["dose_step"]
        ):
            raise problem(
                422,
                f"Choose a tablet, a dose from {c['dose_min']} to {c['dose_max']} mg "
                f"in steps of {c['dose_step']} mg, and how often.",
            )
        return {"kind": body.kind, "dose": int(round(body.dose)), "every": body.every}

    @api.post("/challenge/check")
    def check(body: PlanIn, person: dict[str, Any] = Depends(student)) -> dict[str, Any]:
        plan = checked_plan(body)
        mutate(person, lambda w: w.__setitem__("plan", plan))
        return {"plan": plan, **check_plan(plan["kind"], plan["dose"], plan["every"], tool_functions(person))}

    @api.post("/challenge")
    def send_plan(body: PlanIn, person: dict[str, Any] = Depends(student)) -> dict[str, Any]:
        s = ctx.session_row(person["session_id"])
        if not s["challenge_open"]:
            raise problem(409, "The challenge is not open.")
        plan = checked_plan(body)
        score = score_plan(plan["kind"], plan["dose"], plan["every"])
        result = {**plan, **score, "at": now()}
        with db.write() as dbx:
            dbx.execute(
                "UPDATE participants SET plan = ?, plan_percent = ?, plan_at = ? WHERE id = ?",
                (json.dumps(result), score["percent"], result["at"], person["id"]),
            )
        return result

    @api.get("/notebook")
    def notebook(person: dict[str, Any] = Depends(student)) -> Response:
        work = load(person)
        vol = volunteer(person["volunteer"])
        analysed = work["tool"]["analyse"]
        samples = analysed["samples"] or vol["samples"]
        dose = analysed["dose"] or vol["dose"]
        return Response(
            notebook_for(work, person["name"], samples, dose),
            media_type="application/x-ipynb+json",
            headers={"Content-Disposition": 'attachment; filename="my_pk_tool.ipynb"'},
        )

    # -- the class -----------------------------------------------------------------------------

    @api.post("/stuck")
    def stuck(body: StuckIn, person: dict[str, Any] = Depends(student)) -> dict[str, Any]:
        with db.write() as dbx:
            dbx.execute("UPDATE participants SET stuck_since = ? WHERE id = ?", (now() if body.stuck else None, person["id"]))
        return {"stuck": body.stuck}

    @api.post("/vote")
    def vote(body: VoteIn, person: dict[str, Any] = Depends(student)) -> dict[str, Any]:
        s = ctx.session_row(person["session_id"])
        if s["poll"] != body.poll or s["poll_revealed"]:
            raise problem(409, "That question has closed.")
        if body.choice >= len(course.POLLS[body.poll]["options"]):
            raise problem(422, "That is not one of the answers.")
        with db.write() as dbx:
            dbx.execute(
                "INSERT INTO votes (session_id, poll, participant_id, choice, at) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT (session_id, poll, participant_id) DO UPDATE SET choice = excluded.choice, at = excluded.at",
                (s["id"], body.poll, person["id"], body.choice, now()),
            )
        return {"mine": body.choice}

    @api.post("/quiz")
    def answer_quiz(body: QuizIn, person: dict[str, Any] = Depends(student)) -> dict[str, Any]:
        s = ctx.session_row(person["session_id"])
        if s["quiz"] != body.run or s["quiz_revealed"]:
            raise problem(409, "The quiz has closed.")
        sizes = [len(q["options"]) for q in course.QUIZ]
        if len(body.answers) != len(sizes) or any(not 0 <= a < n for a, n in zip(body.answers, sizes, strict=True)):
            raise problem(422, "Answer every question.")
        score = course.quiz_score(body.answers)
        with db.write() as dbx:
            if dbx.execute(
                "SELECT 1 FROM quiz_answers WHERE session_id = ? AND run = ? AND participant_id = ?",
                (s["id"], body.run, person["id"]),
            ).fetchone():
                raise problem(409, "You have already sent your answers.")
            dbx.execute(
                "INSERT INTO quiz_answers (session_id, run, participant_id, answers, score, at) VALUES (?, ?, ?, ?, ?, ?)",
                (s["id"], body.run, person["id"], json.dumps(body.answers), score, now()),
            )
        return {"sent": True}

    return api
