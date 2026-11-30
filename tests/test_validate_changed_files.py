"""The problem list is read while data files change or go: it says what is
wrong and never raises."""

from __future__ import annotations

from pathlib import Path

import pytest

from figscribe.io import load_data
from figscribe.model import (
    Annotation,
    AxisSpec,
    ReferenceLine,
    loads,
    validate_references,
)
from tests.gui.everything import build


def _changed(text: str) -> str:
    return text + "9,9,9,9\n"


def _renamed(text: str) -> str:
    return text.replace("t,U,dU,T", "t,V,dU,T", 1)


def _words(text: str) -> str:
    return text.replace("1.00000", "abc").replace("0.00,", "abc,")


def _empty(text: str) -> str:
    return "t,U,dU,T\ns,V,V,K\n"


def _dates(text: str) -> str:
    head, units, *rows = text.splitlines()
    rows = [f"2026-11-{1 + i:02d}," + r.split(",", 1)[1] for i, r in enumerate(rows)]
    return "\n".join([head, units, *rows]) + "\n"


@pytest.mark.parametrize("trusted", [False, True], ids=["as saved", "taken as it is"])
@pytest.mark.parametrize(
    "how",
    [_changed, _renamed, _words, _empty, _dates, None],
    ids=lambda f: str(getattr(f, "__name__", "gone")).strip("_"),
)
def test_the_problem_list_never_raises(tmp_path: Path, how, trusted) -> None:
    project = loads(build(tmp_path).read_text(encoding="utf-8"))
    for axes in project.figures[0].axes:
        axes.x = AxisSpec(limits=(0.0, 5.0))
        axes.y = AxisSpec(limits=(0.0, 10.0))
        axes.artists.append(ReferenceLine(orientation="vertical", at=2.0))
        axes.artists.append(Annotation(text="n", position=(1.0, 2.0)))
    path = tmp_path / "scan.csv"
    if how is None:
        path.unlink()
    else:
        path.write_text(how(path.read_text(encoding="utf-8")), encoding="utf-8")
        if trusted:  # as if the new version had been taken, columns and all
            import hashlib

            scan = project.sources[0]
            scan.sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
    validate_references(project, load_data(project, tmp_path))
