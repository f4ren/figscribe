"""The expression language for fit models: a safe subset of Python arithmetic.

An expression such as ``a * exp(-x / tau) + c`` is parsed with `ast` and checked
against an allow-list: the operators + - * / **, numbers, the variable x, the
model's parameters, the constant pi and a fixed set of NumPy functions. Nothing
is ever passed to `eval`; the checked tree is turned into nested closures.

The same text is the single description of a model: the fit evaluates it, and
`numpy_source` turns it into the NumPy code the code generator writes.
"""

from __future__ import annotations

import ast
import functools
import keyword
import math
import operator
import re
from collections.abc import Callable, Sequence

import numpy as np

MAX_LENGTH = 1000
"""Longer expressions are refused; Python's parser recurses on nesting."""

FUNCTIONS: dict[str, np.ufunc] = {
    name: getattr(np, name)
    for name in (
        "exp",
        "log",
        "log10",
        "sqrt",
        "sin",
        "cos",
        "tan",
        "arcsin",
        "arccos",
        "arctan",
        "sinh",
        "cosh",
        "tanh",
        "abs",
    )
}
"""Named as in NumPy, so that `numpy_source` only has to prefix them."""

CONSTANTS: dict[str, float] = {"pi": np.pi}

VARIABLE = "x"

_OPERATORS: dict[type[ast.operator], Callable] = {
    # The operators the generated script uses, not NumPy's functions: for a
    # single number np.power may round the last bit another way than **.
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
_UNARY: dict[type[ast.unaryop], Callable] = {
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}

Model = Callable[..., np.ndarray]
"""f(x, *parameters) -> y, the signature curve_fit expects."""


class FitError(ValueError):
    """A fit that cannot be set up or run."""


class ExpressionError(FitError):
    """An expression outside the allowed language."""

    def __init__(self, message: str, position: int | None = None) -> None:
        super().__init__(message)
        self.position = position
        """0-based character offset into the expression, where known."""


def compile_expression(source: str, parameters: Sequence[str]) -> Model:
    """Check `source` and return it as f(x, *parameters).

    Raises ExpressionError for anything outside the language, for names that
    are neither x, a parameter nor a constant, and for a parameter that does
    not appear (its uncertainty could not be determined).
    """
    return _compile(source, tuple(parameters))


@functools.lru_cache(maxsize=256)
def _compile(source: str, parameters: tuple[str, ...]) -> Model:
    tree = _parse(source)
    _check_parameters(parameters)
    used: set[str] = set()
    index = {name: i for i, name in enumerate(parameters)}
    body = _build(tree.body, index, used)
    for name in parameters:
        if name not in used:
            raise ExpressionError(
                f"parameter {name!r} does not appear in the expression"
            )

    def model(x, *values):
        with np.errstate(all="ignore"):
            x = np.asarray(x, dtype=float)
            # NumPy numbers: 1 / 0 is inf for them, an error for Python's.
            numbers = tuple(map(np.float64, values))
            return body(x, numbers) + np.zeros_like(x)

    return model


def numpy_source(source: str, x: str | None = None) -> str:
    """The expression as NumPy code: ``exp(x)`` becomes ``np.exp(x)``. With
    `x`, the code that stands for the variable replaces it: ``numpy_source(
    "x / 60", "t - t0")`` is ``(t - t0) / 60``."""
    tree = _parse(source)
    value = None if x is None else ast.parse(x, mode="eval").body

    class Prefix(ast.NodeTransformer):
        def visit_Name(self, node: ast.Name) -> ast.AST:
            if node.id in FUNCTIONS or node.id in CONSTANTS:
                return ast.Attribute(ast.Name("np", ast.Load()), node.id, ast.Load())
            if node.id == VARIABLE and value is not None:
                return value
            return node

    return ast.unparse(Prefix().visit(tree))


def affine(source: str) -> tuple[float, float]:
    """The slope and offset of `source` as a function of x, which must be
    ``a * x + b`` with a above 0 (decision 0047): sums and differences, a
    product with a number, a division by a number, and functions of numbers.
    An ExpressionError, in words, for anything else."""
    slope, offset = _affine(_parse(source).body)
    if not (math.isfinite(slope) and math.isfinite(offset)):
        raise ExpressionError("the formula does not give a finite number")
    if slope <= 0:
        raise ExpressionError(
            "the formula must increase with x: a number alone, x with a minus "
            "sign or a zero times x would not keep the values in order"
        )
    return slope, offset


def _affine(node: ast.AST) -> tuple[float, float]:
    """(slope, offset) of a node; a slope of 0 is a constant."""
    with np.errstate(all="ignore"):
        return _affine_of(node)


def _affine_of(node: ast.AST) -> tuple[float, float]:
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return 0.0, float(node.value)
    if isinstance(node, ast.Name):
        if node.id == VARIABLE:
            return 1.0, 0.0
        if node.id in CONSTANTS:
            return 0.0, float(CONSTANTS[node.id])
        if node.id in FUNCTIONS:
            raise ExpressionError(
                f"{node.id!r} is a function; call it as {node.id}(...)",
                node.col_offset,
            )
        raise ExpressionError(
            f"unknown name {node.id!r}; write the value as {VARIABLE}", node.col_offset
        )
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        a, b = _affine_of(node.operand)
        return (-a, -b) if isinstance(node.op, ast.USub) else (a, b)
    if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
        (a1, b1), (a2, b2) = _affine_of(node.left), _affine_of(node.right)
        if isinstance(node.op, ast.Add):
            return a1 + a2, b1 + b2
        if isinstance(node.op, ast.Sub):
            return a1 - a2, b1 - b2
        if isinstance(node.op, ast.Mult):
            if a1 == 0:
                return b1 * a2, b1 * b2
            if a2 == 0:
                return a1 * b2, b1 * b2
            raise ExpressionError(
                f"{VARIABLE} times {VARIABLE} is not linear", node.col_offset
            )
        if isinstance(node.op, ast.Div):
            if a2 != 0:
                raise ExpressionError(
                    f"the formula can only divide by a number, not by {VARIABLE}",
                    node.col_offset,
                )
            if b2 == 0:
                raise ExpressionError("the formula divides by zero", node.col_offset)
            return a1 / b2, b1 / b2
        if a1 == 0 and a2 == 0:  # a power of numbers
            return 0.0, float(np.power(b1, b2))
        if a2 == 0 and b2 == 1:
            return a1, b1
        raise ExpressionError(f"a power of {VARIABLE} is not linear", node.col_offset)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        name = node.func.id
        if name not in FUNCTIONS:
            raise ExpressionError(f"unknown function {name!r}", node.col_offset)
        if len(node.args) != 1 or node.keywords:
            raise ExpressionError(
                f"{name}() takes exactly one argument", node.col_offset
            )
        a, b = _affine_of(node.args[0])
        if a != 0:
            raise ExpressionError(
                f"{name}({VARIABLE}) is not linear; only + - * / with numbers "
                f"and {VARIABLE} are allowed",
                node.col_offset,
            )
        return 0.0, float(FUNCTIONS[name](b))
    raise ExpressionError(
        f"{_describe(node)} is not allowed in a formula",
        getattr(node, "col_offset", None),
    )


def free_names(source: str) -> list[str]:
    """The names in `source` that are neither x, a function nor a constant:
    the parameters a user means, in the order they first appear."""
    names: list[str] = []
    for node in ast.walk(_parse(source)):
        if isinstance(node, ast.Name) and node.id not in names:
            if node.id != VARIABLE and node.id not in FUNCTIONS | CONSTANTS:
                names.append(node.id)
    return sorted(names, key=lambda n: _first_position(source, n))


def _first_position(source: str, name: str) -> int:
    match = re.search(rf"\b{re.escape(name)}\b", source)
    return match.start() if match else len(source)


def _parse(source: str) -> ast.Expression:
    if not source.strip():
        raise ExpressionError("the expression is empty")
    if len(source) > MAX_LENGTH:
        raise ExpressionError(
            f"the expression is too long (over {MAX_LENGTH} characters)"
        )
    try:
        return ast.parse(source.strip(), mode="eval")
    except SyntaxError as exc:
        position = exc.offset - 1 if exc.offset else None
        raise ExpressionError(f"syntax error: {exc.msg}", position) from None


def _check_parameters(parameters: tuple[str, ...]) -> None:
    seen: set[str] = set()
    for name in parameters:
        if not name.isidentifier() or keyword.iskeyword(name):
            raise ExpressionError(f"{name!r} is not a valid name")
        if name == VARIABLE or name in FUNCTIONS or name in CONSTANTS:
            raise ExpressionError(f"{name!r} is reserved and cannot be a parameter")
        if name in seen:
            raise ExpressionError(f"parameter {name!r} is listed more than once")
        seen.add(name)


Node = Callable[[np.ndarray, tuple], np.ndarray]


def _build(node: ast.AST, index: dict[str, int], used: set[str]) -> Node:
    """Turn a checked node into a closure over (x, parameter values)."""
    if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
        op = _OPERATORS[type(node.op)]
        left, right = _build(node.left, index, used), _build(node.right, index, used)
        return lambda x, p: op(left(x, p), right(x, p))

    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        op = _UNARY[type(node.op)]
        operand = _build(node.operand, index, used)
        return lambda x, p: op(operand(x, p))

    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        # Float, so that 9**9**9 overflows to inf instead of computing a huge int.
        try:
            value = np.float64(node.value)
        except OverflowError:  # a whole number beyond what a float holds
            raise ExpressionError("a number in the formula is too large") from None
        return lambda x, p: value

    if isinstance(node, ast.Name):
        name = node.id
        if name == VARIABLE:
            return lambda x, p: x
        if name in index:
            used.add(name)
            i = index[name]
            return lambda x, p: p[i]
        if name in CONSTANTS:
            value = np.float64(CONSTANTS[name])
            return lambda x, p: value
        if name in FUNCTIONS:
            raise ExpressionError(
                f"{name!r} is a function; call it as {name}(...)", node.col_offset
            )
        raise ExpressionError(f"unknown name {name!r}", node.col_offset)

    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        name = node.func.id
        if name not in FUNCTIONS:
            raise ExpressionError(f"unknown function {name!r}", node.col_offset)
        if (
            len(node.args) != 1
            or node.keywords
            or isinstance(node.args[0], ast.Starred)
        ):
            raise ExpressionError(
                f"{name}() takes exactly one argument", node.col_offset
            )
        func = FUNCTIONS[name]
        argument = _build(node.args[0], index, used)
        return lambda x, p: func(argument(x, p))

    position = getattr(node, "col_offset", None)
    raise ExpressionError(
        f"{_describe(node)} is not allowed in a fit expression", position
    )


def _describe(node: ast.AST) -> str:
    if isinstance(node, ast.Constant):
        return f"the constant {node.value!r}"
    if isinstance(node, ast.BinOp | ast.UnaryOp):
        return f"the operator {type(node.op).__name__}"
    return f"a {type(node).__name__} expression"
