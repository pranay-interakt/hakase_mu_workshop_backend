"""The Python students type, read safely.

A student types one line: the formula after `return`, or a call to their
functions in the console. It is parsed by Python's own parser, then checked
node by node: only numbers, the function's parameters, + - * / ** and
brackets, and the maths functions exp, log, log10, sqrt, abs, min, max (also
written math.exp or np.exp). Anything else (names, attributes, imports,
strings, comparisons) is refused with words a beginner can act on.

What passes is compiled into a real Python function over NumPy floats, so
dividing by zero gives inf rather than an exception, a negative number to a
fractional power gives nan rather than a complex number, and the finished
tool can run a student's function over a whole time grid in one call.
"""

from __future__ import annotations

import ast
import math
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass

import numpy as np

MAX_LENGTH = 300


class PyError(Exception):
    """A line that cannot be read or worked out, in plain words."""


def _log(x, base=None):
    return np.log(x) if base is None else np.log(x) / np.log(base)


def _min(*values):
    out = values[0]
    for value in values[1:]:
        out = np.minimum(out, value)
    return out


def _max(*values):
    out = values[0]
    for value in values[1:]:
        out = np.maximum(out, value)
    return out


#: name: (fewest values, most values, the function)
MATH: dict[str, tuple[int, int, Callable]] = {
    "exp": (1, 1, np.exp),
    "log": (1, 2, _log),
    "log10": (1, 1, np.log10),
    "sqrt": (1, 1, np.sqrt),
    "abs": (1, 1, np.abs),
    "min": (1, 20, _min),
    "max": (1, 20, _max),
}
CONSTANTS = {"pi": math.pi}
PREFIXES = {"math", "np", "numpy"}

StudentFn = Callable[..., float]


@dataclass(frozen=True)
class Fn:
    """One of the student's functions, as the console calls it."""

    params: tuple[str, ...]
    call: StudentFn


def clean_line(text: str) -> str:
    """The expression a student meant: tabs, a comment and `return` removed."""
    line = text.replace("\t", " ")
    if "#" in line:
        line = line[: line.index("#")]
    line = line.strip()
    if line == "return" or line.startswith(("return ", "return(")):
        line = line[6:].strip()
    return line


_ALLOWED = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_ .+-*/(),")


def _precheck(text: str) -> None:
    """The mistakes people make most, caught before Python sees them."""
    for char in text:
        if char in _ALLOWED:
            continue
        if char == "^":
            raise PyError("In Python, a power is written ** (for example x ** 2), not ^.")
        if char == "×":
            raise PyError("Use * to multiply, not ×.")
        if char == "÷":
            raise PyError("Use / to divide, not ÷.")
        if char in "−–—":
            raise PyError("That minus sign was pasted from a document: type it as - from the keyboard.")
        if char == "=":
            raise PyError("Only the formula goes here, after return: no = sign.")
        if char in "[]{}":
            raise PyError("Use round brackets ( ) only.")
        if char in "\"'":
            raise PyError("Only numbers and names here, no quotes.")
        if char == "%":
            raise PyError("% is not used here. For a share, divide: x / 100.")
        raise PyError(f'Python does not understand "{char}" here.')


_TWO_VALUES = re.compile(r"[\w.)]\s+[\w(]")


def _parse(text: str) -> ast.expr:
    if not text:
        raise PyError("Type the formula first.")
    if len(text) > MAX_LENGTH:
        raise PyError("That line is too long.")
    _precheck(text)
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError as error:
        message = (error.msg or "").lower()
        if "never closed" in message or ("was not closed" in message):
            raise PyError("A bracket ( is opened but not closed.") from None
        if "unmatched ')'" in message:
            raise PyError("There is a closing bracket ) with no opening one.") from None
        if "forgot a comma" in message or _TWO_VALUES.search(text):
            raise PyError("Something is missing between two values: they need a + - * or / between them.") from None
        if "eof" in message or (error.offset or 0) > len(text):
            raise PyError("The formula ends too early: something is missing at the end.") from None
        raise PyError("Python cannot read this line. Check the brackets and the signs between values.") from None
    except (RecursionError, MemoryError, ValueError):
        raise PyError("That line is too complicated.") from None
    return tree.body


def _bare(node: ast.expr) -> str | None:
    """`exp`, `math.exp` or `np.exp` as `exp`; None for anything else."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in PREFIXES:
        return node.attr
    return None


def _closest(name: str, choices) -> str | None:
    lower = name.lower()
    return next((choice for choice in choices if choice.lower() == lower), None)


class _Checker(ast.NodeTransformer):
    """Refuses anything but arithmetic, and rewrites numbers as NumPy floats."""

    def __init__(self, params: tuple[str, ...], functions: Mapping[str, Fn]):
        self.params = params
        self.functions = functions

    def generic_visit(self, node):  # every node not handled below
        raise PyError("Use only numbers, names, + - * / ** and round brackets here.")

    def visit_BinOp(self, node: ast.BinOp):
        if isinstance(node.op, ast.BitXor):
            raise PyError("In Python, a power is written ** (for example x ** 2), not ^.")
        if isinstance(node.op, ast.FloorDiv):
            raise PyError("Use a single / to divide.")
        if not isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)):
            raise PyError("Use only + - * / and ** between values.")
        node.left = self.visit(node.left)
        node.right = self.visit(node.right)
        return node

    def visit_UnaryOp(self, node: ast.UnaryOp):
        if not isinstance(node.op, (ast.USub, ast.UAdd)):
            raise PyError("Use only + - * / and ** between values.")
        node.operand = self.visit(node.operand)
        return node

    def visit_Constant(self, node: ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise PyError("Only numbers and names here.")
        return ast.copy_location(ast.Call(ast.Name("_f", ast.Load()), [ast.Constant(float(node.value))], []), node)

    def visit_Tuple(self, node: ast.Tuple):
        raise PyError("Only one formula here: a comma separates values inside brackets, like exp(-k * t).")

    def visit_Name(self, node: ast.Name):
        name = node.id
        if name in self.params:
            return node
        if name in CONSTANTS:
            return ast.copy_location(ast.Call(ast.Name("_f", ast.Load()), [ast.Constant(CONSTANTS[name])], []), node)
        if name in MATH or name in self.functions:
            raise PyError(f"{name} is a function: write it with brackets, {name}(…).")
        near = _closest(name, self.params)
        if near:
            raise PyError(f'"{name}" is not a name here. Capitals matter in Python: did you mean {near}?')
        if self.params:
            raise PyError(f'"{name}" is not a name here. You can use {", ".join(self.params)}.')
        raise PyError(f'"{name}" is not a name here. Use numbers and your functions.')

    def visit_Attribute(self, node: ast.Attribute):
        name = _bare(node)
        if name in CONSTANTS:
            return ast.copy_location(ast.Call(ast.Name("_f", ast.Load()), [ast.Constant(CONSTANTS[name])], []), node)
        if name in MATH:
            raise PyError(f"{name} is a function: write it with brackets, {name}(…).")
        raise PyError("Python does not know that name here.")

    def visit_Call(self, node: ast.Call):
        if node.keywords or any(isinstance(arg, ast.Starred) for arg in node.args):
            raise PyError("Give the values in order, separated by commas, without names.")
        name = _bare(node.func)
        if name is None:
            raise PyError("Only the maths functions and your own functions can be called.")
        args = [self.visit(arg) for arg in node.args]
        if name in MATH and (isinstance(node.func, ast.Attribute) or name not in self.functions):
            low, high = MATH[name][0], MATH[name][1]
            if not low <= len(args) <= high:
                count = str(low) if low == high else f"{low} or more" if high > 2 else f"{low} or {high}"
                raise PyError(f"{name}() takes {count} value{'s' if high > 1 else ''} in its brackets.")
            return ast.copy_location(ast.Call(ast.Name(name, ast.Load()), args, []), node)
        if isinstance(node.func, ast.Name) and name in self.functions:
            want = self.functions[name].params
            if len(args) != len(want):
                raise PyError(f"{name}() takes {len(want)} value{'s' if len(want) != 1 else ''}: {', '.join(want)}.")
            return ast.copy_location(ast.Call(ast.Name(name, ast.Load()), args, []), node)
        near = _closest(name, [*MATH, *self.functions])
        if near:
            raise PyError(f"There is no {name}(). Capitals matter in Python: did you mean {near}()?")
        raise PyError(f"There is no function called {name}() here.")


def _globals(functions: Mapping[str, Fn]) -> dict:
    out: dict = {"__builtins__": {}, "_f": np.float64}
    out.update({name: spec[2] for name, spec in MATH.items()})
    out.update({name: fn.call for name, fn in functions.items()})
    return out


def _build(body: ast.expr, params: tuple[str, ...], functions: Mapping[str, Fn]) -> Callable:
    checked = _Checker(params, functions).visit(body)
    lam = ast.Lambda(
        args=ast.arguments(posonlyargs=[], args=[ast.arg(name) for name in params], kwonlyargs=[], kw_defaults=[], defaults=[]),
        body=checked,
    )
    tree = ast.fix_missing_locations(ast.Expression(lam))
    return eval(compile(tree, "<student>", "eval"), _globals(functions))  # noqa: S307 - checked above


def compile_function(source: str, params: tuple[str, ...] | list[str]) -> StudentFn:
    """A student's return line as a function of its parameters. Raises PyError."""
    params = tuple(params)
    fn = _build(_parse(clean_line(source)), params, {})

    def call(*values):
        with np.errstate(all="ignore"):
            return fn(*values)

    return call


def evaluate(line: str, functions: Mapping[str, Fn]) -> float:
    """One line typed in the console, worked out. Raises PyError."""
    fn = _build(_parse(clean_line(line)), (), functions)
    try:
        with np.errstate(all="ignore"):
            value = fn()
        return float(np.asarray(value, dtype=float))
    except PyError:
        raise
    except Exception:  # noqa: BLE001 - a student's line, whatever went wrong
        raise PyError("That line could not be worked out.") from None


def functions_called(line: str) -> set[str]:
    """The functions a line calls, by name ("math.exp" as "exp")."""
    try:
        body = _parse(clean_line(line))
    except PyError:
        return set()
    return {name for node in ast.walk(body) if isinstance(node, ast.Call) and (name := _bare(node.func))}


def short(value: float | None) -> str:
    """A number for a big display: three significant figures, 8.66 or 3.18."""
    if value is None or not math.isfinite(value):
        return show(value)
    if value == 0:
        return "0"
    if abs(value) >= 1000:
        return f"{round(value):,}"
    text = f"{value:.3g}"
    return text if "e" not in text else show(value)


def show(value: float | None) -> str:
    """A number as Python would print it, kept short: 0.08, 8.6643, 125."""
    if value is None:
        return "nothing"
    if math.isnan(value):
        return "nan"
    if math.isinf(value):
        return "inf" if value > 0 else "-inf"
    if value == 0:
        return "0"
    if abs(value) >= 1e6 or abs(value) < 1e-4:
        return f"{value:.3e}"
    short = float(f"{value:.5g}")
    return str(int(short)) if short.is_integer() else repr(short)
