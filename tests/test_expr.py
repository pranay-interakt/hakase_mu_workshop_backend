"""The Python students type: read safely, worked out like Python, mistakes explained."""

import math

import numpy as np
import pytest

from workshop.pk.expr import Fn, PyError, clean_line, compile_function, evaluate, functions_called, show


def fns():
    return {
        "elimination_rate": Fn(("CL", "V"), compile_function("CL / V", ("CL", "V"))),
        "half_life": Fn(("k",), compile_function("log(2) / k", ("k",))),
    }


def test_a_formula_works_like_python() -> None:
    tablet = compile_function("F * dose * ka / (V * (ka - k)) * (exp(-k * t) - exp(-ka * t))", ("dose", "F", "ka", "V", "k", "t"))
    assert tablet(350, 1, 2, 35, 0.08, 12) == pytest.approx(3.98846756, rel=1e-9)
    curve = tablet(350, 1, 2, 35, 0.08, np.array([0.0, 1.0, 2.0]))
    assert curve[0] == 0 and curve[2] == pytest.approx(8.6857099, rel=1e-7)
    assert evaluate("2 ** 3 ** 2", {}) == 512  # ** groups from the right, as in Python
    assert evaluate("-2 ** 2", {}) == -4
    assert evaluate(
        "math.exp(1) + np.log(math.pi) + log(8, 2) + log10(100) + sqrt(16) + abs(-1) + min(3, 1, 2) + max(1, 5)", {}
    ) == pytest.approx(math.e + math.log(math.pi) + 3 + 2 + 4 + 1 + 1 + 5)


def test_return_comments_and_tabs_are_allowed() -> None:
    assert clean_line("\treturn CL / V   # k") == "CL / V"
    assert compile_function("return(CL / V)", ("CL", "V"))(2.8, 35) == pytest.approx(0.08)


def test_the_console_calls_the_students_functions() -> None:
    assert evaluate("half_life(elimination_rate(2.8, 35))", fns()) == pytest.approx(8.664339757)
    assert functions_called("half_life(elimination_rate(2.8, 35)) + math.exp(1)") == {"half_life", "elimination_rate", "exp"}


def test_numbers_that_go_wrong_give_inf_or_nan_not_a_crash() -> None:
    assert evaluate("1 / 0", {}) == math.inf
    assert math.isnan(evaluate("(-8) ** 0.5", {}))
    assert evaluate("9 ** 9 ** 9 ** 9", {}) == math.inf
    assert math.isnan(evaluate("log(-1)", {}))


@pytest.mark.parametrize(
    "line, words",
    [
        ("2 ^ 3", "**"),
        ("2 × 3", "*"),
        ("2 ÷ 3", "/"),
        ("2 − 3", "keyboard"),
        ("x = 3", "no = sign"),
        ("[1]", "round brackets"),
        ("(1 + 2", "not closed"),
        ("1 + 2)", "no opening"),
        ("2 3", "missing between"),
        ("exp", "write it with brackets"),
        ("Exp(1)", "did you mean exp()"),
        ("exp(1, 2)", "takes 1 value"),
        ("elimination_rate(1)", "takes 2 values"),
        ("nothing(1)", "no function called"),
        ("1 if 1 else 2", "only numbers"),
        ("1 < 2", "Python does not understand"),
        ("1 // 2", "single /"),
        ("", "Type the formula"),
        ("1, 2", "Only one formula"),
        ("'a'", "no quotes"),
        ("x" * 301, "too long"),
    ],
)
def test_mistakes_are_explained(line: str, words: str) -> None:
    with pytest.raises(PyError) as error:
        evaluate(line, fns())
    assert words in str(error.value)


def test_a_typo_in_a_name_points_to_the_right_one() -> None:
    with pytest.raises(PyError, match="did you mean k"):
        compile_function("log(2) / K", ("k",))
    with pytest.raises(PyError, match="You can use CL, V"):
        compile_function("CL / volume", ("CL", "V"))


@pytest.mark.parametrize(
    "attack",
    [
        "__import__('os').system('ls')",
        "__import__",
        "().__class__",
        "exp.__globals__",
        "math.__dict__",
        "np.load(1)",
        "open(1)",
        "eval(1)",
        "getattr(exp, 1)",
        "_f(1)",
        "lambda: 1",
        "[x for x in 1]",
        "exp(*1)",
        "exp(x=1)",
        "(1).real",
        "np.exp.__call__(1)",
        "a.b",
        "globals()",
    ],
)
def test_nothing_but_arithmetic_gets_through(attack: str) -> None:
    with pytest.raises(PyError):
        evaluate(attack, fns())


def test_deep_nesting_is_refused_not_crashed() -> None:
    with pytest.raises(PyError):
        evaluate("(" * 200 + "1" + ")" * 200, {})


def test_numbers_are_shown_like_python_kept_short() -> None:
    assert [show(v) for v in (0.08, 8.664339757, 125.0, 0, math.nan, math.inf, -math.inf, 1e7, 0.00001)] == [
        "0.08",
        "8.6643",
        "125",
        "0",
        "nan",
        "inf",
        "-inf",
        "1.000e+07",
        "1.000e-05",
    ]
