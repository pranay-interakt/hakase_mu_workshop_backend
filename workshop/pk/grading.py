"""A student's code made into functions, their tests run, their answers
checked, and which steps are done. All of it here, on the server."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from ..content.course import QUESTIONS, STEP_BY_N, STEPS, Question, Step
from .expr import Fn, PyError, compile_function, evaluate, functions_called, show
from .model import REFERENCE, close, same


def compile_step(step: Step, code: str | None) -> tuple[Callable[..., Any] | None, str | None]:
    """The student's function, or why it cannot be read."""
    if not code or not code.strip():
        return None, None
    try:
        return compile_function(code, step.params), None
    except PyError as error:
        return None, str(error)


def student_functions(code: dict[str, str]) -> dict[str, Fn]:
    """Every function the student has written that Python can read."""
    out: dict[str, Fn] = {}
    for step in STEPS:
        fn, _ = compile_step(step, code.get(step.fn))
        if fn is not None:
            out[step.fn] = Fn(step.params, fn)
    return out


def _value(fn: Callable[..., Any], args: list[float]) -> float | None:
    try:
        value = float(fn(*[float(a) for a in args]))
    except Exception:  # noqa: BLE001 - a student's function, whatever went wrong
        return None
    return value


def run_tests(step: Step, code: str | None) -> dict[str, Any]:
    fn, error = compile_step(step, code)
    if error is None and fn is None:
        error = "Type the formula after return first."
    results = []
    for args, note in step.tests:
        expected = REFERENCE[step.fn](*args)
        got = _value(fn, args) if fn is not None else None
        results.append(
            {
                "call": f"{step.fn}({', '.join(show(float(a)) for a in args)})",
                "note": note,
                "expected": show(expected),
                "got": show(got) if got is not None else "nothing",
                "pass": got is not None and same(got, expected),
            }
        )
    return {"error": error, "results": results, "passed": error is None and all(r["pass"] for r in results)}


def tests_pass(step: Step, code: str | None) -> bool:
    fn, error = compile_step(step, code)
    if fn is None:
        return False
    return all((got := _value(fn, args)) is not None and same(got, REFERENCE[step.fn](*args)) for args, _ in step.tests)


def check_answer(question: Question, line: str, fns: dict[str, Fn], volunteer: dict[str, Any]) -> dict[str, Any]:
    """Right only when the line calls the student's own function and gives
    the right number."""
    text = line.strip()
    if not text:
        return {"output": None, "error": None, "right": False, "message": None, "value": None}
    try:
        value = evaluate(text, fns)
    except PyError as error:
        return {"output": str(error), "error": True, "right": False, "message": None, "value": None}
    expected = question.answer(volunteer)
    uses = question.use in functions_called(text) and question.use in fns
    if close(value, expected) and uses:
        return {"output": show(value), "error": False, "right": True, "message": None, "value": value}
    if not uses:
        message = (
            f"Work it out with your {question.use}() function: type the call with the numbers from the question."
            if question.use in fns
            else f"Write {question.use}() first: its tests must pass."
        )
    else:
        message = f"That gives {show(value)}, which is not it yet. Check the numbers, and that they are in the right order."
    return {
        "output": show(value),
        "error": False,
        "right": False,
        "message": message,
        "value": value if math.isfinite(value) else None,
    }


def answered(question: Question, solved: dict[str, str], fns: dict[str, Fn], volunteer: dict[str, Any]) -> bool:
    line = solved.get(question.id)
    return line is not None and check_answer(question, line, fns, volunteer)["right"]


def done_steps(work: dict[str, Any], volunteer: dict[str, Any]) -> list[int]:
    """Steps whose tests pass and whose question was answered with the student's own function."""
    fns = student_functions(work["code"])
    return [
        step.n
        for step in STEPS
        if tests_pass(step, work["code"].get(step.fn)) and answered(step.question, work["solved"], fns, volunteer)
    ]


def working_functions(code: dict[str, str]) -> dict[str, Any]:
    """The functions whose tests pass: what the finished tool runs on."""
    out = {}
    for step in STEPS:
        fn, _ = compile_step(step, code.get(step.fn))
        if fn is not None and tests_pass(step, code.get(step.fn)):
            out[step.fn] = fn
    return out


def solved_value(work: dict[str, Any], question_id: str) -> float | None:
    """What a solved question's line gives now, with the student's functions as they are."""
    line = work["solved"].get(question_id)
    if not line:
        return None
    try:
        value = evaluate(line, student_functions(work["code"]))
    except PyError:
        return None
    return value if math.isfinite(value) else None


def step_of(n: int) -> Step | None:
    return STEP_BY_N.get(n)


def question_of(question_id: str) -> Question | None:
    return QUESTIONS.get(question_id)
