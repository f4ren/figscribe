"""A formula computes the very same numbers in figscribe and in the script, to
the last bit: a fit that is poorly determined turns one bit into visibly other
parameters."""

from __future__ import annotations

import numpy as np
import pytest

from figscribe.fit.expression import compile_expression, numpy_source
from figscribe.fit.models import PREDEFINED, predefined

X = np.random.default_rng(0).uniform(0.1, 30.0, 41)

FORMULAS = {
    **{name: source for name, (source, _) in PREDEFINED.items()},
    "cubic": predefined("polynomial", 3)[0],
    "reciprocal": "a * x**-1",
    "root": "a * x**0.5 + x**2.0",
    "powers": "a * (x - 3)**2 + x**3 + x**+2 + 2**x",
    "constants": "a * x**pi + 9**9**2",
}


@pytest.mark.parametrize("name", FORMULAS)
def test_bit_for_bit_with_the_script(name: str) -> None:
    source = FORMULAS[name]
    parameters = sorted(
        {"a", "b", "mu", "sigma", "c", "x0", "gamma", "tau", "c0", "c1", "c2", "c3"}
        & set(__import__("re").findall(r"[a-z_]\w*", source))
    )
    model = compile_expression(source, parameters)
    code = compile(numpy_source(source), name, "eval")
    rng = np.random.default_rng(1)
    for _ in range(2000):  # single numbers round differently only now and then
        values = [np.float64(v) for v in rng.uniform(0.5, 30.0, len(parameters))]
        with np.errstate(all="ignore"):
            script = eval(  # noqa: S307 - the code the script would hold
                code, {"np": np, "x": X, **dict(zip(parameters, values, strict=True))}
            )
        np.testing.assert_array_equal(model(X, *values), script + np.zeros_like(X))


def test_a_number_too_large_still_overflows_to_infinity() -> None:
    assert np.isinf(compile_expression("a * 9**9**9", ["a"])(X, 1.0)).all()


def test_plain_numbers_do_not_raise_where_numpy_gives_infinity() -> None:
    """Parameters may arrive as Python floats, which raise on 1/0."""
    assert np.isinf(compile_expression("x + 1 / a", ["a"])(X, 0.0)).all()
    assert np.isinf(compile_expression("x + a ** b", ["a", "b"])(X, 9.0, 999.0)).all()
