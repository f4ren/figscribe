"""Random projects over all the features (decision 0083's bug hunt, B7).

For each, the list of problems is made without error, the figure is drawn
(refusing data with a DataError is the only way out), the script draws the
same pixels, and every plot left out is in the list. The cases are fixed, so
that CI sees the same ones; before a release, run many more:

    FIGSCRIBE_RANDOM_PROJECTS=1500 python -m pytest -n auto \
        tests/codegen/test_random_projects.py
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from figscribe.io import DataError, load_data
from figscribe.model import validate_references
from figscribe.model.timeaxes import not_on_dates, time_columns_of
from figscribe.process import not_computable
from figscribe.render import export
from tests.codegen.test_equivalence import _assert_same
from tests.random_projects import build

CASES = int(os.environ.get("FIGSCRIBE_RANDOM_PROJECTS", "12"))


@pytest.mark.slow
@pytest.mark.filterwarnings("ignore")
@pytest.mark.parametrize("seed", range(CASES))
def test_a_random_project(tmp_path: Path, seed: int) -> None:
    project = build(seed, tmp_path)
    figure = project.figures[0]
    data = load_data(project, tmp_path)
    validate_references(project)
    issues = validate_references(project, data)
    try:
        export(figure, data, tmp_path / "refused.png")
    except DataError:
        return  # the window shows why; there is nothing to compare
    _assert_same(project, tmp_path)
    is_time = time_columns_of(project)
    left_out = set(not_computable(figure, data)) | {
        artist.id
        for i, axes in enumerate(figure.axes)
        for artist in axes.artists
        if not_on_dates(figure, i, artist, is_time)
    }
    assert left_out <= {issue.object_id for issue in issues}
