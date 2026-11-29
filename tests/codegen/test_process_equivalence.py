"""Smoothing and normalising: the script computes what the preview does."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from figscribe.fit import add_fit, refit
from figscribe.io import load_data
from figscribe.io.csvfile import csv_source
from figscribe.model import (
    Axes,
    AxisSpec,
    Baseline,
    ColumnRef,
    Conversion,
    ErrorBand,
    Figure,
    FitCurve,
    FunctionPlot,
    GridLayout,
    LinePlot,
    Peaks,
    PredefinedFit,
    Project,
    Reduction,
    ReferenceLine,
    ScatterPlot,
    Smoothing,
    validate_references,
)
from figscribe.render.figure import render
from tests.codegen.test_equivalence import _assert_same
from tests.test_process import made
from tests.timedata import log_file

CASES = {
    "savgol": {"smoothing": Smoothing(window=7, order=2)},
    "moving": {"smoothing": Smoothing(method="moving", window=5)},
    "left out and range": {
        "smoothing": Smoothing(window=5),
        "left_out": [4, 9],
        "x_range": (2.0, 15.0),
    },
    "conversion": {
        "smoothing": Smoothing(window=5),
        "x_conversion": Conversion(factor=1 / 60, unit="min"),
        "y_conversion": Conversion(factor=1000.0, unit="mV"),
    },
    "reduction": {
        "smoothing": Smoothing(method="moving", window=3),
        "reduction": Reduction(count=4),
        "left_out": [4],
    },
    "band": {"smoothing": Smoothing(window=5), "band": ErrorBand()},
}

NORMALISED = {
    "max": {"normalize": "max"},
    "area": {"normalize": "area"},
    "after smoothing": {"smoothing": Smoothing(window=5), "normalize": "max"},
    "left out, range and band": {
        "normalize": "area",
        "left_out": [4, 9],
        "x_range": (2.0, 15.0),
        "band": ErrorBand(),
    },
    "conversion and reduction": {
        "normalize": "max",
        "x_conversion": Conversion(factor=1 / 60, unit="min"),
        "reduction": Reduction(count=4),
    },
}


@pytest.mark.parametrize("case", NORMALISED)
def test_normalised(tmp_path: Path, case: str) -> None:
    project, _, _ = made(tmp_path, **NORMALISED[case])
    script = _assert_same(project, tmp_path)
    assert "_norm" in script


def test_a_fit_to_normalised_values(tmp_path: Path) -> None:
    project, _, plot = made(tmp_path, normalize="max")
    fit = FitCurve(target=plot.id, model=PredefinedFit(name="linear"))
    add_fit(project, fit, residuals=True).apply(project)
    refit(project, fit.id, load_data(project, tmp_path)).apply(project)
    script = _assert_same(project, tmp_path)
    assert "dy_norm" in script


@pytest.mark.parametrize("case", CASES)
def test_smoothed(tmp_path: Path, case: str) -> None:
    project, _, _ = made(tmp_path, **CASES[case])
    script = _assert_same(project, tmp_path)
    assert "_smooth" in script


def test_a_fit_and_residuals_of_smoothed_data_on_a_broken_axis(tmp_path) -> None:
    project, data, plot = made(tmp_path, smoothing=Smoothing(window=5))
    project.figures[0].axes[0].x = AxisSpec(breaks=[(8.0, 9.0)])
    fit = FitCurve(target=plot.id, model=PredefinedFit(name="linear"))
    add_fit(project, fit, residuals=True).apply(project)
    refit(project, fit.id, load_data(project, tmp_path)).apply(project)
    _assert_same(project, tmp_path)


def test_a_smoothed_line_beside_the_raw_one(tmp_path: Path) -> None:
    project, _, plot = made(tmp_path)
    smooth = LinePlot(x=plot.x, y=plot.y, smoothing=Smoothing(), color="C3")
    project.figures[0].axes[0].artists.append(smooth)
    script = _assert_same(project, tmp_path)
    assert script.count("savgol_filter(") == 1


@pytest.mark.parametrize(
    "broken",
    [
        {"smoothing": Smoothing(window=15), "left_out": list(range(8, 20))},
        {"normalize": "max", "y_conversion": Conversion(formula="x - 10")},
        {"normalize": "area", "x_range": (50.0, 60.0)},
    ],
    ids=["too few rows", "nothing above zero", "no row in the range"],
)
def test_what_cannot_be_computed_is_left_out_by_both(tmp_path, broken) -> None:
    project, _, plot = made(tmp_path, **broken)
    other = LinePlot(x=plot.x, y=plot.y, color="C1", label="raw")
    project.figures[0].axes[0].artists.append(other)
    fit = FitCurve(target=plot.id, model=PredefinedFit(name="linear"))
    add_fit(project, fit, residuals=True).apply(project)
    script = _assert_same(project, tmp_path)
    assert script.count("is not drawn:") == 3  # the plot, its fit, its residuals
    assert "savgol_filter(" not in script and "_norm" not in script


BASELINES = {
    "linear in ranges": {"baseline": Baseline(ranges=[(0.0, 5.0), (15.0, 19.0)])},
    "constant of all": {"baseline": Baseline(shape="constant")},
    "polynomial": {"baseline": Baseline(shape="polynomial", degree=3)},
    "left out, range, smoothed, normalised": {
        "baseline": Baseline(ranges=[(2.0, 8.0)]),
        "smoothing": Smoothing(window=5),
        "normalize": "max",
        "left_out": [4, 9],
        "x_range": (2.0, 15.0),
        "band": ErrorBand(),
    },
    "conversion and reduction": {
        "baseline": Baseline(ranges=[(0.0, 0.2)]),
        "x_conversion": Conversion(factor=1 / 60, unit="min"),
        "reduction": Reduction(count=4),
    },
}


@pytest.mark.parametrize("case", BASELINES)
def test_baselines(tmp_path: Path, case: str) -> None:
    project, _, _ = made(tmp_path, **BASELINES[case])
    script = _assert_same(project, tmp_path)
    assert "Polynomial.fit(" in script


PEAKS = {
    "labels": {"peaks": Peaks(prominence=0.1)},
    "markers only": {"peaks": Peaks(prominence=0.1, labels=False), "color": "C2"},
    "dips with decimals": {"peaks": Peaks(prominence=0.1, dips=True, decimals=2)},
    "further apart, left out and range": {
        "peaks": Peaks(distance=4),
        "left_out": [4],
        "x_range": (2.0, 15.0),
    },
    "after everything": {
        "baseline": Baseline(shape="constant"),
        "smoothing": Smoothing(window=5),
        "normalize": "max",
        "peaks": Peaks(),
    },
    "of fewer points": {
        "reduction": Reduction(count=2),
        "peaks": Peaks(prominence=0.05),
    },
}


@pytest.mark.parametrize("comma", [False, True], ids=["point", "comma"])
@pytest.mark.parametrize("case", PEAKS)
def test_peaks(tmp_path: Path, case: str, comma: bool) -> None:
    project, _, _ = made(tmp_path, **PEAKS[case])
    project.figures[0].decimal_comma = comma
    script = _assert_same(project, tmp_path)
    assert "find_peaks(" in script


def test_peaks_on_broken_axes_and_beside_another_panel(tmp_path: Path) -> None:
    project, _, _ = made(tmp_path, peaks=Peaks(prominence=0.1))
    panel = project.figures[0].axes[0]
    panel.x = AxisSpec(breaks=[(8.0, 11.0)])
    panel.y = AxisSpec(limits=(0.5, 3.5))
    _assert_same(project, tmp_path)


@pytest.mark.parametrize(
    "plot",
    [
        {"peaks": Peaks(), "x_range": (100.0, 200.0)},
        {"peaks": Peaks(), "left_out": list(range(20))},
        {"peaks": Peaks(labels=False), "x_range": (100.0, 200.0)},
    ],
    ids=["no row in the range", "every row left out", "no triangles either"],
)
def test_peaks_of_nothing(tmp_path: Path, plot) -> None:
    project, _, _ = made(tmp_path, **plot)
    _assert_same(project, tmp_path)


@pytest.mark.parametrize("labels", [True, False])
def test_every_peak_within_a_break(tmp_path: Path, labels: bool) -> None:
    peaks = Peaks(prominence=0.5, labels=labels)
    project, _, _ = made(tmp_path, peaks=peaks)
    project.figures[0].axes[0].x = AxisSpec(breaks=[(1.0, 18.5)])
    _assert_same(project, tmp_path)


def test_labels_and_triangles_in_one_panel(tmp_path: Path) -> None:
    project, _, plot = made(tmp_path, peaks=Peaks(prominence=0.1))
    other = LinePlot(x=plot.x, y=plot.y, color="C1", peaks=Peaks(labels=False))
    project.figures[0].axes[0].artists.append(other)
    script = _assert_same(project, tmp_path)
    assert script.count(".margins(y=") == 1
    assert "marked with triangles" in script


@pytest.mark.parametrize("name", ["classic", "ggplot", "grayscale"])
def test_a_style_does_not_change_the_dpi_of_the_script(tmp_path, name: str) -> None:
    project, _, _ = made(tmp_path)
    project.figures[0].stylesheet = name
    _assert_same(project, tmp_path)


@pytest.mark.parametrize(
    "artists",
    [[], [ReferenceLine(at=2.0)], [ReferenceLine(orientation="vertical", at=2.0)]],
    ids=["empty", "a horizontal line", "a vertical line"],
)
def test_a_panel_without_data_under_rounded_limits(tmp_path: Path, artists) -> None:
    project, _, plot = made(tmp_path)
    figure = project.figures[0]
    figure.stylesheet = "classic"  # axes.autolimit_mode: round_numbers
    figure.layout = GridLayout(cols=2)
    figure.axes.append(Axes(col=1, artists=artists))
    _assert_same(project, tmp_path)


@pytest.mark.parametrize("line", [True, False], ids=["with a line", "alone"])
def test_room_for_labels_keeps_the_rounded_limits(tmp_path: Path, line: bool) -> None:
    project, _, _ = made(tmp_path, peaks=Peaks(prominence=0.1))
    figure = project.figures[0]
    figure.stylesheet = "classic"
    if line:
        at = ReferenceLine(orientation="vertical", at=9.0)
        figure.axes[0].artists.append(at)
    _assert_same(project, tmp_path)


@pytest.mark.parametrize("off", [0, 1], ids=["the first", "the second"])
@pytest.mark.parametrize("dates", [False, True], ids=["numbers", "dates"])
def test_minor_ticks_off_on_one_of_two_shared_panels(tmp_path, off, dates) -> None:
    if dates:
        source = csv_source(log_file(tmp_path), tmp_path)
        x = ColumnRef(source=source.id, column="time")
        y = ColumnRef(source=source.id, column="T")
        project = Project(sources=[source], figures=[Figure()])
    else:
        project, _, plot = made(tmp_path)
        x, y = plot.x, plot.y
    panels = [Axes(row=i, artists=[LinePlot(x=x, y=y)]) for i in range(2)]
    panels[off].x = AxisSpec(minor_ticks=False)
    figure = project.figures[0]
    figure.axes = panels
    figure.layout = GridLayout(rows=2, share_x="col")
    _assert_same(project, tmp_path)


@pytest.mark.parametrize("limits", [(-1.0, 15.0), (15.0, -1.0), (0.0, 15.0)])
@pytest.mark.parametrize("inverted", [False, True])
def test_a_range_below_zero_on_a_log_axis(tmp_path, limits, inverted) -> None:
    project, data, _ = made(tmp_path)
    spec = AxisSpec(scale="log", limits=limits, inverted=inverted)
    project.figures[0].axes[0].x = spec
    _assert_same(project, tmp_path)
    problems = [i.message for i in validate_references(project, data)]
    assert any("typed x range reaches zero or below" in p for p in problems)


@pytest.mark.parametrize("field", ["x", "y"])
def test_ticks_typed_far_closer_than_the_range(tmp_path: Path, field: str) -> None:
    """Matplotlib's minor ticks follow the first two typed ticks: millions of
    them across a wide range would stop the window."""
    project, data, _ = made(tmp_path)
    spec = AxisSpec(ticks=[1.0, 1.00001], limits=(0.0, 19.0))
    setattr(project.figures[0].axes[0], field, spec)
    problems = [i.message for i in validate_references(project, data)]
    assert any("minor ticks" in p for p in problems)
    script = _assert_same(project, tmp_path)
    assert f"{field}axis.minorticks_on()" not in script


@pytest.mark.parametrize("empty", [0, 1], ids=["the first", "the second"])
def test_rounded_limits_of_an_axis_shared_with_an_empty_panel(tmp_path, empty):
    project, _, plot = made(tmp_path)
    # Ends that rounding to the ticks moves.
    rows = "".join(f"{i * 600},{np.sin(i):.4f},0.1\n" for i in range(41))
    (tmp_path / "d.csv").write_text("x,y,dy\n" + rows)
    source = csv_source(tmp_path / "d.csv", tmp_path)
    project.sources = [source.model_copy(update={"id": project.sources[0].id})]
    figure = project.figures[0]
    panels = [Axes(row=i) for i in range(2)]
    panels[1 - empty].artists = [ScatterPlot(x=plot.x, y=plot.y)]
    figure.axes = panels
    figure.width_mm, figure.height_mm = 175.0, 120.0
    figure.stylesheet = "classic"
    figure.layout = GridLayout(rows=2, share_x="col")
    _assert_same(project, tmp_path)


@pytest.mark.parametrize("off", [0, 1], ids=["the first", "the second"])
def test_minor_ticks_off_on_one_of_two_broken_shared_panels(tmp_path, off) -> None:
    project, _, plot = made(tmp_path)
    panels = [Axes(row=i, artists=[LinePlot(x=plot.x, y=plot.y)]) for i in range(2)]
    panels[0].x = AxisSpec(breaks=[(8.0, 11.0)])
    panels[off].x = panels[off].x.model_copy(update={"minor_ticks": False})
    figure = project.figures[0]
    figure.axes = panels
    figure.layout = GridLayout(rows=2, share_x="col")
    _assert_same(project, tmp_path)


@pytest.mark.parametrize("log", [0, 1], ids=["the first is log", "the second"])
@pytest.mark.parametrize("what", ["function", "fit"])
def test_curves_where_a_partner_makes_the_axis_log(tmp_path, log, what) -> None:
    project, data, plot = made(tmp_path, x_range=(1.0, 19.0))
    panels = [Axes(row=i, artists=[]) for i in range(2)]
    curve = 1 - log
    line = LinePlot(x=plot.x, y=plot.y, x_range=(1.0, 19.0))
    panels[curve].artists.append(line)
    panels[log].artists.append(LinePlot(x=plot.x, y=plot.y, x_range=(1.0, 19.0)))
    panels[log].x = AxisSpec(scale="log")
    if what == "function":
        panels[curve].artists.append(FunctionPlot(expression="x / 5"))
    figure = project.figures[0]
    figure.axes = panels
    figure.layout = GridLayout(rows=2, share_x="col")
    if what == "fit":
        fit = FitCurve(
            target=line.id,
            model=PredefinedFit(name="linear"),
            curve_range=(0.01, 19.0),
        )
        add_fit(project, fit).apply(project)
        refit(project, fit.id, load_data(project, tmp_path)).apply(project)
    _assert_same(project, tmp_path)


@pytest.mark.parametrize("log", [0, 1], ids=["the first is log", "the second"])
@pytest.mark.parametrize("inverted", [False, True])
def test_a_bad_range_for_a_log_axis_of_a_partner(tmp_path, log, inverted) -> None:
    project, data, plot = made(tmp_path)
    panels = [Axes(row=i, artists=[LinePlot(x=plot.x, y=plot.y)]) for i in range(2)]
    panels[log].x = AxisSpec(scale="log")
    panels[1 - log].x = AxisSpec(limits=(-5.0, 15.0), inverted=inverted)
    figure = project.figures[0]
    figure.axes = panels
    figure.layout = GridLayout(rows=2, share_x="col")
    _assert_same(project, tmp_path)
    problems = [i.message for i in validate_references(project, data)]
    assert any("typed x range reaches zero or below" in p for p in problems)


@pytest.mark.parametrize("typed", [0, 1], ids=["typed on top", "typed below"])
@pytest.mark.parametrize("divisions", [None, 5], ids=["automatic", "divisions"])
def test_close_typed_ticks_on_one_of_two_shared_panels(
    tmp_path, typed, divisions
) -> None:
    """The minor ticks of both follow them: thousands, unless left off."""
    project, data, plot = made(tmp_path)
    panels = [
        Axes(
            row=i,
            x=AxisSpec(minor_divisions=divisions),
            artists=[LinePlot(x=plot.x, y=plot.y)],
        )
        for i in range(2)
    ]
    panels[typed].x.ticks = [0.0, 0.01, 0.02]
    figure = project.figures[0]
    figure.axes = panels
    figure.layout = GridLayout(rows=2, share_x="col")
    drawn = render(figure, data)
    for ax in drawn.axes:
        assert len(ax.xaxis.get_minorticklocs()) <= 250
    _assert_same(project, tmp_path)
    problems = [i.message for i in validate_references(project, data)]
    assert not any("Locator" in p for p in problems)


@pytest.mark.parametrize("style", ["classic", "default"])
@pytest.mark.parametrize("orientation", ["horizontal", "vertical"])
@pytest.mark.parametrize("below", [False, True], ids=["alone", "below data"])
def test_a_panel_with_only_a_reference_line(
    tmp_path, style, orientation, below
) -> None:
    project, data, plot = made(tmp_path)
    figure = project.figures[0]
    figure.stylesheet = style
    line = ReferenceLine(orientation=orientation, at=0.4)
    figure.axes = [Axes(artists=[line])]
    if below:
        figure.axes = [
            Axes(row=0, artists=[LinePlot(x=plot.x, y=plot.y)]),
            Axes(row=1, artists=[line]),
        ]
        figure.layout = GridLayout(rows=2, share_x="col")
    _assert_same(project, tmp_path)


def test_a_style_file_with_a_dpi_of_its_own(tmp_path) -> None:
    project, _, _ = made(tmp_path)
    style = tmp_path / "own.mplstyle"
    style.write_text("savefig.dpi: 50\n", encoding="utf-8")
    project.figures[0].stylesheet = str(style)
    _assert_same(project, tmp_path)
