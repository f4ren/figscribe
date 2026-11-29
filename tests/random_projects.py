"""Random projects over all the features, for tests/codegen/test_random_projects.py.

A seed gives the same project every time: data with numbers, dates and gaps
from a text, HDF5 or spreadsheet file, and a figure of one to three panels
whose plots take their settings at random, with fits, marks and axis settings.
Impossible settings are drawn too, as a new version of a file brings them.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import numpy as np

from figscribe.commands import CommandError
from figscribe.convert import plot_data
from figscribe.fit import FitError, add_fit, refit
from figscribe.io import DataError, load_data
from figscribe.io.csvfile import csv_source
from figscribe.io.hdf5file import hdf5_source
from figscribe.io.sheetfile import sheet_source
from figscribe.model import (
    Annotation,
    Axes,
    AxisSpec,
    Baseline,
    ColumnRef,
    Conversion,
    ErrorBand,
    ErrorbarPlot,
    Figure,
    FitCurve,
    FunctionPlot,
    GridLayout,
    Histogram,
    Legend,
    LinePlot,
    PanelLabels,
    Peaks,
    PredefinedFit,
    Project,
    Reduction,
    ReferenceLine,
    ScatterPlot,
    ShadedSpan,
    Smoothing,
)
from tests.hdf5files import write_h5
from tests.sheetfiles import write_xlsx

N = 41


def data_files(d: Path, rng):
    """A file of numbers, dates and values, in one of the formats."""
    t = np.arange(N) * float(rng.choice([1.0, 0.25, 600.0]))
    stamps = np.datetime64("2026-03-28T20:00:00") + (
        np.arange(N) * int(rng.choice([1, 60, 3600, 86400 * 3]))
    ).astype("timedelta64[s]")
    y = (
        2
        + np.sin(np.arange(N) / 3)
        + 2 * np.exp(-(((np.arange(N) - 15) / 2.0) ** 2))
        + rng.normal(0, 0.05, N)
    )
    n = rng.normal(0, 1, N)
    dy = 0.05 + 0.1 * rng.random(N)
    gaps = rng.random() < 0.3
    if gaps:
        for i in rng.choice(N, 3, replace=False):
            y[i] = np.nan
    kind = rng.choice(["csv", "csv", "csv", "csvcomma", "h5", "xlsx"])
    names = ["t", "time", "y", "n", "dy"]
    if kind.startswith("csv"):
        comma = kind == "csvcomma"

        def f(v):
            s = f"{v:.6g}"
            return s.replace(".", ",") if comma else s

        sep = ";" if comma else ","
        rows = [sep.join(names)]
        for i in range(N):
            rows.append(
                sep.join(
                    [
                        f(t[i]),
                        str(stamps[i]).replace("T", " "),
                        f(y[i]),
                        f(n[i]),
                        f(dy[i]),
                    ]
                )
            )
        p = d / "data.csv"
        p.write_text("\n".join(rows) + "\n")
        src = csv_source(p, d, delimiter=sep, decimal="," if comma else ".")
    elif kind == "h5":
        text = np.array([str(s).encode() for s in stamps])
        p = write_h5(
            d / "data.h5", {"g/t": t, "g/time": text, "g/y": y, "g/n": n, "g/dy": dy}
        )
        src = hdf5_source(p, d, dataset="/g")
    else:
        rows = [names] + [
            [
                float(t[i]),
                stamps[i].astype(datetime),
                None if np.isnan(y[i]) else float(y[i]),
                float(n[i]),
                float(dy[i]),
            ]
            for i in range(N)
        ]
        p = d / "data.xlsx"
        write_xlsx(p, {"s": rows})
        src = sheet_source(p, d)
    return src, kind


def pick(rng, p):
    return rng.random() < p


def make_plot(rng, ref, dated):
    """A plot with its settings drawn at random."""
    kind = rng.choice(["line", "scatter", "errorbar"])
    x = ref("time") if dated else ref("t")
    y = ref(str(rng.choice(["y", "y", "n"])))
    kw = {"x": x, "y": y}
    if kind == "errorbar" and pick(rng, 0.8):
        kw["yerr"] = ref("dy")
    if pick(rng, 0.25):
        if dated:
            f, u = [(1.0, "s"), (1 / 60, "min"), (1 / 3600, "h"), (1 / 86400, "days")][
                rng.integers(4)
            ]
            kw["x_conversion"] = Conversion(factor=f, from_start=True, unit=u)
        else:
            kw["x_conversion"] = [
                Conversion(factor=1 / 60, unit="min"),
                Conversion(factor=1000.0, from_start=True, unit="ms"),
                Conversion(formula="x * 2 + 5"),
            ][rng.integers(3)]
    if pick(rng, 0.2):
        kw["y_conversion"] = [
            Conversion(factor=1000.0, unit="mV"),
            Conversion(formula="x * 3 - 1"),
            Conversion(factor=2.0, from_start=True),
        ][rng.integers(3)]
    if pick(rng, 0.2):
        kw["left_out"] = sorted(
            int(i) for i in rng.choice(N, rng.integers(1, 6), replace=False)
        )
    if pick(rng, 0.12):
        kw["reduction"] = Reduction(
            method=str(rng.choice(["mean", "median", "every", "interval"])),
            count=int(rng.integers(2, 8)),
            width=float(rng.choice([1.0, 3.0, 1000.0])),
            keep_last=pick(rng, 0.5),
            replace_left_out=pick(rng, 0.3),
        )
    if pick(rng, 0.15):
        ranges = []
        if pick(rng, 0.5):
            ranges = [(-1e12, 1e12)] if pick(rng, 0.2) else None
        kw["baseline"] = Baseline(
            shape=str(rng.choice(["constant", "linear", "polynomial"])),
            degree=int(rng.integers(2, 5)),
            ranges=ranges or [],
        )
    if pick(rng, 0.2):
        m = str(rng.choice(["savgol", "moving"]))
        w = int(rng.choice([3, 5, 11, 41, 43]))
        kw["smoothing"] = Smoothing(method=m, window=w, order=min(2, w - 1))
    if pick(rng, 0.2):
        kw["normalize"] = str(rng.choice(["max", "area"]))
    if pick(rng, 0.2):
        kw["peaks"] = Peaks(
            prominence=None
            if pick(rng, 0.6)
            else float(rng.choice([0.01, 0.3, 100.0])),
            distance=int(rng.choice([1, 5])),
            dips=pick(rng, 0.3),
            labels=pick(rng, 0.6),
            decimals=None if pick(rng, 0.6) else int(rng.integers(0, 3)),
        )
    if kind == "line":
        cls = LinePlot
        if pick(rng, 0.3):
            kw["marker"] = "o"
    elif kind == "scatter":
        cls = ScatterPlot
    else:
        cls = ErrorbarPlot
        if kw.get("yerr") is not None and pick(rng, 0.2):
            kw["band"] = ErrorBand()
    if pick(rng, 0.3):
        kw["label"] = str(rng.choice(["a", "time", "peaks", "base"]))
    if pick(rng, 0.05):
        kw["visible"] = False
    return cls(**kw)


def set_ranges(rng, plot, data):
    """x_range and baseline ranges in what the plot shows."""
    try:
        shown = plot_data(
            plot.model_copy(
                update={
                    "baseline": None,
                    "smoothing": None,
                    "normalize": None,
                    "reduction": None,
                    "x_range": None,
                }
            ),
            data,
        )
    except Exception:
        return
    x = shown.x[np.isfinite(shown.x)]
    if not x.size:
        return
    lo, hi = float(x.min()), float(x.max())
    span = hi - lo or 1.0
    if pick(rng, 0.2):
        a, b = sorted(rng.uniform(lo, hi, 2))
        if b > a:
            plot.x_range = (float(a), float(b))
    if plot.baseline is not None and pick(rng, 0.6):
        plot.baseline = plot.baseline.model_copy(
            update={"ranges": [(lo, lo + 0.25 * span), (hi - 0.25 * span, hi)]}
        )


def build(seed: int, d: Path) -> Project:
    """The project of `seed`, its data written into the folder `d`."""
    rng = np.random.default_rng(seed)
    src, kind = data_files(d, rng)

    def ref(c):
        return ColumnRef(source=src.id, column=c)

    project = Project(figscribe_version="fuzz", sources=[src])
    data = load_data(project, d)
    npanels = int(rng.choice([1, 1, 2, 2, 3]))
    share = str(rng.choice(["none", "col", "all"]))
    dated_all = pick(rng, 0.3)
    panels = []
    for i in range(npanels):
        dated = dated_all if share != "none" or pick(rng, 0.7) else not dated_all
        plots = [
            make_plot(rng, ref, dated) for _ in range(int(rng.choice([1, 1, 2, 3])))
        ]
        for p in plots:
            set_ranges(rng, p, data)
        ax = {"row": i, "artists": plots}
        right = pick(rng, 0.15) and len(plots) > 1
        if right:
            plots[-1].axis = "right"
            ax["y_right"] = AxisSpec(label="r", unit="V")
        for name in ("x", "y"):
            spec = {}
            if pick(rng, 0.2):
                spec["label"] = name
                spec["unit"] = "V"
            if pick(rng, 0.1):
                spec["inverted"] = True
            if pick(rng, 0.07):
                spec["scale"] = "log"
            if pick(rng, 0.08):
                spec["minor_ticks"] = False
            if pick(rng, 0.15):
                try:
                    sh = plot_data(plots[0], data)
                    v = getattr(sh, name)
                    v = v[np.isfinite(v)]
                    if v.size > 1 and v.max() > v.min():
                        a, b = float(v.min()), float(v.max())
                        which = rng.integers(3)
                        if which == 0:
                            spec["limits"] = (a - 0.1 * (b - a), a + 0.7 * (b - a))
                        elif which == 1 and "scale" not in spec:
                            spec["breaks"] = [(a + 0.4 * (b - a), a + 0.6 * (b - a))]
                        else:
                            spec["ticks"] = [a, (a + b) / 2, b]
                except Exception:
                    pass
            if pick(rng, 0.1) and "breaks" not in spec:
                spec["number_format"] = "scientific"
                spec["decimals"] = 1
            ax[name] = AxisSpec(**spec)
        if pick(rng, 0.3):
            ax["legend"] = Legend()
        if pick(rng, 0.15):
            ax["grid"] = True
        extra = []
        try:
            sh = plot_data(plots[0], data)
            xs = sh.x[np.isfinite(sh.x)]
            ys = sh.y[np.isfinite(sh.y)]
            if xs.size and ys.size:
                mx, my = float(np.median(xs)), float(np.median(ys))
                if pick(rng, 0.12):
                    extra.append(ReferenceLine(orientation="vertical", at=mx))
                if pick(rng, 0.08):
                    extra.append(
                        ShadedSpan(orientation="horizontal", start=my, end=my + 0.5)
                    )
                if pick(rng, 0.1):
                    extra.append(
                        Annotation(
                            text="n",
                            position=(mx, my),
                            arrow_to=(mx, my + 0.2) if pick(rng, 0.5) else None,
                        )
                    )
        except Exception:
            pass
        if pick(rng, 0.05):
            extra.append(Histogram(values=ref("n")))
        if pick(rng, 0.05):
            extra.append(FunctionPlot(expression="x / 20"))
        ax["artists"] = plots + extra
        panels.append(Axes(**ax))
    layout = GridLayout(rows=npanels, cols=1, share_x=share)
    fig = {
        "axes": panels,
        "layout": layout,
        "width_mm": float(rng.choice([85, 175])),
        "height_mm": float(40 + 40 * npanels),
    }
    if pick(rng, 0.1):
        fig["decimal_comma"] = True
    if pick(rng, 0.1):
        fig["stylesheet"] = str(rng.choice(["classic", "ggplot", "bmh"]))
    if pick(rng, 0.1):
        fig["open_frame"] = True
    if pick(rng, 0.1):
        fig["panel_labels"] = PanelLabels()
    project.figures = [Figure(**fig)]
    # fits
    for panel in list(project.figures[0].axes):
        target = panel.artists[0]
        if pick(rng, 0.25):
            fit = FitCurve(
                target=target.id,
                model=PredefinedFit(name=str(rng.choice(["linear", "gaussian"]))),
            )
            try:
                add_fit(project, fit, residuals=pick(rng, 0.4)).apply(project)
                refit(project, fit.id, load_data(project, d)).apply(project)
            except (FitError, CommandError, DataError):
                pass
    return project
