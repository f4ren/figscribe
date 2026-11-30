"""Writing the script: header, data, fits, figure, panels, saving.

Every Matplotlib call here mirrors one in `figscribe.render.figure`, with the
same arguments where they change the drawing; arguments that only repeat
Matplotlib's own default are left out, so the script reads like one written
by hand. The renderer passes some values explicitly that a style sheet could
otherwise change (line widths, marker sizes, legend location); those are kept.
"""

from __future__ import annotations

import keyword
import os
import re
import textwrap
from datetime import date
from pathlib import Path
from string import ascii_lowercase

import matplotlib.style
import numpy as np

from figscribe import __version__
from figscribe.allan import samples
from figscribe.convert import expression, plot_data, scale_expression, time_expression
from figscribe.fit import (
    fitted_points,
    free_parameters,
    numpy_source,
    parameter_names,
)
from figscribe.fit.expression import numpy_source as numpy_code
from figscribe.function import (
    divides,
    log_x,
    problem,
    sets_limits,
    uses_x,
    x_span,
)
from figscribe.function import values as function_values
from figscribe.io import load_data
from figscribe.io.errors import DataError
from figscribe.io.files import resolve_path
from figscribe.io.sheetfile import column_letters
from figscribe.model import (
    FILE_SOURCES,
    AllanDeviationPlot,
    Annotation,
    ArrayRef,
    Axes,
    AxisSpec,
    ColorMesh,
    ColumnRef,
    Conversion,
    CsvSource,
    DataSource,
    ErrorbarPlot,
    ExpressionFit,
    Figure,
    FitCurve,
    FunctionPlot,
    Hdf5Source,
    Histogram,
    ImagePlot,
    Legend,
    LinePlot,
    NumpySource,
    Project,
    ReferenceLine,
    ResidualPlot,
    ScatterPlot,
    ShadedSpan,
    SheetSource,
)
from figscribe.model.breaks import Breaks, effective_breaks
from figscribe.model.sharing import sharing_group, typed_limits, typed_ticks
from figscribe.model.timeaxes import (
    as_dates,
    date_axis,
    not_on_dates,
    peaks_on_dates,
    showable,
    time_columns_of,
)
from figscribe.process import (
    PROMINENCE,
    degree_of,
    not_computable,
    outside_breaks,
    peak_rows,
    peaks_of,
)
from figscribe.render.breaks import curve_parts, overlapping
from figscribe.render.figure import (
    COORDS,
    CURVE_POINTS,
    LEFT_OUT_COLOR,
    MM_PER_INCH,
    NO_LINE,
    DataProvider,
    aligned_axes,
    band_options,
    banded,
    like_the_plot,
    render,
    tick_ranges,
)
from figscribe.render.labels import (
    axis_label,
    panel_label_options,
    panel_labels,
    unit_shown,
)
from figscribe.render.layout import (
    creation_order,
    hidden_tick_labels,
    inset_parent,
    share_partner,
    sharing_specs,
)
from figscribe.render.peaks import (
    LABEL_ROOM,
    MARK_OFFSET,
    MARK_ROOM,
    peak_label,
    peak_mark,
)
from figscribe.render.ticks import (
    DATE_FORMATS,
    DATE_STEPS,
    comma_formatter,
    counted_interval,
    grid_calls,
    minor_numbers,
    minor_ticks,
    scaling,
    tick_style,
    ticks_that_fit,
    zero_below,
)
from figscribe.times import ZONE, date_text

WIDTH = 88
DEFAULT_ZORDER = {
    "scatter": 1.0,
    "histogram": 1.0,
    "annotation": 3.0,
    "span": 1.0,
    "image": 0.0,
    "colormesh": 1.0,
}
"""Matplotlib's own z-order per kind; 2 (lines) for the rest."""
RESERVED = {
    "np",
    "plt",
    "fig",
    "grid",
    "ax",
    "x",
    "HERE",
    "Path",
    "hashlib",
    "curve_fit",
    "popt",
    "popt_free",
    "pcov",
    "perr",
    "name",
    "value",
    "error",
    "valid",
    "image",
    "mesh",
    "handles",
    "labels",
    "label",
    "right_handles",
    "right_labels",
    "line",
    "decimal_comma",
    "power_of_ten",
    "CommaFormatter",
    "CommaLogFormatter",
    "MinorLogNumbers",
    "colorbar",
    *(f"colorbar{i}" for i in range(2, 100)),
    "squeezed",
    "across_breaks",
    "cut_out",
    "Shape",
    "PathCollection",
    # Builtins the script calls, which a column of the name would hide.
    *"abs all any dict enumerate float int isinstance len list map max min".split(),
    *"open print range round sorted str sum super tuple zip SystemExit".split(),
}


def script_name(figure: Figure) -> str:
    """A file name for the figure's script: its name, made safe."""
    return f"{_slug(figure.name) or 'figure'}.py"


def file_stems(figures: list[Figure]) -> list[str]:
    """A file name without suffix for each figure, as `script_name` makes it;
    a name two figures share gets a number, so that no file overwrites
    another."""
    stems: list[str] = []
    for figure in figures:
        stem = base = script_name(figure).removesuffix(".py")
        n = 2
        while stem in stems:
            stem, n = f"{base}-{n}", n + 1
        stems.append(stem)
    return stems


def generate(
    project: Project,
    figure: Figure | None = None,
    *,
    base_dir: str | Path,
    script_dir: str | Path | None = None,
    output: str | None = None,
    data: DataProvider | None = None,
) -> str:
    """The Python script that draws `figure` (the project's first by default).

    `base_dir` is where the project's relative data paths start, `script_dir`
    where the script will be saved (default: the same); data paths in the
    script are relative to it. `output` is the file the script saves, next to
    it. With `data`, the script leaves out what the data does not need, such
    as filtering out non-finite values before a fit.
    """
    figure = figure or project.figures[0]
    figure = showable(figure, time_columns_of(project))
    target = Path(script_dir) if script_dir is not None else Path(base_dir)
    saved = output or f"{_slug(figure.name) or 'figure'}.pdf"

    def written(data: DataProvider | None) -> str:
        return _Writer(project, figure, Path(base_dir), data).write(target, saved)

    if data is None and _breaks_set(figure):
        # Where a broken axis puts its ticks is only known by drawing. The
        # files are read on first use, so any step of the writing can find
        # one that is missing or has changed.
        try:
            return written(load_data(project, Path(base_dir)))
        except (DataError, OSError):
            pass  # the script then draws the axes whole, and says so
    return written(data)


class _Writer:
    def __init__(
        self,
        project: Project,
        figure: Figure,
        base_dir: Path,
        data: DataProvider | None,
    ):
        self.project = project
        self.figure = figure
        self.base_dir = base_dir
        self.data = data
        self.lines: list[str] = []
        self._paths: dict[str, tuple[Path, str]] = {}
        """{path variable: (file, hash) it holds and has checked}."""
        self._mappables = 0
        self.is_time = time_columns_of(project)
        self.dated = {
            (i, field)
            for i, axes in enumerate(figure.axes)
            for field in ("x", "y", "y_right")
            if getattr(axes, field) is not None
            and date_axis(figure, i, field, self.is_time)
        }
        """(panel index, field) of the date axes."""
        self.skipped = {
            a.id: why
            for i, axes in enumerate(figure.axes)
            for a in axes.artists
            if (why := not_on_dates(figure, i, a, self.is_time))
        }
        if data is not None:
            self.skipped |= not_computable(figure, data)
        """{plot id: why dates, or values that cannot be computed, keep it from
        being drawn}."""
        self.artists = {
            a.id: a
            for axes in figure.axes
            for a in axes.artists
            if a.id not in self.skipped
        }
        self.sources = {s.id: s for s in project.sources}
        self.reserved = RESERVED | {
            f"{_stem(s.path)}_path" for s in project.sources if hasattr(s, "path")
        }
        self.reserved |= {
            f"{_stem(s.path)}_bytes"
            for s in project.sources
            if isinstance(s, Hdf5Source)
        }
        """Names the script uses itself, which no variable of its data takes."""
        if any(isinstance(s, SheetSource) for s in project.sources):
            self.reserved |= SHEET_NAMES
        if any(isinstance(s, Hdf5Source) for s in project.sources):
            self.reserved |= HDF5_NAMES
        if any(getattr(s, "time_columns", None) for s in project.sources):
            self.reserved |= TIME_NAMES
        if any(getattr(a, "smoothing", None) for a in self.artists.values()):
            self.reserved |= PROCESS_NAMES
        if any(getattr(a, "peaks", None) for a in self.artists.values()):
            self.reserved |= PEAK_NAMES
        self.columns = self._name_columns()
        self.arrays = self._name_arrays()
        self.unit_lines: list[tuple[str, str, str]] = []
        """(variable, expression, comment) of each converted column, in order."""
        self.units = self._name_converted()
        """{(plot id, field): variable of the column as the plot shows it}."""
        self.used = self._name_used()
        """{plot id: name of the mask of the rows within the plot's range}."""
        self._retired: set[str] = set()
        """Names a section such as "Fewer points" defines or uses up."""
        self.held: dict[str, str] = {}
        """{fit id: name of the model with its fixed parameters held}."""
        self.ranges: dict[str, str] = {}
        """{fit id: name of the mask of the points within its fit range}."""
        self._masks: set[str] = set()
        """Masks defined while drawing, so that each gets a name of its own."""
        self.kept = self._name_kept()
        """{plot id: name of the mask of its rows that are not left out}."""
        self.allan: dict[str, dict[str, str]] = {}  # named below, once data is known
        self.processed = self._name_processed()
        """{plot id: {name: variable}} of the columns a smoothed plot reads (x,
        y_in) and defines (y)."""
        self.reduced_from: dict[str, dict[str, str]] = {}
        """{plot id: {field: variable}} of the columns a reduction reads."""
        self.reduced = self._name_reduced()
        """{plot id: {field: variable}} of the reduced points of each plot with
        a reduction: x, y, and the errors it has."""
        self.allan = self._name_allan()
        """{Allan deviation plot id: names of its τ0, phase, m and σ, and, for one
        that is fitted, of its τ and its errors}."""
        self.fits = self._name_fits()
        self.axes_names = self._name_axes()
        self.broken, self.break_ticks = self._broken_axes()
        """{(Axes.id, "x" or "y"): (breaks, gap width)} and its ticks."""
        self.places = {
            a.id: (x_span(figure, i, a, data), sets_limits(figure, i, a))
            for i, axes in enumerate(figure.axes)
            for a in axes.artists
            if isinstance(a, FunctionPlot) and a.id not in self.skipped
        }
        """{function id: (its x range or None, which limits it sets)}."""
        self.functions = self._name_functions()
        """{function id: name of the def} of the functions that are drawn."""
        self.axis_specs = self._ticks_that_fit()
        self._date_ticks: list[tuple] = []
        self._shared_ticks: list[tuple] = []
        self._broken_later: list[tuple] = []
        self._cut: tuple[Breaks, Breaks] = ([], [])
        """The breaks of the panel whose plots are being written, x and y."""

    # --- naming -----------------------------------------------------------------

    def _refs(self) -> list[ColumnRef]:
        """Every column the figure plots, in order of first use."""
        refs: list[ColumnRef] = []
        for axes in self.figure.axes:
            for artist in axes.artists:
                if artist.id in self.skipped:
                    continue
                for field in ("x", "y", "xerr", "yerr", "values", "time"):
                    ref = getattr(artist, field, None)
                    if isinstance(ref, ColumnRef) and ref not in refs:
                        refs.append(ref)
        return refs

    def _name_columns(self) -> dict[tuple[str, str | int], str]:
        names: dict[tuple[str, str | int], str] = {}
        taken = set(self.reserved)
        for ref in self._refs():
            source = self.sources.get(ref.source)
            if source is None:
                raise ValueError(f"no data source {ref.source!r} in the project")
            if isinstance(ref.column, str):
                plain = _identifier(ref.column)
            elif isinstance(source, NumpySource) and source.array:
                # Columns of an .npz array are named after it: x, x1, x2, ...
                plain = _identifier(source.array) + (
                    str(ref.column) if ref.column else ""
                )
            else:
                plain = f"col{ref.column}"
            name = plain
            if name in taken:
                name = f"{_stem(source.path)}_{plain}"
            while name in taken:
                name += "_"
            taken.add(name)
            names[(ref.source, ref.column)] = name
        return names

    def _name_arrays(self) -> dict[tuple[str, str | None], str]:
        """{(source id, key): variable} for every 2-D array the figure plots."""
        names: dict[tuple[str, str | None], str] = {}
        taken = set(self.reserved) | set(self.columns.values())
        for axes in self.figure.axes:
            for artist in axes.artists:
                if artist.id in self.skipped:
                    continue
                for field in ("data", "c"):
                    ref = getattr(artist, field, None)
                    if not isinstance(ref, ArrayRef):
                        continue
                    source = self.sources.get(ref.source)
                    if source is None:
                        raise ValueError(
                            f"no data source {ref.source!r} in the project"
                        )
                    key = (ref.source, ref.key)
                    if key in names:
                        continue
                    stem = _stem(source.path)
                    name = f"{stem}_{_slug(ref.key)}" if ref.key else stem
                    if isinstance(source, CsvSource | SheetSource):
                        name = f"{stem}_table"
                    elif isinstance(source, Hdf5Source):
                        if source.holds in ("group", "table"):
                            name = f"{stem}_table"
                        else:
                            leaf = source.dataset.rsplit("/", 1)[-1]
                            name = f"{stem}_{_slug(leaf)}"
                    if name[0].isdigit():
                        name = f"data_{name}"
                    while name in taken:
                        name += "_"
                    taken.add(name)
                    names[key] = name
        return names

    def _taken(self) -> set[str]:
        """Names given so far, which a new name must not repeat."""
        return {
            *self.reserved,
            *self.columns.values(),
            *getattr(self, "arrays", {}).values(),
            *getattr(self, "units", {}).values(),
            *getattr(self, "used", {}).values(),
            *getattr(self, "_retired", ()),
        }

    def _beside(self, name: str) -> str:
        """`name`, or with underscores after it where a column or a mask has it.
        The name is not used up, unlike with `_free`: each fit of a plot writes
        the same names again."""
        taken = {*self._taken(), *getattr(self, "_masks", ())}
        while name in taken:
            name += "_"
        return name

    def _name_converted(self) -> dict[tuple[str, str], str]:
        """One variable per column and conversion, named after both: t_h,
        U_mV, or t_scaled without a unit; numbered on a clash."""
        names: dict[tuple[str, str], str] = {}
        defined: dict[tuple, str] = {}
        taken = self._taken()
        for artist in self.artists.values():
            for field, conversion, error in _converted_fields(artist):
                ref = getattr(artist, field, None)
                if ref is None or conversion is None:
                    continue
                raw = self.column(ref)
                key = (
                    raw,
                    conversion.factor,
                    conversion.formula,
                    conversion.from_start,
                    error,
                )
                if key not in defined:
                    unit = re.sub(r"\W+", "_", conversion.unit or "").strip("_")
                    base = f"{raw}_{unit or 'scaled'}"
                    name, number = base, 2
                    while name in taken:
                        name, number = f"{base}{number}", number + 1
                    taken.add(name)
                    defined[key] = name
                    comment = _unit_comment(conversion, error)
                    if self.is_time(ref):
                        text = time_expression(raw, conversion)
                        comment = f"{conversion.unit or 'scaled'} since the start"
                    elif error:
                        text = scale_expression(raw, conversion)
                    else:
                        text = expression(raw, conversion)
                    self.unit_lines.append((name, text, comment))
                names[(artist.id, field)] = defined[key]
        return names

    def _name_used(self) -> dict[str, str]:
        plots = [
            a
            for a in self.artists.values()
            if isinstance(a, LinePlot | ScatterPlot | ErrorbarPlot) and a.x_range
        ]
        taken = self._taken()
        names = {}
        for n, plot in enumerate(plots, start=1):
            name = "used" if len(plots) == 1 else f"used_{n}"
            while name in taken:
                name += "_"
            taken.add(name)
            names[plot.id] = name
        return names

    def shown(self, plot, field: str) -> str:
        """The variable of the plot's column `field` as the plot shows it."""
        if plot.id in self.allan:  # an Allan deviation: its τ and σ
            return self.allan[plot.id]["tau" if field == "x" else "adev"]
        return self.units.get((plot.id, field)) or self.column(getattr(plot, field))

    def _name_processed(self) -> dict[str, dict[str, str]]:
        """The variables of processed values: U_corr, U_smooth, U_norm,
        dU_norm. Everything after reads them as the plot's columns, so they are
        entered as such."""

        def named(base: str) -> str:
            name, number = base, 2
            while name in self._taken():
                name, number = f"{base}{number}", number + 1
            self._retired.add(name)
            return name

        names: dict[str, dict[str, str]] = {}
        for plot in self.artists.values():
            corr = getattr(plot, "baseline", None) is not None
            smooth = getattr(plot, "smoothing", None) is not None
            norm = getattr(plot, "normalize", None) is not None
            if not corr and not smooth and not norm:
                continue
            entry = {"x": self.shown(plot, "x"), "y_in": self.shown(plot, "y")}
            if corr:
                entry["corr"] = entry["y"] = named(f"{entry['y_in']}_corr")
            if smooth:
                entry["smooth"] = entry["y"] = named(f"{entry['y_in']}_smooth")
            if norm:
                entry["y"] = named(f"{entry['y_in']}_norm")
                if getattr(plot, "yerr", None) is not None:
                    entry["yerr_in"] = self.shown(plot, "yerr")
                    entry["yerr"] = named(f"{entry['yerr_in']}_norm")
            names[plot.id] = entry
            for field in ("y", "yerr"):
                if field in entry:
                    self.units[(plot.id, field)] = entry[field]
        return names

    def _name_reduced(self) -> dict[str, dict[str, str]]:
        """The variables of the reduced points of each reduced plot: t_h_red,
        U_red, U_err. Plots, fits and residuals read these as the plot's
        columns, so they are entered as its columns as shown."""
        fitted = {a.target for a in self.artists.values() if isinstance(a, FitCurve)}
        names: dict[str, dict[str, str]] = {}
        for plot in self.artists.values():
            how = getattr(plot, "reduction", None)
            if how is None:
                continue
            columns = ("x", "y", "xerr", "yerr")
            before = {
                f: self.shown(plot, f)
                for f in columns
                if f in ("x", "y") or getattr(plot, f, None) is not None
            }
            drawn = isinstance(plot, ErrorbarPlot)
            fields = {"x": "_red", "y": "_red"}
            if how.method != "median":
                has = getattr(plot, "yerr", None) is not None
                if drawn or plot.id in fitted:
                    if has or how.method != "every":
                        fields["yerr"] = "_err"
                if drawn and getattr(plot, "xerr", None) is not None:
                    fields["xerr"] = "_err"
            named = {}
            for field, ending in fields.items():
                name = before["x" if field.startswith("x") else "y"] + ending
                while name in self._taken():
                    name += "_"
                self._retired.add(name)
                named[field] = name
            self.reduced_from[plot.id] = before
            names[plot.id] = named
            for field, name in named.items():
                self.units[(plot.id, field)] = name
        return names

    def _name_kept(self) -> dict[str, str]:
        plots = [
            a
            for a in self.artists.values()
            if isinstance(a, LinePlot | ScatterPlot | ErrorbarPlot) and a.left_out
        ]
        taken = self._taken()
        names = {}
        for n, plot in enumerate(plots, start=1):
            name = "kept" if len(plots) == 1 else f"kept_{n}"
            while name in taken:
                name += "_"
            taken.add(name)
            names[plot.id] = name
        return names

    def _name_fits(self) -> dict[str, tuple[str, str]]:
        """{fit id: (model function name, parameter variable)} for drawn fits."""
        fits = [
            a
            for a in self.artists.values()
            if isinstance(a, FitCurve)
            and a.drawn_result()
            and self._points_to_fit(a) != 0
        ]
        taken = self._taken()
        found = {}
        for fit in fits:
            base = (
                "model"
                if isinstance(fit.model, ExpressionFit)
                else fit.model.name
                if fit.model.degree is None
                else f"poly{fit.model.degree}"
            )
            function = base
            n = 2
            while function in taken:
                function, n = f"{base}{n}", n + 1
            taken.add(function)
            popt = "popt" if len(fits) == 1 else f"{function}_popt"
            found[fit.id] = (function, popt)
            if fit.fit_range is not None:
                mask = "in_range" if len(fits) == 1 else f"{function}_in_range"
                while mask in taken:
                    mask += "_"
                taken.add(mask)
                self.ranges[fit.id] = mask
            if fit.fixed:
                held = f"{function}_held"
                while held in taken:
                    held += "_"
                taken.add(held)
                self.held[fit.id] = held
        return found

    def _name_allan(self) -> dict[str, dict[str, str]]:
        """Names for each Allan deviation that is drawn: one with gaps is
        not (as the renderer does not), when the data is known."""
        taken = self._taken() | {"overlapping_adev"}
        found: dict[str, dict[str, str]] = {}
        plots = [a for a in self.artists.values() if isinstance(a, AllanDeviationPlot)]
        fitted = {a.target for a in self.artists.values() if isinstance(a, FitCurve)}
        for number, plot in enumerate(plots, start=1):
            if self.data is not None:
                try:
                    values, _ = samples(plot, self.data)
                except DataError:
                    values = np.zeros(1)  # the preview says why; written anyway
                if not np.all(np.isfinite(values)):
                    continue
            names = {}
            bases = ("tau0", "phase", "m", "adev")
            if plot.x_range is not None:
                bases += ("since", "samples")
            if plot.id in fitted:  # a fit reads the points as variables
                bases += ("tau",) + (("adev_err",) if plot.error_bars else ())
            for base in bases:
                name = base if number == 1 else f"{base}_{number}"
                while name in taken:
                    name += "_"
                taken.add(name)
                names[base] = name
            found[plot.id] = names
        return found

    def _name_axes(self) -> list[str]:
        if len(self.figure.axes) == 1:
            return ["ax"]
        return [f"ax_{_letter(i)}" for i in range(len(self.figure.axes))]

    def column(self, ref: ColumnRef) -> str:
        return self.columns[(ref.source, ref.column)]

    # --- output -----------------------------------------------------------------

    def emit(self, *lines: str) -> None:
        self.lines.extend(lines)

    def call(self, function: str, *args: str, indent: str = "", **kwargs: str) -> None:
        """A call, on one line if it fits, else one argument per line."""
        parts = [*args, *(f"{k}={v}" for k, v in kwargs.items())]
        one = f"{indent}{function}({', '.join(parts)})"
        if len(one) <= WIDTH:
            self.emit(one)
            return
        self.emit(f"{indent}{function}(")
        self.emit(*(f"{indent}    {p}," for p in parts))
        self.emit(f"{indent})")

    def section(self, title: str) -> None:
        head = f"# --- {title} "
        self.emit("", "", head + "-" * max(3, WIDTH - 1 - len(head)), "")

    def write(self, script_dir: Path, output: str) -> str:
        self._header()
        self._imports()
        self._sheet_helpers()
        self._time_helpers()
        self._data(script_dir)
        self._units()
        self._left_out()
        self._process()
        self._reduce()
        self._allan_deviations()
        self._fit_models()
        self._function_defs()
        self._fits()
        self._tick_helpers()
        self._date_helpers()
        self._figure()
        self.section("Save")
        self._save(output)
        return "\n".join(self.lines) + "\n"

    def _save(self, output: str) -> None:
        saved = f"HERE / {_str(output)}"
        sheet = self.figure.stylesheet
        if sheet is not None and sheet.lower().endswith(".mplstyle"):
            note = "whatever the style file says"  # which may change later
        else:
            style = matplotlib.style.library.get(sheet, {})
            if style.get("savefig.dpi", "figure") == "figure":
                self.emit(f"fig.savefig({saved})")
                return
            note = "not the style's dpi"  # such as "classic", which has one
        self.emit(f"fig.savefig({saved}, dpi={_num(self.figure.dpi)})  # {note}")

    # --- parts ------------------------------------------------------------------

    def _header(self) -> None:
        figure = self.figure
        packages = ["NumPy", "Matplotlib"]
        if self.fits or self._grouped() or self._smooths() or self._any_peaks():
            packages.append("SciPy")
        if self._sheets():
            packages.append("python-calamine")
        if self._hdf5_used():
            packages.append("h5py")
        needs = f"{', '.join(packages[:-1])} and {packages[-1]}"
        self.emit(
            f'"""{figure.name}: {_num(figure.width_mm)} × {_num(figure.height_mm)} mm '
            f"at {_num(figure.dpi)} dpi.",
            "",
            f"Generated by figscribe {__version__} on {date.today().isoformat()}.",
            f"It runs without figscribe and needs {needs}.",
        )
        used = [s for s in self.project.sources if self._used(s.id)]
        if used:
            self.emit("", "Data:")
            for path, sha256 in dict.fromkeys((s.path, s.sha256) for s in used):
                self.emit(f"    {path}", f"        sha256 {sha256}")
        self.emit('"""')

    def _sheets(self) -> list[SheetSource]:
        """The spreadsheet sources the figure plots."""
        return [
            s
            for s in self.project.sources
            if isinstance(s, SheetSource) and self._used(s.id)
        ]

    def _hdf5_used(self) -> bool:
        return any(
            isinstance(s, Hdf5Source) and self._used(s.id) for s in self.project.sources
        )

    def _used(self, source_id: str) -> bool:
        return any(key[0] == source_id for key in [*self.columns, *self.arrays])

    def _imports(self) -> None:
        self.emit("")
        if self.columns or self.arrays:
            self.emit("import hashlib")
        if self._sheets() or self._hdf5_used():
            self.emit("import io")
        if self._zones():
            self.emit("import re")
        if self._sheet_times():
            self.emit("from datetime import date")
        self.emit("from pathlib import Path", "")
        if self._hdf5_used():
            self.emit("import h5py")
        if self._date_formats() or self._gaps_in_dates():
            self.emit("import matplotlib.dates as mdates")
        self.emit("import matplotlib.pyplot as plt", "import numpy as np")
        locators = self._locators()
        if locators:
            line = f"from matplotlib.ticker import {', '.join(locators)}"
            if len(line) <= WIDTH:
                self.emit(line)
            else:
                self.emit("from matplotlib.ticker import (")
                self.emit(*(f"    {name}," for name in locators), ")")
        if any(getattr(a, "norm", None) == "log" for a in self.artists.values()):
            self.emit("from matplotlib.colors import LogNorm")
        if self.broken:
            self.emit(
                "from matplotlib.collections import PathCollection",
                "from matplotlib.path import Path as Shape",
            )
        if any(self.places[oid][1] != "both" for oid in self.functions):
            self.emit("from matplotlib.lines import Line2D")
        if self._any_peaks(labels=False):
            self.emit("from matplotlib.transforms import offset_copy")
        if self._sheets():
            self.emit("from python_calamine import CalamineWorkbook")
        methods = {
            how.method
            for i in self.processed
            if (how := self.artists[i].smoothing) is not None
        }
        if "moving" in methods:
            self.emit("from scipy.ndimage import uniform_filter1d")
        if self.fits:
            self.emit("from scipy.optimize import curve_fit")
        signals = [
            name
            for name, wanted in (
                ("find_peaks", self._any_peaks()),
                ("savgol_filter", "savgol" in methods),
            )
            if wanted
        ]
        if signals:
            self.emit(f"from scipy.signal import {', '.join(signals)}")
        if self._grouped():
            self.emit("from scipy.stats import binned_statistic")
        self.emit("", "HERE = Path(__file__).resolve().parent")
        if self.figure.stylesheet is not None:
            self.emit(f"plt.style.use({_str(self.figure.stylesheet)})")
        if self.figure.font_size is not None:
            self.emit(f'plt.rcParams["font.size"] = {_num(self.figure.font_size)}')
        style = tick_style(self.figure)
        if style:
            entries = [f"{_str(k)}: {_value(v)}" for k, v in style.items()]
            line = f"plt.rcParams.update({{{', '.join(entries)}}})"
            if len(line) <= WIDTH:
                self.emit(line)
            else:
                self.emit("plt.rcParams.update(", "    {")
                self.emit(*(f"        {entry}," for entry in entries))
                self.emit("    }", ")")

    def _ticks_that_fit(self) -> dict[tuple[str, str], AxisSpec]:
        """Every axis by (Axes.id, field), without a tick step or divisions the
        renderer leaves out because they would give too many ticks."""
        ranges = tick_ranges(self.figure, self.data)

        typed = {
            (axes.id, field): typed_ticks(self.figure, index, field)
            for index, axes in enumerate(self.figure.axes)
            for field in ("x", "y", "y_right")
            if getattr(axes, field) is not None
        }

        def counted(key: tuple[str, str], spec: AxisSpec):
            breaks = self.broken.get(key, ([],))[0]  # as the renderer drew them
            drawn = spec.model_copy(update={"breaks": breaks})
            return counted_interval(drawn, ranges[key])

        return {
            (axes.id, field): (
                ticks_that_fit(
                    spec, counted((axes.id, field), spec), typed[axes.id, field]
                )
                if (axes.id, field) in ranges
                else spec
            )
            for axes in self.figure.axes
            for field in ("x", "y", "y_right")
            if (spec := getattr(axes, field)) is not None
        }

    def _broken_axes(self) -> tuple[dict, dict]:
        """The broken axes and their ticks, as the renderer draws them."""
        if self.data is None or not _breaks_set(self.figure):
            return {}, {}
        drawn = render(self.figure, self.data)
        return drawn.figscribe_breaks, drawn.figscribe_break_ticks

    def _date_keys(self) -> set[tuple[str, str]]:
        """(Axes.id, field) of the date axes, which have no number formats."""
        return {(self.figure.axes[i].id, field) for i, field in self.dated}

    def _number_specs(self) -> dict[tuple[str, str], AxisSpec]:
        dates = self._date_keys()
        return {k: s for k, s in self.axis_specs.items() if k not in dates}

    def _locators(self) -> list[str]:
        """The tick locators and formatters the script needs to import."""
        numbers = self._number_specs()
        specs = list(numbers.values())
        # A broken axis places each of its ticks itself.
        placed = [s for key, s in numbers.items() if key not in self.break_ticks]
        needed = []
        dated = [self.axis_specs[key] for key in self._date_keys()]
        if any(minor_ticks(s)[0] == "parts" for s in [*placed, *dated]):
            needed.append("AutoMinorLocator")
        if any(scaling(s) is not None for s in specs):
            needed.append("FuncFormatter")
        if any(
            (s.ticks is None and s.major_step) or minor_ticks(s)[0] == "step"
            for s in placed
        ):
            needed.append("MultipleLocator")
        if any(minor_numbers(s) == "silent" for s in specs):
            needed.append("NullFormatter")
        kinds = self._comma_kinds()
        if "linear" in kinds:
            needed.append("ScalarFormatter")
        if "log" in kinds or any(minor_numbers(s) == "ours" for s in specs):
            needed.append("LogFormatterSciNotation")
        return sorted(needed)

    def _comma_kinds(self) -> set[str]:
        """Which of Matplotlib's formatters need a subclass with a decimal
        comma, "linear" or "log": for axes and for color bars."""
        comma = self.figure.decimal_comma
        kinds = {
            comma_formatter(
                self.axis_specs[(axes.id, field)],
                comma,
                sharing_specs(self.figure, i, field),
            )
            for i, axes in enumerate(self.figure.axes)
            for field in ("x", "y", "y_right")
            if (axes.id, field) in self._number_specs()
        }
        if comma:
            kinds |= {
                "log" if artist.norm == "log" else "linear"
                for artist in self.artists.values()
                if getattr(artist, "colorbar", None) is not None
                and artist.colorbar.visible
            }
        return kinds - {None}

    def _tick_helpers(self) -> None:
        """The functions and formatters the tick numbers are written with."""
        own = [s for s in self._number_specs().values() if scaling(s) is not None]
        kinds = self._comma_kinds()
        helpers = []
        if kinds or (own and self.figure.decimal_comma):
            helpers.append(DECIMAL_COMMA)
        if any(s.number_format == "scientific" for s in own):
            helpers.append(POWER_OF_TEN)
        if "linear" in kinds:
            helpers.append(COMMA_FORMATTER)
        if "log" in kinds:
            helpers.append(COMMA_LOG_FORMATTER)
        if any(minor_numbers(s) == "ours" for s in own):
            helpers.append(MINOR_LOG_NUMBERS)
        if self.broken:
            self.section("Broken axes")
            self.emit(*BROKEN_AXES.splitlines())
        if not helpers:
            return
        self.section("Tick numbers")
        self.emit(*"\n\n\n".join(helpers).splitlines())

    def _sheet_helpers(self) -> None:
        sheets = self._sheets()
        if not sheets:
            return
        self.section("Reading spreadsheets")
        column = SHEET_COLUMN
        if any(source.decimal != "." for source in sheets):
            column = SHEET_COLUMN_WITH_MARK
        self.emit(*f"{ROWS_OF_SHEET}\n\n\n{column}".splitlines())

    # --- dates and times (decision 0082) ----------------------------------------

    def _time_refs(self) -> list[ColumnRef]:
        """The columns of times the script reads."""
        return [ref for ref in self._refs() if self.is_time(ref)]

    def _sheet_times(self) -> bool:
        return any(
            isinstance(self.sources[r.source], SheetSource) for r in self._time_refs()
        )

    def _zones(self) -> bool:
        """Whether the script takes time zones off, with a regular expression."""
        return any(
            isinstance(source, SheetSource | Hdf5Source)
            or getattr(source, "trim_times", False)
            for source in (self.sources[r.source] for r in self._time_refs())
        )

    def _date_formats(self) -> bool:
        """Whether a date axis labels its ticks in the script."""
        specs = self.axis_specs
        return any(
            specs[self.figure.axes[i].id, field].tick_labels is None
            for i, field in self.dated
        )

    def _gaps_in_dates(self) -> bool:
        """Whether a plot of dates may need them as day numbers (`_blank`)."""
        for axes in self.figure.axes:
            for plot in axes.artists:
                if not isinstance(plot, LinePlot | ScatterPlot | ErrorbarPlot):
                    continue
                if plot.id in self.skipped or plot.id in self.reduced:
                    continue
                if not any(as_dates(plot, n, self.is_time) for n in ("x", "y")):
                    continue
                broken = any((axes.id, n) in self.broken for n in ("x", "y"))
                if broken or plot.id in self.kept or plot.id in self.used:
                    return True
        return False

    def _time_helpers(self) -> None:
        helpers = []
        if self._zones():
            helpers.append(ZONE_CONSTANT)
        if self._sheet_times():
            helpers.append(SHEET_TIMES)
        if any(
            isinstance(self.sources[r.source], Hdf5Source) for r in self._time_refs()
        ):
            helpers.append(ISO_TIMES)
        if helpers:
            self.section("Reading dates")
            self.emit(*"\n\n\n".join(helpers).splitlines())

    def _date_helpers(self) -> None:
        if not self._date_formats():
            return
        self.section("Date axes")
        self.emit(*_date_ticks_helper().splitlines())

    def _date_axis_of(self, artist, name: str) -> bool:
        """Whether the artist's x or y (`name`) is on a date axis."""
        right = artist.axis == "right" and self._panel_axes.y_right is not None
        field = "y_right" if name == "y" and right else name
        return (self._panel_index, field) in self.dated

    def _position(self, artist, name: str, value: float) -> str:
        """A place along the artist's x or y axis: a date on a date axis."""
        if self._date_axis_of(artist, name):
            return _date(value)
        return _num(value)

    def _blank(self, artist, name: str, variable: str) -> str:
        """The variable of a column of dates as day numbers, so that gaps (NaN)
        can be put into it."""
        if not as_dates(artist, name, self.is_time):
            return variable
        days = self._beside(f"{variable}_days")
        self.emit(
            "# As days since 1970, so that gaps (NaN) can be put into them.",
            f"{days} = mdates.date2num({variable})",
        )
        return days

    def _data(self, script_dir: Path) -> None:
        used = [s for s in self.project.sources if self._used(s.id)]
        if not used:
            return
        self.section("Data")
        for i, source in enumerate(used):
            if i:
                self.emit("")
            self._source(source, script_dir)

    def _source(self, source, script_dir: Path) -> None:
        if not isinstance(source, FILE_SOURCES):
            raise NotImplementedError(
                f"generating code for {source.format!r} sources is not implemented"
            )
        stem = _stem(source.path)
        path = f"{stem}_path"
        location = resolve_path(source.path, self.base_dir)
        # A file read twice, such as two sheets of one, is checked once.
        if self._paths.get(path) != (location, source.sha256):
            self._paths[path] = (location, source.sha256)
            self.emit(f"{path} = HERE / {_str(_relative(location, script_dir))}")
            contents = f"{path}.read_bytes()"
            if isinstance(source, Hdf5Source):
                contents = f"{stem}_bytes"
                self.emit(
                    "# Read once and from memory, as figscribe does: also while a "
                    "program",
                    "# that writes the file holds it open.",
                    f"{contents} = {path}.read_bytes()",
                )
            self.emit(
                "# The figure was made from exactly this file; delete the check to "
                "plot a newer one.",
                f"if hashlib.sha256({contents}).hexdigest() != (",
                f'    "{source.sha256}"',
                "):",
                f'    raise SystemExit(f"{{{path}}} changed since the figure was '
                'made")',
            )
        refs = [(c, n) for (sid, c), n in self.columns.items() if sid == source.id]
        indices = [_index(source, column) for column, _ in refs]
        if isinstance(source, NumpySource):
            self._numpy(source, path, refs, indices)
            return
        if isinstance(source, SheetSource):
            self._sheet(source, path, stem, refs, indices)
            return
        if isinstance(source, Hdf5Source):
            self._hdf5(source, stem, refs, indices)
            return
        self._csv(source, path, location, refs, indices)

    def _csv(self, source, path: str, location: Path, refs, indices) -> None:
        kwargs: dict[str, str] = {}
        if source.delimiter is not None:
            kwargs["delimiter"] = _str(source.delimiter)
        skip = (0 if source.header_row is None else source.header_row + 1) + (
            source.skip_rows
        )
        if skip:
            kwargs["skiprows"] = str(skip)
        if source.comment != "#":
            kwargs["comments"] = _str(source.comment) if source.comment else "None"
        if source.decimal != ".":
            kwargs["converters"] = (
                f"lambda field: float(field.replace({_str(source.decimal)}, '.'))"
            )
        if source.encoding != "utf-8-sig":
            kwargs["encoding"] = _str(source.encoding)
        elif (encoding := _utf8_flavour(location)) is not None:
            kwargs["encoding"] = _str(encoding)
        numbers = []
        for ref, index in zip(refs, indices, strict=True):
            if index in source.time_columns:
                self._csv_times(source, path, ref, index, dict(kwargs))
            else:
                numbers.append((ref, index))
        if source.time_columns and refs and not numbers:
            return
        refs = [ref for ref, _ in numbers]
        indices = [index for _, index in numbers]
        table = self.arrays.get((source.id, None))
        if table is not None:
            # The whole table is plotted as an image; columns are slices of it.
            self.call(f"{table} = np.loadtxt", path, **kwargs)
            for (_, name), index in zip(refs, indices, strict=True):
                self.emit(f"{name} = {table}[:, {index}]")
            return
        if len(refs) == 1:
            kwargs["usecols"] = str(indices[0])
            if self._single_row(refs, source):
                kwargs["ndmin"] = "1"  # one value is still an array
            self.call(f"{refs[0][1]} = np.loadtxt", path, **kwargs)
            return
        if indices != list(range(len(source.columns))) or not source.columns:
            kwargs["usecols"] = "(" + ", ".join(str(i) for i in indices) + ")"
        if self._single_row(refs, source):
            kwargs["ndmin"] = "2"
        kwargs["unpack"] = "True"
        targets = ", ".join(name for _, name in refs)
        self.call(f"{targets} = np.loadtxt", path, **kwargs)

    def _csv_times(self, source, path: str, ref, index: int, kwargs: dict) -> None:
        """One column of dates, read by itself."""
        kwargs.pop("converters", None)  # a decimal mark is for numbers
        column, name = ref
        kwargs["usecols"] = str(index)
        if self._single_row([ref], source):
            kwargs["ndmin"] = "1"
        if not source.trim_times:
            self.call(f"{name} = np.loadtxt", path, **kwargs, dtype=_TIME_TYPE)
            return
        text = self._free(f"{name}_text")
        self.call(f"{text} = np.loadtxt", path, **kwargs, dtype="str")
        self.emit("# The times as written: a time zone is not converted.")
        self.call(
            f"{name} = np.array",
            f'[re.sub(ZONE, "", s.strip()) for s in {text}]',
            dtype=_TIME_TYPE,
        )

    def _sheet(self, source: SheetSource, path: str, stem: str, refs, indices) -> None:
        """The sheet's rows of data, and the columns of them that are used."""
        rows = self._free(f"{stem}_rows")
        first = (0 if source.header_row is None else source.header_row + 1) + (
            source.skip_rows
        )
        self.call(f"{rows} = rows_of_sheet", path, _str(source.sheet), first=str(first))
        decimal = ""
        if source.decimal != ".":
            decimal = f", decimal={_str(source.decimal)}"
        table = self.arrays.get((source.id, None))
        if table is not None:
            # The whole table is plotted as an image; columns are slices of it.
            width = len(source.columns)
            if self.data is not None:
                width = self.data(ArrayRef(source=source.id)).shape[1]
            start = source.first_column
            self.emit(
                f"{table} = np.column_stack(",
                f"    [sheet_column({rows}, i{decimal}) "
                f"for i in range({start}, {start + width})]",
                ")",
            )
            for (_, name), index in zip(refs, indices, strict=True):
                self.emit(f"{name} = {table}[:, {index}]")
            return
        for (_, name), index in zip(refs, indices, strict=True):
            at = source.first_column + index
            read = f"sheet_column({rows}, {at}{decimal})"
            if index in source.time_columns:
                read = f"sheet_times({rows}, {at})"
            self.emit(f"{name} = {read}  # column {column_letters(at)}")

    def _hdf5(self, source: Hdf5Source, stem: str, refs, indices) -> None:
        """The datasets used, as floats like figscribe reads them."""
        inside = source.dataset.strip("/")

        def item(*names: str) -> str:
            return _str("/".join(part for part in (inside, *names) if part))

        table = self.arrays.get((source.id, None))
        opened = f"with h5py.File(io.BytesIO({stem}_bytes)) as h5:"
        if source.holds == "table":
            records = self._free(f"{stem}_records")
            self.emit(opened, f"    {records} = h5[{item()}][()]")
            if table is None:
                for (_, name), index in zip(refs, indices, strict=True):
                    read = f"{records}[{_str(source.columns[index])}]"
                    self.emit(f"{name} = {_hdf5_values(source, index, read)}")
                return
            fields = ", ".join(_str(field) for field in source.columns)
            self.emit(
                f"{table} = np.column_stack(",
                f"    [{records}[name] for name in ({fields},)]",
                ").astype(float)",
            )
        else:
            self.emit(opened)
            if table is not None and source.holds == "group":
                names = ", ".join(item(column) for column in source.columns)
                self.emit(
                    f"    {table} = np.column_stack(",
                    f"        [h5[name][()] for name in ({names},)]",
                    "    ).astype(float)",
                )
            elif table is not None:
                self.emit(f"    {table} = h5[{item()}][()].astype(float)")
            else:
                for (_, name), index in zip(refs, indices, strict=True):
                    if source.holds == "group":
                        read = f"h5[{item(source.columns[index])}][()]"
                    elif source.holds == "column":
                        read = f"h5[{item()}][()]"
                    else:
                        read = f"h5[{item()}][:, {index}]"
                    self.emit(f"    {name} = {_hdf5_values(source, index, read)}")
                return
        # The whole table is plotted as an image; columns are slices of it.
        for (_, name), index in zip(refs, indices, strict=True):
            one = source.holds == "column"
            self.emit(f"{name} = {table}" if one else f"{name} = {table}[:, {index}]")

    def _numpy(self, source: NumpySource, path: str, refs, indices) -> None:
        """np.load the arrays used, as floats like figscribe reads them."""
        keys = {key for sid, key in self.arrays if sid == source.id}
        flat = self.data is not None and (
            self.data(ArrayRef(source=source.id)).ndim == 1
        )
        if flat and len(refs) == 1 and (source.id, None) not in self.arrays:
            # A 1-D array used as one column: load it under the column's name.
            self.arrays[(source.id, None)] = refs[0][1]
            refs, indices = [], []
            keys.add(None)
        elif refs:
            keys.add(None)  # columns come out of the source's own array
        for key in sorted(keys, key=lambda k: (k is not None, k or "")):
            name = self.arrays.get((source.id, key))
            if name is None:
                stem = _stem(source.path)
                name = f"{stem}_{_slug(source.array)}" if source.array else stem
                taken = {*self.arrays.values(), *self.columns.values(), *self.reserved}
                while name in taken:
                    name += "_"
                self.arrays[(source.id, key)] = name
            wanted = key or source.array
            item = f"[{_str(wanted)}]" if source.format == "npz" else ""
            own = key is None or key == source.array
            kind = _TIME_TYPE if source.time_columns and own else "float"
            self.emit(f"{name} = np.load({path}){item}.astype({kind})")
        base = self.arrays.get((source.id, None))
        for (_, name), index in zip(refs, indices, strict=True):
            self.emit(f"{name} = {base}" if flat else f"{name} = {base}[:, {index}]")

    def _single_row(self, refs, source) -> bool:
        if self.data is None:
            return False
        values = self.data(ColumnRef(source=source.id, column=refs[0][0]))
        return len(values) == 1

    def _units(self) -> None:
        if not self.unit_lines and not self.used:
            return
        self.section("Units and ranges" if self.used else "Units")
        for name, text, comment in self.unit_lines:
            self.emit(f"{name} = {text}  # {comment}")
        for plot_id, mask in self.used.items():
            plot = self.artists[plot_id]
            x = self.reduced_from.get(plot_id, {}).get("x") or self.shown(plot, "x")
            low, high = plot.x_range
            if as_dates(plot, "x", self.is_time):
                ends = [_date(end) for end in plot.x_range]
                told = f"{date_text(low)} to {date_text(high)}"
            else:
                ends = [_num(end) for end in plot.x_range]
                told = f"{low:g} to {high:g}"
            self.emit(
                f"# {_describe(plot).capitalize()}: only the rows with {x} from "
                f"{told} are drawn and fitted.",
                f"{mask} = ({x} >= {ends[0]}) & ({x} <= {ends[1]})",
            )

    def _left_out(self) -> None:
        if not self.kept:
            return
        self.section("Points left out")
        for plot_id, name in self.kept.items():
            plot = self.artists[plot_id]
            x = self.column(plot.x)
            rows = [row + 1 for row in plot.left_out]
            listed = (
                f"row {rows[0]}"
                if len(rows) == 1
                else f"rows {', '.join(map(str, rows[:-1]))} and {rows[-1]}"
            )
            source = self.sources[plot.x.source]
            if plot.left_out_note:
                self.emit(f"# {_describe(plot).capitalize()}: {plot.left_out_note}")
            self.emit(
                f"# {_describe(plot).capitalize()}: {listed} of "
                f"{Path(source.path).name} left out; the file is unchanged.",
                f"{name} = np.ones({x}.size, dtype=bool)",
                f"{name}[{plot.left_out}] = False",
            )

    def _process(self) -> None:
        """Baselines, smoothing and normalising (decision 0083): the same calls
        as `figscribe.process`."""
        if not self.processed:
            return
        plots = [self.artists[i] for i in self.processed]
        done = [
            word
            for word, name in (
                ("baseline", "baseline"),
                ("smoothing", "smoothing"),
                ("normalising", "normalize"),
            )
            if any(getattr(p, name) is not None for p in plots)
        ]
        self.section(_and(done).capitalize())
        several = len(self.processed) > 1
        for number, (plot_id, names) in enumerate(self.processed.items(), start=1):
            if number > 1:
                self.emit("")
            self._process_plot(
                self.artists[plot_id], names, f"_{number}" if several else ""
            )

    def _process_plot(self, plot, names: dict[str, str], suffix: str) -> None:
        x, before = names["x"], names["y_in"]
        parts = [m for m in (self.kept.get(plot.id), self.used.get(plot.id)) if m]
        finite = self._all_finite([plot.x, plot.y])
        if not finite:
            parts += [f"np.isfinite({x})", f"np.isfinite({before})"]
        mask = None
        if parts:
            mask = parts[0]
            if len(parts) > 1 or not finite:
                mask = self._scratch("measured", suffix)

        def rows(variable: str) -> str:
            return variable if mask is None else f"{variable}[{mask}]"

        def told(text: str) -> None:
            self.emit(
                *textwrap.wrap(
                    f"{_describe(plot).capitalize()}: {text}.",
                    WIDTH,
                    initial_indent="# ",
                    subsequent_indent="# ",
                )
            )

        if mask is not None and mask not in parts:
            self.emit(f"{mask} = " + " & ".join(parts))
        if plot.baseline is not None:
            before = self._baseline(plot, names, mask, suffix, told)
        how = plot.smoothing
        if how is not None:
            if how.method == "savgol":
                text = (
                    f"{before} smoothed, Savitzky–Golay over {how.window} points "
                    f"with a polynomial of order {how.order}"
                )
                function, rest = "savgol_filter", f"{how.window}, {how.order}"
            else:
                text = f"{before} smoothed, the average of {how.window} points"
                function, rest = "uniform_filter1d", f'{how.window}, mode="nearest"'
            told(text)
            smooth = names["smooth"]
            if mask is None:
                self.emit(f"{smooth} = {function}({before}, {rest})")
            else:
                self.emit(
                    f"{smooth} = {before}.copy()",
                    f"{smooth}[{mask}] = {function}({rows(before)}, {rest})",
                )
            before = smooth
        if plot.normalize is None:
            return
        if plot.normalize == "max":
            by = self._scratch("top", suffix)
            told(f"{before} normalised to a maximum of 1")
            self.emit(f"{by} = np.max({rows(before)})")
        else:
            by, order = self._scratch("area", suffix), self._scratch("order", suffix)
            told(f"{before} normalised to an area of 1 under the points")
            self.emit(
                f'{order} = np.argsort({rows(x)}, kind="stable")',
                f"{by} = np.trapezoid({rows(before)}[{order}], {rows(x)}[{order}])",
            )
        self.emit(f"{names['y']} = {before} / {by}")
        if "yerr" in names:
            self.emit(f"{names['yerr']} = {names['yerr_in']} / {by}")

    def _baseline(self, plot, names, mask, suffix: str, told) -> str:
        """The baseline subtracted, as `process.baseline_curve`; the variable
        of what is left."""
        x, y, after = names["x"], names["y_in"], names["corr"]
        how = plot.baseline
        degree = degree_of(how)
        shape = {0: "a constant", 1: "a straight line"}.get(
            degree, f"a polynomial of degree {degree}"
        )
        where = "every point"
        if how.ranges:
            where = _and([f"{x} from {a:g} to {b:g}" for a, b in how.ranges])
        told(f"{shape} fitted to {where} and subtracted from {y}")
        parts = [mask] if mask else []
        if how.ranges:
            inside = " | ".join(
                f"(({x} >= {_num(a)}) & ({x} <= {_num(b)}))" for a, b in how.ranges
            )
            parts.append(f"({inside})" if mask and len(how.ranges) > 1 else inside)
        base = mask
        if how.ranges:
            base = self._scratch("base", suffix)
            self.emit(f"{base} = " + " & ".join(parts))
        fitted = f"{x}, {y}" if base is None else f"{x}[{base}], {y}[{base}]"
        self.emit(
            f"{after} = {y} - np.polynomial.Polynomial.fit({fitted}, {degree})({x})"
        )
        return after

    def _marks_peaks(self, index: int, artist) -> bool:
        return (
            getattr(artist, "peaks", None) is not None
            and artist.visible
            and artist.id not in self.skipped
            and not peaks_on_dates(self.figure, index, artist, self.is_time)
        )

    def _any_peaks(self, labels: bool | None = None) -> bool:
        """Whether a panel marks peaks; with `labels`, in that way."""
        return any(
            self._marks_peaks(i, a) and labels in (None, a.peaks.labels)
            for i, axes in enumerate(self.figure.axes)
            for a in axes.artists
        )

    def _peaks(self, ax: str, plot, cuts) -> bool:
        """The peaks of a plot, as `process.peaks_of` and the renderer; whether
        any is marked, as far as the data tells."""
        how = plot.peaks
        x, y = self.shown(plot, "x"), self.shown(plot, "y")
        shown = None if self.data is None else plot_data(plot, self.data)
        parts = []
        if plot.id not in self.reduced:  # fewer points have the rows taken out
            parts = [m for m in (self.kept.get(plot.id), self.used.get(plot.id)) if m]
        if shown is None or not np.all(np.isfinite(shown.x) & np.isfinite(shown.y)):
            parts += [f"np.isfinite({x})", f"np.isfinite({y})"]
        mask = parts[0] if parts else None
        what = f"The {'dips' if how.dips else 'peaks'} of {_describe(plot)}"
        if shown is not None and peak_rows(plot, shown).sum() < 3:
            self.emit(f"# {what}: too few points to have any.")
            return False
        self.emit(
            *textwrap.wrap(
                f"{what}, marked with {'their x' if how.labels else 'triangles'}.",
                WIDTH,
                initial_indent="# ",
                subsequent_indent="# ",
            )
        )
        if len(parts) > 1 or (parts and parts[0].startswith("np.isfinite")):
            mask = self._free("measured")
            self.emit(f"{mask} = " + " & ".join(parts))
        values = y if mask is None else f"{y}[{mask}]"
        span = f"np.ptp({values})"
        prominence = (
            f"{PROMINENCE} * {span}" if how.prominence is None else _num(how.prominence)
        )
        options = [f"prominence={prominence}"]
        if how.distance > 1:
            options.append(f"distance={how.distance}")
        places = self._free("peaks")
        searched = f"-{values}" if how.dips else values
        found = places if mask is None else self._free("found")
        self.call(f"{found}, _ = find_peaks", searched, *options)
        if mask is not None:
            self.emit(f"{places} = np.flatnonzero({mask})[{found}]")
        for name, ends in zip((x, y), cuts, strict=True):
            for a, b in ends:
                self.emit(
                    f"{places} = {places}[~(({name}[{places}] > {_num(a)}) & "
                    f"({name}[{places}] < {_num(b)}))]  # not within a break"
                )
        head = f"for xp, yp in zip({x}[{places}], {y}[{places}]):"
        self.emit(head)
        if how.labels:
            text = (
                'f"{xp:.4g}"' if how.decimals is None else f'f"{{xp:.{how.decimals}f}}"'
            )
            if self.figure.decimal_comma:
                text = f'{text}.replace(".", ",")'
            options = {
                k: _value(v)
                for k, v in peak_label(how.dips).items()
                if k != "arrowprops"
            }
            arrow = peak_label(how.dips)["arrowprops"]
            options["arrowprops"] = (
                "{"
                + ", ".join(f"{_str(k)}: {_value(v)}" for k, v in arrow.items())
                + "}"
            )
            self.call(
                f"note = {ax}.annotate",
                text,
                "(xp, yp)",
                indent="    ",
                **options,
                zorder=_num(plot.zorder),
            )
            self.emit("    note.set_in_layout(False)  # it must not squeeze the panel")
        else:
            offset = -MARK_OFFSET if how.dips else MARK_OFFSET
            self.emit(
                f"    raised = offset_copy({ax}.transData, fig=fig, y={offset}, "
                'units="points")'
            )
            self.call(
                f"{ax}.plot",
                "xp",
                "yp",
                indent="    ",
                transform="raised",
                zorder=_num(plot.zorder),
                **{k: _value(v) for k, v in peak_mark(how.dips).items()},
            )
        if shown is None:
            return True
        return outside_breaks(peaks_of(plot, shown), shown, *cuts).size > 0

    def _smooths(self) -> bool:
        return any(self.artists[i].smoothing is not None for i in self.processed)

    def _grouped(self) -> bool:
        """Whether a reduction averages groups, which takes SciPy."""
        return any(
            self.artists[plot_id].reduction.method != "every"
            for plot_id in self.reduced
        )

    def _reduce(self) -> None:
        """Fewer points drawn (decision 0045): the same steps and calls as
        `figscribe.reduce`, so that the script agrees with the preview."""
        if not self.reduced:
            return
        self.section("Fewer points")
        several = len(self.reduced) > 1
        for number, plot_id in enumerate(self.reduced, start=1):
            self._reduce_plot(self.artists[plot_id], f"_{number}" if several else "")
        for plot_id in self.reduced:  # the masks are used up: the points are final
            for masks in (self.kept, self.used):
                if plot_id in masks:
                    self._retired.add(masks.pop(plot_id))

    def _scratch(self, base: str, suffix: str) -> str:
        name = base + suffix
        while name in self._taken():
            name += "_"
        self._retired.add(name)
        return name

    def _reduce_plot(self, plot, suffix: str) -> None:
        how = plot.reduction
        before, out = self.reduced_from[plot.id], self.reduced[plot.id]
        x, y = before["x"], before["y"]
        kept, used = self.kept.get(plot.id), self.used.get(plot.id)
        n = how.count
        rows = self._scratch("rows", suffix)
        what = {
            "mean": f"every {n} rows of the file are averaged",
            "median": f"the median of every {n} rows of the file is taken",
            "every": f"every {n}th row of the file is kept",
            "interval": f"the rows are averaged over intervals of {how.width:g} in {x}",
        }[how.method]
        error = ""
        if "yerr" in out and how.method in ("mean", "interval"):
            error = (
                ", the errors are propagated"
                if "yerr" in before
                else ", the error is the standard error of the mean"
            )
        self.emit(
            f"# {_describe(plot).capitalize()}: {what}{error}.",
            "# Rows left out are taken out first; the groups stay where they are",
            "# in the file.",
            f"{rows} = np.arange(len({x}))",
        )

        def pick(name: str, mask: str | None) -> str:
            return name if mask is None else f"{name}[{mask}]"

        refs = [getattr(plot, f, None) for f in ("x", "y", "xerr", "yerr")]
        columns = [x, y, *(before[f] for f in ("xerr", "yerr") if f in before)]
        finite = None
        if not self._all_finite([ref for ref in refs if ref is not None]):
            finite = self._scratch("finite", suffix)
            checks = " & ".join(f"np.isfinite({c})" for c in columns)
            self.emit(f"{finite} = {checks}")
        measured = None
        if parts := [m for m in (finite, kept, used) if m is not None]:
            measured = self._scratch("measured", suffix)
            self.emit(f"{measured} = {' & '.join(parts)}")
        member, filled = measured, y
        if how.replace_left_out and kept is not None:
            good, replaced, filled, member = (
                self._scratch(base, suffix)
                for base in ("good", "replaced", "filled", "member")
            )
            where = " & ".join([f"~{kept}", f"np.isfinite({x})", *filter(None, [used])])
            self.emit(
                "# A row left out is replaced by the mean of the nearest rows kept",
                "# before and after it.",
                f"{good} = np.flatnonzero({measured})",
                f"{replaced} = {where} & ({good}.size > 0)",
                f"{filled} = {y}.copy()",
                f"for row in np.flatnonzero({replaced}):",
                f"    at = np.searchsorted({good}, row)",
                f"    near = {good}[[max(at - 1, 0), min(at, {good}.size - 1)]]",
                f"    {filled}[row] = {y}[near].mean()",
                f"{member} = {measured} | {replaced}",
            )
        if how.method in ("mean", "median") and not how.keep_last:
            last = f"{rows} < len({x}) // {n} * {n}"
            self.emit("# The last group has fewer rows than the others and is dropped.")
            if member is None:
                member = measured = self._scratch("measured", suffix)
                self.emit(f"{member} = {last}")
            elif member == measured:
                self.emit(f"{measured} = {measured} & ({last})")
            else:
                self.emit(
                    f"{member} = {member} & ({last})",
                    f"{measured} = {measured} & {member}",
                )

        if how.method == "every":
            self._reduce_every(plot, suffix, rows, member, measured, filled)
            return

        def groups_and_statistics() -> None:
            group, bins, among, count = (
                self._scratch(base, suffix)
                for base in ("group", "bins", "among", "count")
            )
            if how.method == "interval":
                start = self._scratch("start", suffix)
                inside = " & ".join(m for m in (finite, used) if m is not None)
                self.emit(
                    f"{start} = {pick(x, inside or None)}.min()",
                    f"{group} = (({pick(x, member)} - {start}) // {how.width!r})"
                    ".astype(int)",
                )
            else:
                self.emit(f"{group} = {pick(rows, member)} // {n}")
            self.emit(
                f"_, {group} = np.unique({group}, return_inverse=True)",
                f"{bins} = np.arange({group}.max() + 2)",
            )

            def statistic(values: str, kind: str, groups: str = group) -> str:
                return (
                    f'binned_statistic({groups}, {values}, "{kind}", bins={bins})'
                    ".statistic"
                )

            self.emit(
                f"{out['x']} = {statistic(pick(x, member), 'mean')}",
                f"{out['y']} = "
                + statistic(
                    pick(filled, member), "median" if how.method == "median" else "mean"
                ),
            )
            if how.method == "median" or not {"xerr", "yerr"} & set(out):
                return
            # The errors count the rows measured, not the ones replaced.
            groups = group
            if member != measured:
                groups = among
                self.emit(f"{among} = {group}[{pick(measured, member)}]")
            self.emit(f"{count} = {statistic(pick(y, measured), 'count', groups)}")
            for field in ("xerr", "yerr"):
                if field not in out:
                    continue
                if field in before:
                    sigma = pick(before[field], measured)
                    steps = [
                        statistic(f"{sigma} ** 2", "sum", groups),
                        f"np.sqrt({out[field]}) / np.maximum({count}, 1)",
                    ]
                else:
                    steps = [
                        statistic(pick(y, measured), "std", groups),
                        f"{out[field]} / np.sqrt(np.maximum({count} - 1, 1))",
                    ]
                self.emit(
                    *(f"{out[field]} = {step}" for step in steps),
                    f"{out[field]}[{out[field]} == 0] = np.nan"
                    "  # no error to weight by",
                )

        mark = len(self.lines)
        groups_and_statistics()
        if member is None:
            return
        # No row left (a range that holds none, say): the renderer draws no
        # point, and the statistics of no rows would stop the script.
        inner = self.lines[mark:]
        del self.lines[mark:]
        names = " = ".join(out[f] for f in ("x", "y", "xerr", "yerr") if f in out)
        self.emit(
            f"# Without a row left, nothing is drawn for {_describe(plot)}.",
            f"if {member}.any():",
            *(textwrap.indent(line, "    ") for line in inner),
            "else:",
            f"    {names} = np.empty(0)",
        )

    def _reduce_every(self, plot, suffix, rows, member, measured, filled) -> None:
        """Every n-th row as it is; the rows left out and replaced have no error."""
        before, out, n = (
            self.reduced_from[plot.id],
            self.reduced[plot.id],
            plot.reduction.count,
        )
        if member is None:

            def taken(name: str) -> str:
                return f"{name}[::{n}]"
        else:
            picked = self._scratch("picked", suffix)
            self.emit(f"{picked} = {member} & ({rows} % {n} == 0)")

            def taken(name: str) -> str:
                return f"{name}[{picked}]"

        lines = [(out["x"], taken(before["x"])), (out["y"], taken(filled))]
        for field in ("xerr", "yerr"):
            if field in out:
                own = taken(before[field])
                if measured is not None:
                    own = f"np.where({taken(measured)}, {own}, np.nan)"
                lines.append((out[field], own))
        self.emit(*(f"{name} = {text}" for name, text in lines))

    def _name_functions(self) -> dict[str, str]:
        """A name for each function that is drawn: from its legend entry where
        that makes one, which no builtin has."""
        found = {}
        for oid, (span, _) in self.places.items():
            function = self.artists[oid]
            if span is None or problem(function) is not None:
                continue
            # Ending in "function", it takes no name of a fit model, an axes or
            # a helper of the script.
            slug = _slug(function.label or "")
            base = f"{slug}_function" if slug else "function"
            if not base.isidentifier():
                base = "function"
            found[oid] = self._free(base)
        return found

    def _function_defs(self) -> None:
        """Each function as a def of its own, from the checked formula: the
        text in the project file is never written out."""
        if not self.functions:
            return
        self.section("Functions")
        for oid, name in self.functions.items():
            function = self.artists[oid]
            expression = function.expression
            body = numpy_code(expression)
            if not uses_x(expression):  # one number: a value for every x
                body = f"{body} + np.zeros_like(x)"
            names = list(function_values(function))
            self.emit("", f"def {name}({', '.join(['x', *names])}):")
            if names and divides(expression):
                # Python's numbers stop at 1 / 0; NumPy's give inf, as drawn.
                values = ", ".join(f"np.float64({n})" for n in names)
                self.emit(f"    {', '.join(names)} = {values}")
            self.emit(f"    return {body}", "")

    def _function(self, ax: str, function: FunctionPlot, common: dict) -> None:
        span, sets = self.places[function.id]
        name = self.functions.get(function.id)
        if name is None:
            why = "has no x range"
            if problem(function) is not None:
                why = "has a formula that cannot be read"
            elif self.data is None:
                why = "has an x range that comes from the data, which could not be read"
            self.emit(f"# {_describe(function)} {why}, so it is not drawn.")
            return
        index, panel = next(
            (i, a) for i, a in enumerate(self.figure.axes) if function in a.artists
        )
        low, high = (float(end) for end in span)
        if function.curve_range is None:
            if typed_limits(self.figure, index, "x") is None:
                self.emit("# Over the x range of the data, as figscribe drew it.")
        xs = self._free(f"x_{name}")
        space = "geomspace" if log_x(self.figure, index) and low > 0 else "linspace"
        arguments = [xs, *(repr(float(v)) for v in function_values(function).values())]
        curve = f"{name}({', '.join(arguments)})"
        if self._cut == ([], []):
            self.emit(f"{xs} = np.{space}({low!r}, {high!r}, {CURVE_POINTS})")
        else:
            curve = self._broken_curve(xs, curve, space, (low, high), False, None)
            if curve is None:
                self.emit(
                    f"# {_describe(function)} lies within a break, so it is not drawn."
                )
                return
        kwargs = {
            "color": _str(function.color),
            "linestyle": _str(function.linestyle),
            "linewidth": _num(function.linewidth),
        }
        if sets == "both":
            self.call(f"{ax}.plot", xs, curve, **kwargs, **common)
            return
        if sets != "none" and curve.endswith(")"):
            values = self._free(f"{name}_values")
            self.emit(f"{values} = {curve}")
            curve = values
        line = self._free(f"{name}_line")
        kwargs |= common | {"transform": f"{ax}.transData"}
        self.call(f"{line} = Line2D", xs, curve, **kwargs)
        self.emit(f"{ax}.add_artist({line})  # leaves the limits to the data")
        if sets != "none":
            other = "x" if sets == "y" else "y"
            self.emit(
                f"# Nothing else scales this {sets} axis; {other} stays the data's."
            )
            self.call(
                f"{ax}.update_datalim",
                f"np.column_stack([{xs}, {curve}])",
                **{f"update{other}": "False"},
            )
            self.emit(f"{ax}.autoscale_view(scale{other}=False)")

    def _fit_models(self) -> None:
        if not self.fits:
            return
        self.section("Fit models")
        for fit_id, (function, _) in self.fits.items():
            fit = self.artists[fit_id]
            names = parameter_names(fit.model)
            self.emit("", f"def {function}(x, {', '.join(names)}):")
            self.emit(f"    return {numpy_source(fit.model)}", "")
            if fit_id in self.held:
                free = free_parameters(fit.model, fit.fixed)
                values = {n: fit.initial_values.get(n, 1.0) for n in names}
                held = ", ".join(f"{n} is held at {values[n]:g}" for n in fit.fixed)
                arguments = [n if n in free else repr(float(values[n])) for n in names]
                self.emit(
                    "",
                    f"# The fit varies {_and(free)}; {held}.",
                    f"def {self.held[fit_id]}(x, {', '.join(free)}):",
                    f"    return {function}(x, {', '.join(arguments)})",
                )

    def _allan_deviations(self) -> None:
        if not self.allan:
            return
        self.section("Allan deviation")
        self.emit(*OVERLAPPING_ADEV.splitlines(), "")
        for plot_id, names in self.allan.items():
            plot = self.artists[plot_id]
            tau0, phase, m, adev = (names[n] for n in ("tau0", "phase", "m", "adev"))
            values = self.column(plot.values)
            kind = "phase in s" if plot.data_type == "phase" else "fractional frequency"
            self.emit("", f"# {_describe(plot)}: {values} is {kind}.")
            times = None
            if plot.time is not None:
                times = self.column(plot.time)
                if self.is_time(plot.time):
                    seconds = self._free(f"{times}_s")
                    self.emit(
                        f'{seconds} = ({times} - {times}[0]) / np.timedelta64(1, "s")'
                    )
                    times = seconds
                self.emit(
                    f"# The sample interval is the median step of {times}.",
                    f"{tau0} = np.median(np.diff({times}))",
                )
            else:
                self.emit(f"{tau0} = {float(plot.sample_interval)!r}  # s")
            if plot.x_range is not None:
                since, kept = names["since"], names["samples"]
                elapsed = (
                    f"({times} - {times}[0])"
                    if times is not None
                    else f"np.arange({values}.size) * {tau0}"
                )
                shown = plot.x_conversion
                unit = shown.unit if shown else None
                low, high = plot.x_range
                self.emit(
                    f"# Only the samples from {low:g} to {high:g} {unit or 's'} "
                    "after the first.",
                    f"{since} = "
                    f"{scale_expression(elapsed, shown) if shown else elapsed}",
                    f"{kept} = {values}[({since} >= {_num(low)}) & ({since} <= "
                    f"{_num(high)})]",
                )
                values = kept
            if plot.data_type == "phase":
                self.emit(f"{phase} = {values}")
            else:
                self.emit(
                    "# Summed up into phase, starting from 0.",
                    f"{phase} = np.concatenate([[0.0], np.cumsum({values}) * {tau0}])",
                )
            spacing = {
                "octave": f"{m} = 2 ** np.arange(62)  # tau = 1, 2, 4, 8, ... tau0",
                "decade": f"{m} = np.array([k * 10**e for e in range(19) for k in "
                "(1, 2, 5)])",
                "all": f"{m} = np.arange(1, ({phase}.size - 1) // 2 + 1)",
            }[plot.taus]
            self.emit(spacing)
            if plot.taus != "all":
                self.emit(f"{m} = {m}[{m} <= ({phase}.size - 1) // 2]")
            self.emit(f"{adev} = overlapping_adev({phase}, {tau0}, {m})")
            if "tau" in names:
                taus = f"{m} * {tau0}"
                if plot.x_conversion:
                    taus = scale_expression(taus, plot.x_conversion)
                self.emit(f"{names['tau']} = {taus}")
                if "adev_err" in names:
                    err = names["adev_err"]
                    self.emit(f"{err} = {adev} / np.sqrt({phase}.size - 2 * {m})")

    def _allan_plot(self, ax: str, plot, common: dict[str, str]) -> None:
        if plot.id not in self.allan:
            self.emit(
                f"# {_describe(plot)}: {self.column(plot.values)} has gaps, so its "
                "Allan deviation is not drawn."
            )
            return
        names = self.allan[plot.id]
        tau0, phase, m, adev = (names[n] for n in ("tau0", "phase", "m", "adev"))
        kwargs = {}
        if plot.error_bars:
            kwargs["yerr"] = names.get(
                "adev_err", f"{adev} / np.sqrt({phase}.size - 2 * {m})"
            )
        kwargs |= _some(color=plot.color)
        kwargs |= {
            "marker": _str(plot.marker or "none"),
            "markersize": _num(plot.markersize),
            "linestyle": _str(plot.linestyle),
            "linewidth": _num(plot.linewidth),
        }
        taus = names.get("tau")
        if taus is None:
            taus = f"{m} * {tau0}"
            if plot.x_conversion:
                taus = scale_expression(taus, plot.x_conversion)
        if self._cut != ([], []) and plot.linestyle not in NO_LINE:
            self.emit("# No line across a break: a NaN between the points beside it.")
            cuts = self._cuts(taus, adev)
            floats = np.zeros(0)
            if "yerr" in kwargs:
                kwargs["yerr"] = self._apart(cuts, "line_yerr", kwargs["yerr"], floats)
            taus = self._apart(cuts, "line_x", taus, floats)
            adev = self._apart(cuts, "line_y", adev, floats)
        self.call(f"{ax}.errorbar", taus, adev, **kwargs, **common)

    def _fits(self) -> None:
        for fit_id, (function, popt) in self.fits.items():
            fit = self.artists[fit_id]
            target = self.artists[fit.target]
            self.section(f"Fit: {_describe(fit)} to {_describe(target)}")
            x, y = self.shown(target, "x"), self.shown(target, "y")
            yerr = self._yerr(target)
            names = parameter_names(fit.model)
            arrays = [a for a in (x, y, yerr) if a is not None]
            used = []
            if self._finite(fit) is not True:
                self.emit(
                    "# curve_fit needs finite values.",
                    "valid = " + " & ".join(f"np.isfinite({a})" for a in arrays),
                )
                used.append("valid")
            if fit.target in self.kept:
                used.append(self.kept[fit.target])
            if fit.target in self.used:
                used.append(self.used[fit.target])
            if fit_id in self.ranges:
                low, high = fit.fit_range
                mask = self.ranges[fit_id]
                self.emit(
                    f"# The fit uses the points with {x} from {low:g} to {high:g}.",
                    f"{mask} = ({x} >= {low!r}) & ({x} <= {high!r})",
                )
                used.append(mask)
            if used:
                points = " & ".join(used)
                x, y = f"{x}[{points}]", f"{y}[{points}]"
                yerr = f"{yerr}[{points}]" if yerr is not None else None
            free = free_parameters(fit.model, fit.fixed)
            start = [fit.initial_values.get(n, 1.0) for n in free]
            kwargs = {"p0": "[" + ", ".join(repr(float(v)) for v in start) + "]"}
            if (bounds := _bounds(free, fit.parameter_bounds)) is not None:
                kwargs["bounds"] = bounds
            if yerr is not None:
                kwargs |= {"sigma": yerr, "absolute_sigma": "True"}
            pcov = "pcov" if popt == "popt" else popt.replace("popt", "pcov")
            held = self.held.get(fit_id)
            fitted = f"{popt}_free" if held else popt
            self.call(f"{fitted}, {pcov} = curve_fit", held or function, x, y, **kwargs)
            if held:
                values = [
                    f"{fitted}[{free.index(n)}]"
                    if n in free
                    else repr(float(fit.initial_values.get(n, 1.0)))
                    for n in names
                ]
                self.emit(f"{popt} = [{', '.join(values)}]")
            result = fit.result
            if result.reduced_chi_square is not None:
                self.emit(
                    f"# figscribe found χ²/ndf = {result.reduced_chi_square:.3g} "
                    f"for this fit."
                )
            labels = "[" + ", ".join(_str(n) for n in free) + "]"
            perr = "perr" if popt == "popt" else popt.replace("popt", "perr")
            self.emit(
                f"{perr} = np.sqrt(np.diag({pcov}))",
                f"for name, value, error in zip({labels}, {fitted}, {perr}):",
                '    print(f"{name} = {value:.6g} ± {error:.2g}")',
            )
            for name in fit.fixed:
                value = fit.initial_values.get(name, 1.0)
                self.emit(f"print({_str(f'{name} = {value:.6g} (held)')})")

    def _why_not_drawn(self, fit: FitCurve) -> str:
        if fit.result and self._points_to_fit(fit) == 0:
            return "has no point left to run on"
        if fit.result and not fit.result.converged:
            return "did not converge"
        return "is not fitted yet"

    def _points_to_fit(self, fit: FitCurve) -> int | None:
        """How many points the fit has left to run on; None if the data is not
        at hand. None left (a range that keeps no row) is what the renderer
        draws nothing for, and curve_fit would stop on."""
        target = self.artists.get(fit.target)
        if self.data is None or target is None:
            return None
        try:
            shown = plot_data(target, self.data)
        except (DataError, KeyError, ValueError):
            return None
        return int(
            fitted_points(shown, getattr(target, "left_out", ()), fit.fit_range).sum()
        )

    def _finite(self, fit: FitCurve) -> bool | None:
        """Whether all data of the fit is finite; None if unknown."""
        if fit.target in self.allan:  # a derived series without a gap is finite
            return True
        if fit.target in self.reduced:  # means are finite; an error may be missing
            return None if self._yerr(self.artists[fit.target]) else True
        if self.data is None:
            return None
        target = self.artists[fit.target]
        refs = [target.x, target.y]
        if isinstance(target, ErrorbarPlot) and target.yerr is not None:
            refs.append(target.yerr)
        return all(bool(np.all(np.isfinite(self.data(r)))) for r in refs)

    def _figure(self) -> None:
        figure = self.figure
        self.section(
            f"Figure: {figure.name}, "
            f"{_num(figure.width_mm)} × {_num(figure.height_mm)} mm"
        )
        kwargs = {
            "figsize": f"({_num(figure.width_mm)} / {_num(MM_PER_INCH)}, "
            f"{_num(figure.height_mm)} / {_num(MM_PER_INCH)})",
            "dpi": _num(figure.dpi),
        }
        if figure.layout.constrained_layout:
            kwargs["layout"] = '"constrained"'
        self.call("fig = plt.figure", **kwargs)
        layout = figure.layout
        grid_kwargs = {
            name: _value(getattr(layout, name))
            for name in ("width_ratios", "height_ratios", "hspace", "wspace")
            if getattr(layout, name) is not None
        }
        simple = (layout.rows, layout.cols) == (1, 1) and not grid_kwargs
        if not simple:
            self.call(
                "grid = fig.add_gridspec",
                str(layout.rows),
                str(layout.cols),
                **grid_kwargs,
            )
        for i in creation_order(figure):
            axes = figure.axes[i]
            name = self.axes_names[i]
            if axes.inset is not None:
                host = self.axes_names[inset_parent(figure, i)]
                bounds = _value(list(axes.inset.bounds))
                self.emit(f"{name} = {host}.inset_axes({bounds})")
                continue
            kwargs = {}
            for axis, key in (("x", "sharex"), ("y", "sharey")):
                partner = share_partner(figure, i, axis)
                if partner is not None:
                    kwargs[key] = self.axes_names[partner]
            where = (
                []
                if simple
                else [
                    f"grid[{_span(axes.row, axes.rowspan)}, "
                    f"{_span(axes.col, axes.colspan)}]"
                ]
            )
            self.call(f"{name} = fig.add_subplot", *where, **kwargs)
        for i in creation_order(figure):
            self._panel(i, figure.axes[i])
        if self._date_ticks:
            self.emit("", "# Date axes, now that everything is plotted.")
            for axis in self._date_ticks:
                self._dates(*axis)
        if self._shared_ticks:
            self.emit(
                "",
                "# Ticks of shared axes, now that every panel has set its scale:",
                "# setting it again would undo them.",
            )
        for shared_axis in self._shared_ticks:
            self._ticks(*shared_axis)
        if self._broken_later:
            self.emit(
                "",
                "# Broken axes, now that everything is plotted: their scale, which",
                "# squeezes each break, their range and every tick.",
            )
        for scale, axis in self._broken_later:
            if scale is not None:
                self._broken_scale(axis[0], axis[1], *scale)
            self._ticks(*axis)
        hidden = hidden_tick_labels(figure)
        if any(x or y for x, y in hidden):
            self.emit(
                "", "# Shared axes: tick labels only where no partner shows them."
            )
        for name, (hide_x, hide_y) in zip(self.axes_names, hidden, strict=True):
            if hide_x:
                self.emit(
                    f'{name}.tick_params(axis="x", which="both", labelbottom=False)'
                )
            if hide_y:
                self.emit(
                    f'{name}.tick_params(axis="y", which="both", labelleft=False)'
                )
        self._align_labels()
        labels = panel_labels(figure)
        if labels:
            self._panel_labels(labels)
        self._cut_breaks()

    def _cut_breaks(self) -> None:
        """Last, when everything to be clipped is there."""
        calls = []
        for i, axes in enumerate(self.figure.axes):
            kwargs = {
                f"{name}_breaks": _value(self.broken[axes.id, name][0])
                for name in ("x", "y")
                if (axes.id, name) in self.broken
            }
            if not kwargs:
                continue
            ax = self.axes_names[i]
            if axes.y_right is not None:
                kwargs["twin"] = f"{ax}_right"
            if self.figure.open_frame:
                kwargs["frame"] = "False"
            calls.append((ax, kwargs))
        if self.data is None and _breaks_set(self.figure):
            self.emit("", "# The axis breaks are left out: the data could not be read.")
        if calls:
            self.emit("", "# Nothing is drawn within a break; marks stand at its ends.")
        for ax, kwargs in calls:
            self.call("cut_out", ax, **kwargs)

    def _align_labels(self) -> None:
        """Line up the axis labels of the panels, as the renderer does: the
        panels in the grid and their right y axes, never insets or colour
        bars, so those are named when the figure has any."""
        figure = self.figure
        aligned = aligned_axes(figure)
        if not (figure.align_labels and aligned):
            return
        self.emit("", "# Axis labels of the panels on one line.")
        everything = len(aligned) == len(figure.axes) and not any(
            getattr(artist, "colorbar", None) is not None
            for axes in figure.axes
            for artist in axes.artists
        )
        if everything:  # then fig.axes are the panels and their right axes
            self.emit("fig.align_labels()")
            return
        names = []
        for i in aligned:
            names.append(self.axes_names[i])
            if figure.axes[i].y_right is not None:
                names.append(f"{self.axes_names[i]}_right")
        self.call("fig.align_labels", f"[{', '.join(names)}]")

    def _panel_labels(self, labels: dict[int, str]) -> None:
        options = {
            key: _value(value)
            for key, value in panel_label_options(self.figure.panel_labels).items()
        }
        if len(labels) == 1:
            ((index, text),) = labels.items()
            self.emit("", "# Panel label")
            self.call(f"{self.axes_names[index]}.annotate", _str(text), **options)
            return
        pairs = [f"({self.axes_names[i]}, {_str(text)})" for i, text in labels.items()]
        self.emit("", "# Panel labels, in reading order")
        line = f"for ax, label in [{', '.join(pairs)}]:"
        if len(line) <= WIDTH:
            self.emit(line)
        else:
            self.emit("for ax, label in [", *(f"    {p}," for p in pairs), "]:")
        self.call("ax.annotate", "label", indent="    ", **options)

    def _panel(self, index: int, axes: Axes) -> None:
        self._panel_index, self._panel_axes = index, axes
        ax = self.axes_names[index]
        title = (
            f"Panel {_letter(index).upper()}" if len(self.figure.axes) > 1 else "Plot"
        )
        if axes.inset is not None:
            host = _letter(inset_parent(self.figure, index)).upper()
            title += f", inset in Panel {host}"
        self.emit("", f"# {title}" + (f": {axes.title}" if axes.title else ""))
        if axes.title is not None:
            size = {"fontsize": _num(axes.title_size)} if axes.title_size else {}
            self.call(f"{ax}.set_title", _str(axes.title), **size)
        for name in ("x", "y"):
            shared = sharing_specs(self.figure, index, name)
            self._axis(ax, name, (index, name), shared)
        right = None
        if axes.y_right is not None:
            right = f"{ax}_right"
            self.emit(f"{right} = {ax}.twinx()")
            if self.figure.open_frame:
                self.emit(f'{right}.spines["right"].set_visible(True)')
            self._axis(right, "y", (index, "y_right"), [])
        self._grid(ax, axes)
        # Those the renderer drew the panel's axes with: the script cuts there.
        x_breaks, y_breaks = (
            self.broken.get((axes.id, name), ([],))[0] for name in ("x", "y")
        )
        for artist in axes.artists:
            if artist.id in self.skipped:
                told = f"{_describe(artist)} is not drawn: {self.skipped[artist.id]}."
                self.emit(
                    *textwrap.wrap(
                        told, WIDTH, initial_indent="# ", subsequent_indent="# "
                    )
                )
                continue
            on_right = artist.axis == "right" and right is not None
            # The breaks of the y axis are the left one's.
            self._cut = (x_breaks, [] if on_right else y_breaks)
            self._artist(right if on_right else ax, artist)
        rooms: dict[str, float] = {}
        for artist in axes.artists:  # once all are drawn, as in the window
            if self._marks_peaks(index, artist):
                on_right = artist.axis == "right" and right is not None
                spec = axes.y_right if on_right else axes.y
                cuts = (x_breaks, [] if on_right else y_breaks)
                target = right if on_right else ax
                if self._peaks(target, artist, cuts) and spec.limits is None:
                    room = LABEL_ROOM if artist.peaks.labels else MARK_ROOM
                    rooms[target] = max(room, rooms.get(target, 0.0))
        for target, room in rooms.items():
            self.emit(
                f"{target}.margins(y={room}, tight=None)  # room at the outermost peaks"
            )
        if axes.legend.visible:
            self._legend(ax, axes.legend, right)

    def _grid(self, ax: str, axes: Axes) -> None:
        for style in grid_calls(axes):
            kwargs = {}
            if "which" in style:
                kwargs["which"] = _str(style["which"])
            if axes.grid_axis != "both":
                kwargs["axis"] = _str(axes.grid_axis)
            for key in ("color", "linewidth", "linestyle"):
                if key not in style:
                    continue
                if style[key] is None:  # only a width is: half the style's
                    self.emit("# The minor grid lines half as thick as the major.")
                    kwargs[key] = 'plt.rcParams["grid.linewidth"] / 2'
                else:
                    kwargs[key] = (_num if key == "linewidth" else _str)(style[key])
            self.call(f"{ax}.grid", "True", **kwargs)

    def _axis(
        self, ax: str, name: str, which: tuple[int, str], shared: list[AxisSpec]
    ) -> None:
        """The axis `which`, (panel index, field), of the panel `ax`; `shared`
        holds the settings of the other panels' axes that are one with it."""
        index, field = which
        key = self.figure.axes[index].id, field
        spec = self.axis_specs[key]
        broken = self.broken.get(key)
        label = axis_label(spec, self.figure.unit_format)
        if label is not None:
            size = {"fontsize": _num(spec.label_size)} if spec.label_size else {}
            if spec.labelpad is not None:
                size["labelpad"] = _num(spec.labelpad)
            self.call(f"{ax}.set_{name}label", _str(label), **size)
        if (index, field) in self.dated:
            self._date_axis(ax, name, spec)
            return
        if spec.scale == "symlog" and spec.symlog_linthresh is not None:
            self.emit(
                f'{ax}.set_{name}scale("symlog", '
                f"linthresh={_num(spec.symlog_linthresh)})"
            )
        elif spec.scale != "linear":
            self.emit(f"{ax}.set_{name}scale({_str(spec.scale)})")
        if spec.limits is not None:
            low, high = spec.limits
            # A log scale takes only the end above zero of a range, so a reversed
            # axis is not written as a swapped range then.
            bad = spec.scale == "log" and min(low, high) <= 0
            if spec.inverted and low < high and not bad:
                low, high = high, low  # as a person writes a reversed axis
            self.emit(f"{ax}.set_{name}lim({_num(low)}, {_num(high)})")
            if spec.inverted and bad:
                self.emit(f"{ax}.{name}axis.set_inverted(True)")
        elif spec.inverted:
            self.emit(f"{ax}.{name}axis.set_inverted(True)")
        if spec.ticks is not None and broken is None:
            kwargs = {}
            if spec.tick_labels is not None:
                kwargs["labels"] = _value(spec.tick_labels)
            self.call(f"{ax}.set_{name}ticks", _value(spec.ticks), **kwargs)
        # A later panel that sets the shared scale again would undo the ticks.
        if broken is not None:  # once everything is plotted
            first = index == sharing_group(self.figure, index, field)[0]
            scale = broken if first else None  # shared panels have one
            self._broken_later.append((scale, (ax, name, spec, shared, key)))
        elif shared and any(s.scale != "linear" for s in (spec, *shared)):
            self._shared_ticks.append((ax, name, spec, shared, key))
        else:
            self._ticks(ax, name, spec, shared, key)

    def _date_axis(self, ax: str, name: str, spec: AxisSpec) -> None:
        """A date axis, as far as it is set before plotting."""
        self.emit(f"{ax}.{name}axis_date()  # dates along {name}")
        if spec.limits is not None:
            low, high = spec.limits
            if spec.inverted and low < high:
                low, high = high, low
            self.emit(f"{ax}.set_{name}lim({_date(low)}, {_date(high)})")
        elif spec.inverted:
            self.emit(f"{ax}.{name}axis.set_inverted(True)")
        if spec.ticks is not None:
            kwargs = {}
            if spec.tick_labels is not None:
                kwargs["labels"] = _value(spec.tick_labels)
            ticks = f"[{', '.join(_date(t) for t in spec.ticks)}]"
            self.call(f"{ax}.set_{name}ticks", ticks, **kwargs)
        self._date_ticks.append((ax, name, spec))

    def _dates(self, ax: str, name: str, spec: AxisSpec) -> None:
        """The ticks of a date axis, as `_apply_date_ticks` of the renderer."""
        axis = f"{ax}.{name}axis"
        if spec.tick_size is not None:
            self.call(
                f"{ax}.tick_params",
                axis=_str(name),
                which='"both"',
                labelsize=_num(spec.tick_size),
            )
        if spec.tick_labels is None:
            fixed = (
                "" if spec.ticks is None else f", locator={axis}.get_major_locator()"
            )
            self.emit(f"date_ticks({axis}{fixed})")
        how, value = minor_ticks(spec)
        if how == "parts":
            self.emit(f"{axis}.set_minor_locator(AutoMinorLocator({value}))")
        elif how == "on":
            self.emit(f"{axis}.minorticks_on()")
        elif self.figure.stylesheet is not None or tick_style(self.figure):
            self.emit(f"{axis}.minorticks_off()")

    def _broken_scale(
        self, ax: str, name: str, breaks: Breaks, width: float, fixed: tuple | None
    ) -> None:
        """The scale of a broken axis, and its range if that was automatic."""
        self.call(
            f"{ax}.set_{name}scale",
            '"function"',
            functions=f"squeezed({_value(breaks)}, {_num(width)})",
        )
        if fixed is not None:
            self.emit(f"{ax}.set_{name}lim({_num(fixed[0])}, {_num(fixed[1])})")

    def _ticks(
        self,
        ax: str,
        name: str,
        spec: AxisSpec,
        shared: list[AxisSpec],
        key: tuple[str, str],
    ) -> None:
        """The tick step, minor ticks and tick numbers of an axis."""
        how, value = minor_ticks(spec)
        if key in self.break_ticks:
            self._placed_ticks(ax, name, self.break_ticks[key], shared)
        else:
            if spec.ticks is None and spec.major_step is not None:
                step = _num(spec.major_step)
                self.emit(f"{ax}.{name}axis.set_major_locator(MultipleLocator({step}))")
            axis = f"{ax}.{name}axis"
            if how == "parts":
                self.emit(f"{axis}.set_minor_locator(AutoMinorLocator({value}))")
            elif how == "step":
                self.emit(f"{axis}.set_minor_locator(MultipleLocator({_num(value)}))")
            elif how == "on":
                self.emit(f"{axis}.minorticks_on()")
            elif (
                self.figure.stylesheet is not None
                or spec.scale != "linear"
                # A panel that shares the axis may have turned them on.
                or any(minor_ticks(other)[0] != "off" for other in shared)
            ):
                self.emit(f"{axis}.minorticks_off()")  # a log axis has some
        if scaling(spec) is not None:
            self._tick_numbers(ax, name, spec)
        elif kind := comma_formatter(spec, self.figure.decimal_comma, shared):
            minor = spec.scale == "log" and how != "off"
            self._comma_numbers(f"{ax}.{name}axis", kind, minor)
        minor = minor_numbers(spec)
        if minor == "silent":
            self.emit(f"{ax}.{name}axis.set_minor_formatter(NullFormatter())")
        elif minor == "ours":
            major = f"{ax}.{name}axis.get_major_formatter()"
            self.call(
                f"{ax}.{name}axis.set_minor_formatter", f"MinorLogNumbers({major})"
            )
        if spec.tick_size is not None:
            self.call(
                f"{ax}.tick_params",
                axis=_str(name),
                which='"both"',
                labelsize=_num(spec.tick_size),
            )

    def _placed_ticks(
        self, ax: str, name: str, ticks: tuple, shared: list[AxisSpec]
    ) -> None:
        """The ticks of a broken axis, each written out: Matplotlib would put
        some into the gaps."""
        major, labels, minor = ticks
        kwargs = {} if labels is None else {"labels": _value(labels)}
        self._tick_list(f"{ax}.set_{name}ticks", major, kwargs)
        if minor:
            self._tick_list(f"{ax}.set_{name}ticks", minor, {"minor": "True"})
        elif self.figure.stylesheet is not None or any(
            minor_ticks(other)[0] != "off" for other in shared
        ):  # a panel sharing the axis may have set some
            self.emit(f"{ax}.{name}axis.minorticks_off()")

    def _tick_list(self, call: str, ticks: list[float], kwargs: dict[str, str]) -> None:
        """`call`(ticks, …), the list over several lines if it is long."""
        if len(f"    {_value(ticks)},") <= WIDTH:
            self.call(call, _value(ticks), **kwargs)
            return
        numbers = ", ".join(_num(t) for t in ticks) + ","
        self.emit(f"{call}(", "    [")
        self.emit(
            *textwrap.wrap(
                numbers, WIDTH, initial_indent=" " * 8, subsequent_indent=" " * 8
            )
        )
        self.emit("    ],")
        self.emit(*(f"    {k}={v}," for k, v in kwargs.items()), ")")

    def _free(self, base: str) -> str:
        """`base`, or `base2`, `base3`…: a name nothing else has, now taken."""
        name, n = base, 2
        while name in {*self._taken(), *self._masks}:
            name, n = f"{base}{n}", n + 1
        self._masks.add(name)
        return name

    def _cuts(self, x: str, y: str) -> str:
        """Define where the line through `x` and `y` crosses a break, found by
        the script from its own data; returns the name."""
        name = self._free("cuts")
        kwargs = {
            f"{axis}_breaks": _value(breaks)
            for axis, breaks in zip(("x", "y"), self._cut, strict=True)
            if breaks
        }
        self.call(f"{name} = across_breaks", x, y, **kwargs)
        return name

    def _apart(self, cuts: str, base: str, expression: str, source) -> str:
        """Define `base`, or a free name like it: `expression` with a NaN at the
        positions `cuts`; `source` the values, whole numbers or not."""
        name = self._free(base)
        if np.asarray(source).dtype.kind != "f":
            expression = f"np.asarray({expression}, dtype=float)"
        self.call(f"{name} = np.insert", expression, cuts, "np.nan")
        return name

    def _tick_numbers(self, ax: str, name: str, spec: AxisSpec) -> None:
        """The formatter of an axis whose numbers the script writes itself; it
        writes what render.ticks.tick_text does."""
        op, factor = scaling(spec)
        value = "v"
        if spec.prefix is not None:
            self.emit(f"# Values shown in {unit_shown(spec)}")
        if (zero := zero_below(spec)) is not None:
            self.emit("# The tick at zero may come out as 1e-17: write it as 0.")
            value = f"(v if abs(v) > {_num(zero)} else 0)"
        number = value if (op, factor) == ("*", "1") else f"{value} {op} {factor}"
        wrappers = ["decimal_comma"] if self.figure.decimal_comma else []
        if spec.number_format == "scientific":
            core = f"power_of_ten({number}, {spec.decimals})"
        else:
            # fix_minus writes "−" as Matplotlib does, not "-".
            wrappers.append("FuncFormatter.fix_minus")
            core = f'f"{{{number}:g}}"'
        if spec.number_format == "fixed":
            self.emit("# + 0 keeps a tiny negative value from reading -0.")
            places = spec.decimals
            core = f'f"{{round({number}, {places}) + 0:.{places}f}}"'
        call = f"{ax}.{name}axis.set_major_formatter"
        text = f"lambda v, _: {_nested(wrappers, core)}"
        if len(f"{call}(FuncFormatter({text}))") <= WIDTH:
            self.emit(f"{call}(FuncFormatter({text}))")
        elif len(f"    FuncFormatter({text})") <= WIDTH:
            self.emit(f"{call}(", f"    FuncFormatter({text})", ")")
        else:
            self.emit(f"{call}(", "    FuncFormatter(")
            self._broken("lambda v, _: ", wrappers, core, indent=8)
            self.emit("    )", ")")

    def _broken(self, head: str, wrappers: list[str], core: str, indent: int) -> None:
        """`head` and the nested calls, one call per level until the rest fits."""
        space = " " * indent
        line = f"{space}{head}{_nested(wrappers, core)}"
        if len(line) <= WIDTH or not wrappers:
            self.emit(line)
            return
        self.emit(f"{space}{head}{wrappers[0]}(")
        self._broken("", wrappers[1:], core, indent + 4)
        self.emit(f"{space})")

    def _comma_numbers(self, axis: str, kind: str, minor: bool) -> None:
        """Matplotlib's own numbers of `axis` (as the script names it), with a
        decimal comma."""
        if kind == "linear":
            self.emit(f"{axis}.set_major_formatter(CommaFormatter())")
            return
        self.emit(f"{axis}.set_major_formatter(CommaLogFormatter())")
        if minor:
            self.emit(f"{axis}.set_minor_formatter(CommaLogFormatter())")

    def _artist(self, ax: str, artist) -> None:
        common = _common(artist, default_zorder=DEFAULT_ZORDER.get(artist.kind, 2.0))
        if isinstance(artist, LinePlot | ScatterPlot | ErrorbarPlot):
            self._points(ax, artist, common)
        elif isinstance(artist, Histogram):
            values = self.shown(artist, "values")
            kwargs = {"bins": _value(artist.bins)}
            if artist.x_range is not None:
                low, high = (_num(end) for end in artist.x_range)
                # NaN lies outside any range, so this drops it too.
                values = f"{values}[({values} >= {low}) & ({values} <= {high})]"
                if isinstance(artist.bins, int):
                    kwargs["range"] = f"({low}, {high})"
            elif not self._all_finite([artist.values]):
                values = f"{values}[np.isfinite({values})]"
            if artist.density:
                kwargs["density"] = "True"
            if artist.histtype != "bar":
                kwargs["histtype"] = _str(artist.histtype)
            kwargs |= _some(color=artist.color)
            self.call(f"{ax}.hist", values, **kwargs, **common)
        elif isinstance(artist, Annotation):
            self._annotation(ax, artist, common)
        elif isinstance(artist, ReferenceLine):
            draw = "axvline" if artist.orientation == "vertical" else "axhline"
            along = "x" if artist.orientation == "vertical" else "y"
            self.call(
                f"{ax}.{draw}",
                self._position(artist, along, artist.at),
                color=_str(artist.color),
                linestyle=_str(artist.linestyle),
                linewidth=_num(artist.linewidth),
                **common,
            )
        elif isinstance(artist, ShadedSpan):
            draw = "axvspan" if artist.orientation == "vertical" else "axhspan"
            along = "x" if artist.orientation == "vertical" else "y"
            self.call(
                f"{ax}.{draw}",
                self._position(artist, along, artist.start),
                self._position(artist, along, artist.end),
                color=_str(artist.color),
                linewidth="0",
                **common,
            )
        elif isinstance(artist, ImagePlot | ColorMesh):
            self._two_d(ax, artist, common)
        elif isinstance(artist, AllanDeviationPlot):
            self._allan_plot(ax, artist, common)
        elif isinstance(artist, FunctionPlot):
            self._function(ax, artist, common)
        elif isinstance(artist, FitCurve):
            self._fit_curve(ax, artist, common)
        elif isinstance(artist, ResidualPlot):
            self._residuals(ax, artist, common)
        else:
            raise NotImplementedError(
                f"generating code for {artist.kind!r} artists is not implemented yet"
            )

    def _annotation(self, ax: str, note: Annotation, common: dict[str, str]) -> None:
        coords = COORDS[note.coords]
        point = note.arrow_to if note.arrow_to is not None else note.position

        def place(at) -> str:
            if coords != "data":
                return _value(tuple(at))
            x, y = (self._position(note, n, v) for n, v in zip("xy", at, strict=True))
            return f"({x}, {y})"

        kwargs = {"xy": place(point)}
        if coords != "data":
            kwargs["xycoords"] = _str(coords)
        if note.arrow_to is not None:
            kwargs["xytext"] = place(note.position)
            if coords != "data":
                kwargs["textcoords"] = _str(coords)
            props = {"arrowstyle": "->"}
            if note.color is not None:
                props["color"] = note.color
            kwargs["arrowprops"] = (
                "dict(" + ", ".join(f"{k}={_str(v)}" for k, v in props.items()) + ")"
            )
        if note.fontsize is not None:
            kwargs["fontsize"] = _num(note.fontsize)
        kwargs |= _some(color=note.color)
        if note.background is not None:
            kwargs["bbox"] = (
                f'dict(boxstyle="round,pad=0.2", facecolor={_str(note.background)}, '
                'edgecolor="none")'
            )
        self.call(f"{ax}.annotate", _str(note.text), **kwargs, **common)

    def _two_d(self, ax: str, artist, common: dict[str, str]) -> None:
        image = isinstance(artist, ImagePlot)
        ref = artist.data if image else artist.c
        values = self.arrays[(ref.source, ref.key)]
        kwargs = {"cmap": _str(artist.cmap)}
        if artist.norm == "log":
            limits = ", ".join(
                f"{k}={_num(v)}"
                for k, v in (("vmin", artist.vmin), ("vmax", artist.vmax))
                if v is not None
            )
            kwargs["norm"] = f"LogNorm({limits})"
        else:
            for key in ("vmin", "vmax"):
                if getattr(artist, key) is not None:
                    kwargs[key] = _num(getattr(artist, key))
        if image:
            kwargs |= {"origin": _str(artist.origin), "aspect": _str(artist.aspect)}
            if artist.extent is not None:
                kwargs["extent"] = _value(list(artist.extent))
            args = [values]
            call = f"{ax}.imshow"
        else:
            args = [values]
            if artist.x is not None or artist.y is not None:
                # Without one of them, the cells are numbered along it.
                x = (
                    self.column(artist.x)
                    if artist.x is not None
                    else f"np.arange({values}.shape[1])"
                )
                y = (
                    self.column(artist.y)
                    if artist.y is not None
                    else f"np.arange({values}.shape[0])"
                )
                args = [x, y, values]
            kwargs["shading"] = '"auto"'
            call = f"{ax}.pcolormesh"
        bar = artist.colorbar
        if bar is None or not bar.visible:
            self.call(call, *args, **kwargs, **common)
            return
        self._mappables += 1
        number = str(self._mappables) if self._mappables > 1 else ""
        mappable = ("image" if image else "mesh") + number
        self.call(f"{mappable} = {call}", *args, **kwargs, **common)
        label = {"label": _str(bar.label)} if bar.label is not None else {}
        if not self.figure.decimal_comma:
            self.call("fig.colorbar", mappable, ax=ax, **label)
        elif artist.norm != "log":
            comma = "CommaFormatter()"
            self.call("fig.colorbar", mappable, ax=ax, **label, format=comma)
        else:
            name = f"colorbar{number}"
            self.call(f"{name} = fig.colorbar", mappable, ax=ax, **label)
            self._comma_numbers(f"{name}.ax.yaxis", "log", minor=True)

    def _all_finite(self, refs) -> bool:
        """Whether the data behind `refs` is all finite; False if unknown."""
        if self.data is None:
            return False
        return all(bool(np.all(np.isfinite(self.data(r)))) for r in refs)

    def _points(self, ax: str, artist, common: dict[str, str]) -> None:
        """A line, scatter or error bar plot; the line runs on through its
        left-out rows, in their color, and their points are drawn apart."""
        x, y = self.shown(artist, "x"), self.shown(artist, "y")
        errors = {
            name: self.shown(artist, name)
            for name in ("xerr", "yerr")
            if self._has_errors(artist, name)
        }
        spread = errors.pop("yerr", None) if banded(artist) else None
        mask = self._shown(artist)
        used = self.used.get(artist.id)
        if mask is not None or self._cut != ([], []):
            x = self._blank(artist, "x", x)
            y = self._blank(artist, "y", y)
        shown = f"np.where({mask}, {y}, np.nan)" if mask else y
        # The band takes the line's color; one from the color cycle is known
        # only once the line is drawn.
        named = spread is not None and artist.band.color is artist.color is None
        broken = self._cut != ([], [])
        has_line = getattr(artist, "linestyle", "none") not in NO_LINE
        left_line = like_the_plot(artist, "linestyle") not in NO_LINE
        apart_rows = mask is not None and mask != used and left_line
        cuts, values = None, None
        if broken and (has_line or spread is not None or apart_rows):
            values = plot_data(artist, self.data)
            self.emit("# No line across a break: a NaN between the points beside it.")
            cuts = self._cuts(x, y)
        line = (x, shown, errors)
        if cuts is not None and has_line:
            line = (
                self._apart(cuts, "line_x", x, values.x),
                self._apart(cuts, "line_y", shown, values.y),
                {
                    k: self._apart(cuts, f"line_{k}", v, getattr(values, k))
                    for k, v in errors.items()
                },
            )
        self._part(ax, artist, *line, {}, common, "line" if named else None)
        if spread is not None:
            band = (x, y, spread, mask)
            if cuts is not None:
                band = (
                    self._apart(cuts, "band_x", x, values.x),
                    self._apart(cuts, "band_y", y, values.y),
                    self._apart(cuts, "band_spread", spread, values.yerr),
                    mask and self._apart_mask(cuts, mask),
                )
            self._band(ax, artist, *band)
        if mask is None or mask == used:
            return  # no row is drawn apart
        color = _str(artist.left_out_color or LEFT_OUT_COLOR)
        apart = {k: v for k, v in common.items() if k != "label"}
        linestyle = like_the_plot(artist, "linestyle")
        if linestyle not in NO_LINE:
            steps = f"{mask}_steps"
            within = f" & {used}[:-1] & {used}[1:]" if used else ""
            self.emit(
                "# The line runs on through the rows left out, in their color.",
                f"{steps} = ~({mask}[:-1] & {mask}[1:]){within}",
            )
            if cuts is not None:
                self.emit(f"{steps}[{cuts} - 1] = False  # not across a break")
            pieces = [
                f"np.column_stack([{v}[:-1], {v}[1:], np.full({v}.size - 1, np.nan)])"
                f"[{steps}].ravel()"
                for v in (x, y)
            ]
            kwargs = {"color": color, "linestyle": _str(linestyle)}
            kwargs["linewidth"] = _num(artist.linewidth)
            self.call(f"{ax}.plot", *pieces, **kwargs, **apart)
        marker = like_the_plot(artist, "marker")
        if marker is None and not isinstance(artist, ErrorbarPlot):
            return
        self.emit("# The rows left out, apart and without a legend entry.")
        rows = f"{used} & ~{mask}" if used else f"~{mask}"
        out = {name: f"{column}[{rows}]" for name, column in errors.items()}
        style = {"color": color, "marker": _str(marker or "none")}
        self._part(ax, artist, f"{x}[{rows}]", f"{y}[{rows}]", out, style, apart)

    def _apart_mask(self, cuts: str, mask: str) -> str:
        name = self._free("band_shown")
        self.call(f"{name} = np.insert", mask, cuts, "False")
        return name

    def _band(self, ax: str, artist, x: str, y: str, spread: str, mask) -> None:
        """The y errors as a band, just behind the points and their line."""
        color = artist.band.color or artist.color
        kwargs = {"where": mask} if mask else {}
        kwargs["color"] = _str(color) if color is not None else "line.get_color()"
        kwargs |= {k: _num(v) for k, v in band_options(artist).items()}
        kwargs["linewidth"] = "0"
        if not artist.visible:
            kwargs["visible"] = "False"
        self.emit("# The y errors as a band, just behind the data.")
        low, high = f"{y} - {spread}", f"{y} + {spread}"
        self.call(f"{ax}.fill_between", x, low, high, **kwargs)

    def _has_errors(self, plot, field: str) -> bool:
        """Whether the plot draws the errors `field` ("xerr", "yerr"): those of
        its column, or, reduced, the ones the reduction made."""
        if plot.id in self.reduced:
            return field in self.reduced[plot.id] and isinstance(plot, ErrorbarPlot)
        return getattr(plot, field, None) is not None

    def _yerr(self, target) -> str | None:
        """The variable of the y errors a fit to `target` is weighted by."""
        if target.id in self.allan:
            return self.allan[target.id].get("adev_err")
        if target.id in self.reduced:
            return self.reduced[target.id].get("yerr")
        if isinstance(target, ErrorbarPlot) and target.yerr is not None:
            return self.shown(target, "yerr")
        return None

    def _shown(self, artist) -> str | None:
        """The mask of the rows drawn as the plot draws them: not left out,
        within its range, and inside the range of each fit that draws the
        others like left out. Defined here when it joins several; None when
        all rows are."""
        if artist.id in self.reduced:
            return None  # the rows left out and outside the range are gone
        parts = []
        if artist.id in self.kept:
            parts.append((self.kept[artist.id], "not left out"))
        if artist.id in self.used:
            parts.append((self.used[artist.id], "in its range"))
        parts += [
            (self.ranges[fit.id], "inside the fit range")
            for fit in self.artists.values()
            if isinstance(fit, FitCurve)
            and fit.target == artist.id
            and fit.outside_as_left_out
            and fit.id in self.ranges
        ]
        if len(parts) <= 1:
            return parts[0][0] if parts else None
        name = "shown"
        while name in {*self._taken(), *self._masks}:
            name += "_"
        self._masks.add(name)
        self.emit(
            f"# Drawn as the plot draws them: {_and([why for _, why in parts])}.",
            f"{name} = {' & '.join(mask for mask, _ in parts)}",
        )
        return name

    def _part(self, ax, artist, x, y, errors, style, options, name=None) -> None:
        """One call that draws points as the plot does, `style` over its own;
        with `name`, the line it draws is kept under that name."""
        color = {"color": style["color"]} if style else _some(color=artist.color)
        if isinstance(artist, LinePlot) or (banded(artist) and "xerr" not in errors):
            kwargs = color | {
                "linestyle": '"none"' if style else _str(artist.linestyle),
                "linewidth": _num(artist.linewidth),
            }
            marker = style.get("marker") or (
                _str(artist.marker) if artist.marker is not None else None
            )
            if marker is not None:
                kwargs |= {"marker": marker, "markersize": _num(artist.markersize)}
            call = f"{name}, = {ax}.plot" if name else f"{ax}.plot"
            self.call(call, x, y, **kwargs, **options)
        elif isinstance(artist, ScatterPlot):
            kwargs = {"s": _num(artist.size)} | color
            kwargs["marker"] = style.get("marker") or _str(artist.marker)
            kwargs |= _some(edgecolors=artist.edgecolor)
            self.call(f"{ax}.scatter", x, y, **kwargs, **options)
        else:
            kwargs = dict(errors) | color
            kwargs["linestyle"] = '"none"' if style else _str(artist.linestyle)
            if not style and artist.linestyle not in NO_LINE:
                kwargs["linewidth"] = _num(artist.linewidth)
            kwargs |= {
                "marker": style.get("marker") or _str(artist.marker),
                "markersize": _num(artist.markersize),
                "capsize": _num(artist.capsize),
                "elinewidth": _num(artist.elinewidth),
            }
            call = f"{name}, _, _ = {ax}.errorbar" if name else f"{ax}.errorbar"
            self.call(call, x, y, **kwargs, **options)

    def _fit_curve(self, ax: str, fit: FitCurve, common: dict[str, str]) -> None:
        if fit.id not in self.fits:
            self.emit(
                f"# {_describe(fit)} {self._why_not_drawn(fit)}, so it is not drawn."
            )
            return
        function, popt = self.fits[fit.id]
        target = self.artists[fit.target]
        x = self.shown(target, "x")
        xs = self._beside(f"{x}_fit")
        index, panel = next(
            (i, a) for i, a in enumerate(self.figure.axes) if fit in a.artists
        )
        x_limits = typed_limits(self.figure, index, "x")
        given = fit.given_ends(x_limits)
        # Where the data begin and end.
        if target.id in self.used:  # NaN lies outside the range too
            first = f"{x}[{self.used[target.id]}].min()"
            last = f"{x}[{self.used[target.id]}].max()"
        elif self._finite(fit) or target.id in self.reduced:
            first, last = f"{x}.min()", f"{x}.max()"
        else:
            first = f"{x}[np.isfinite({x})].min()"
            last = f"{x}[np.isfinite({x})].max()"
        low, high = first, last
        if given is not None:
            low, high = (repr(float(end)) for end in given)
        elif fit.fit_range is not None and not fit.extend_curve:
            # Over the fit range, where there is data.
            low = f"max({fit.fit_range[0]!r}, {low})"
            high = f"min({fit.fit_range[1]!r}, {high})"
        look = None if given is None else self._extrapolated(fit, given)
        # Evenly in log x for an Allan deviation, and over ends of the user's.
        log = log_x(self.figure, index) and (
            isinstance(target, AllanDeviationPlot) if given is None else given[0] > 0
        )
        space = "geomspace" if log else "linspace"
        if given is not None:
            to_limits = fit.curve_to_limits and x_limits is not None
            what = "axis limits" if to_limits else "given ends"
            self.emit(f"# The curve reaches to the {what}, not to the data's.")
        kwargs = _some(color=fit.color) | {
            "linestyle": _str(fit.linestyle),
            "linewidth": _num(fit.linewidth),
        }
        curve = f"{function}({xs}, *{popt})"
        joined = None  # the data's ends, to be sampled where the style changes
        if look:
            names = self._beside(f"{x}_first"), self._beside(f"{x}_last")
            self.emit(
                "# Drawn differently beyond the data: no points back the curve there.",
                f"{names[0]} = {first}",
                f"{names[1]} = {last}",
            )
            first, last = names
            joined = f"np.clip([{first}, {last}], {low}, {high})"
        if self._cut == ([], []):
            sampled = f"np.{space}({low}, {high}, {CURVE_POINTS})"
            if joined:
                self.call(f"{xs} = np.union1d", sampled, joined)
            else:
                self.emit(f"{xs} = {sampled}")
        else:
            shown = plot_data(self.artists[fit.target], self.data)
            measured = shown.x[np.isfinite(shown.x) & shown.used]
            ends = fit.curve_ends(
                float(measured.min()), float(measured.max()), x_limits
            )
            from_data = fit.given_ends(x_limits) is None
            curve = self._broken_curve(xs, curve, space, ends, from_data, joined)
            if curve is None:
                self.emit(
                    f"# {_describe(fit)} lies within a break, so it is not drawn."
                )
                return
        if not look:
            self.call(f"{ax}.plot", xs, curve, **kwargs, **common)
            return
        values = self._beside(f"{xs}_y")
        if curve != values:  # a break may have made the variable already
            self.emit(f"{values} = {curve}")
        measured, beyond = (
            self._beside(f"{xs}_measured"),
            self._beside(f"{xs}_beyond"),
        )
        for name, where in (
            (measured, f"({xs} >= {first}) & ({xs} <= {last})"),
            (beyond, f"({xs} <= {first}) | ({xs} >= {last})"),
        ):
            self.call(f"{name} = np.where", where, values, "np.nan")
        plot, color = f"{ax}.plot", look["color"]
        if color is None:  # the curve's, which may come from the color cycle
            line = self._beside(f"{xs}_line")
            plot, color = f"{line}, = {plot}", f"{line}.get_color()"
        else:
            color = _str(color)
        self.call(plot, xs, measured, **kwargs, **common)
        style = {
            "color": color,
            "linestyle": _str(look["linestyle"]),
            "linewidth": _num(look["linewidth"]),
        }
        rest = {key: value for key, value in common.items() if key != "label"}
        self.call(f"{ax}.plot", xs, beyond, **style, **rest)

    def _extrapolated(
        self, fit: FitCurve, ends: tuple[float, float]
    ) -> dict[str, object] | None:
        """How the curve is drawn beyond the data; None where the renderer draws
        one line."""
        if self.data is None:
            return fit.extrapolated_look(ends, None)
        shown = plot_data(self.artists[fit.target], self.data)
        x = shown.x[np.isfinite(shown.x) & shown.used]
        return fit.extrapolated_look(ends, (float(x.min()), float(x.max())))

    def _broken_curve(
        self,
        xs: str,
        curve: str,
        space: str,
        ends: tuple[float, float] | None,
        from_data: bool,
        joined: str | None,
    ) -> str | None:
        """Define `xs` and, if need be, the values of a curve on a broken axis,
        from `ends`, as the renderer samples it: on each stretch, and no line
        across a break. Returns the y expression to plot; None if nothing is
        left. `from_data` says the ends are the data's."""
        if ends is None:
            return None
        low, high = ends
        if overlapping(self._cut[0], low, high):
            parts = curve_parts(low, high, self._cut[0], CURVE_POINTS)
            if not parts:
                return None
            space = "linspace"  # a broken x axis is linear
            self.emit(
                "# Sampled on each stretch of the broken axis"
                + (", from the data's ends." if from_data else ".")
            )
        else:  # only y is broken: x as on any axis
            parts = [(low, high, CURVE_POINTS)]
            if from_data:
                self.emit("# From the data's ends.")
        spans = [f"np.{space}({float(a)!r}, {float(b)!r}, {n})" for a, b, n in parts]
        if len(spans) == 1:
            self.emit(f"{xs} = {spans[0]}")
        else:
            self.call(f"{xs} = np.concatenate", f"[{', '.join(spans)}]")
        if joined:
            self.call(f"{xs} = np.union1d", xs, joined)
        # A line can cross a break only between two stretches, or in y.
        if len(parts) == 1 and not self._cut[1]:
            return curve
        values = self._beside(f"{xs}_y")
        self.emit(f"{values} = {curve}")
        cuts = self._cuts(xs, values)
        self.call(f"{xs} = np.insert", xs, cuts, "np.nan")
        self.call(f"{values} = np.insert", values, cuts, "np.nan")
        return values

    def _residuals(
        self, ax: str, residuals: ResidualPlot, common: dict[str, str]
    ) -> None:
        if residuals.zero_line:
            self.call(
                f"{ax}.axhline",
                "0.0",
                color=_str(residuals.zero_color),
                linewidth=_num(residuals.zero_linewidth),
                linestyle=_str(residuals.zero_linestyle),
                zorder="1",
            )
        fit = self.artists.get(residuals.target)
        if not isinstance(fit, FitCurve) or fit.id not in self.fits:
            self.emit(
                f"# {_describe(fit)} {self._why_not_drawn(fit)}, so there are no "
                "residuals to draw."
                if isinstance(fit, FitCurve)
                else "# The fit is not run yet, so there are no residuals to draw."
            )
            return
        function, popt = self.fits[fit.id]
        target = self.artists[fit.target]
        x, y = self.shown(target, "x"), self.shown(target, "y")
        kwargs = {}
        if yerr := self._yerr(target):
            kwargs["yerr"] = yerr
        masks = [
            mask
            for mask in (
                self.ranges.get(fit.id),
                self.kept.get(fit.target),
                self.used.get(fit.target),
            )
            if mask is not None
        ]
        if yerr and self._finite(fit) is not True:  # a point without an error
            masks.append(f"np.isfinite({yerr})")  # is not fitted
        if masks:  # only the fitted points
            mask = " & ".join(masks)
            x, y = f"{x}[{mask}]", f"{y}[{mask}]"
            if "yerr" in kwargs:
                kwargs["yerr"] = f"{kwargs['yerr']}[{mask}]"
        kwargs |= _some(color=residuals.color) | {
            "marker": _str(residuals.marker),
            "markersize": _num(residuals.markersize),
            "linestyle": _str(residuals.linestyle),
        }
        if residuals.linewidth is not None:
            kwargs["linewidth"] = _num(residuals.linewidth)
        left = f"{y} - {function}({x}, *{popt})"
        if self._cut != ([], []) and residuals.linestyle not in NO_LINE:
            x, left, kwargs = self._broken_residuals(fit, x, left, kwargs)
        self.call(f"{ax}.errorbar", x, left, **kwargs, **common)

    def _broken_residuals(
        self, fit: FitCurve, x: str, left: str, kwargs: dict[str, str]
    ) -> tuple[str, str, dict[str, str]]:
        """The residuals' columns with no line across a break."""
        shown = plot_data(self.artists[fit.target], self.data)
        self.emit("# No line across a break.")
        residual = self._free("residual")
        self.emit(f"{residual} = {left}")
        cuts = self._cuts(x, residual)
        new_x = self._apart(cuts, "line_x", x, shown.x)
        new_y = self._apart(cuts, "line_y", residual, shown.y)
        if "yerr" in kwargs:
            yerr = self._apart(cuts, "line_yerr", kwargs["yerr"], shown.yerr)
            kwargs = {**kwargs, "yerr": yerr}
        return new_x, new_y, kwargs

    def _legend(self, ax: str, legend: Legend, right: str | None = None) -> None:
        args = []
        if right is not None:
            self.emit(
                "# One legend for the plots of both y axes.",
                f"handles, labels = {ax}.get_legend_handles_labels()",
                f"right_handles, right_labels = {right}.get_legend_handles_labels()",
            )
            args = ["handles + right_handles", "labels + right_labels"]
        kwargs = {}
        if not legend.frame:
            kwargs["frameon"] = "False"
        if legend.ncols != 1:
            kwargs["ncols"] = str(legend.ncols)
        if legend.fontsize is not None:
            kwargs["fontsize"] = _num(legend.fontsize)
        if legend.position is not None:
            kwargs["loc"] = '"lower left"'
            kwargs["bbox_to_anchor"] = _value(tuple(legend.position))
        else:
            kwargs["loc"] = _str(legend.location)
        self.call(f"{ax}.legend", *args, **kwargs)


# --- helpers ---------------------------------------------------------------------


OVERLAPPING_ADEV = '''\
def overlapping_adev(phase, tau0, m):
    """sigma_y(tau) at tau = m * tau0 from phase in s, with the overlapping
    estimator of NIST SP 1065."""
    sigma = np.empty(m.size)
    for k, mk in enumerate(m):
        d = phase[2 * mk :] - 2 * phase[mk:-mk] + phase[: -2 * mk]
        sigma[k] = np.sqrt(np.sum(d**2) / (2 * (mk * tau0) ** 2 * d.size))
    return sigma'''
"""The function the script computes Allan deviations with; figscribe.allan
does the same, step by step."""


# What the script reads an HDF5 file with, as `io.hdf5file` does.
PROCESS_NAMES = {"savgol_filter", "uniform_filter1d"}
"""Names the script uses to smooth, taken only in a project that does."""

PEAK_NAMES = {"find_peaks", "offset_copy", "xp", "yp", "note", "raised"}
"""Names the script uses to mark peaks, taken only in a project that does."""

TIME_NAMES = {
    "mdates",
    "re",
    "date",
    "date_ticks",
    "iso_times",
    "sheet_times",
    "ZONE",
}
"""Names the script uses for dates, taken only in a project that has them."""

HDF5_NAMES = {"h5", "h5py", "io"}

# What the script reads a spreadsheet with, as `io.sheetfile` does.
SHEET_NAMES = {"CalamineWorkbook", "io", "rows_of_sheet", "sheet_column"}

ROWS_OF_SHEET = '''\
def rows_of_sheet(path, sheet, first):
    """The rows of data of a sheet, without empty ones, from row `first` on
    (0 is the sheet's row 1)."""
    book = CalamineWorkbook.from_filelike(io.BytesIO(path.read_bytes()))
    rows = book.get_sheet_by_name(sheet).to_python(skip_empty_area=False)
    return [row for row in rows[first:] if any(str(cell).strip() for cell in row)]'''

SHEET_COLUMN = '''\
def sheet_column(rows, column):
    """A column of those rows as numbers (0 is column A); empty cells are NaN."""
    cells = [str(row[column]).strip() for row in rows]
    return np.array([float(cell) if cell else np.nan for cell in cells])'''

SHEET_COLUMN_WITH_MARK = '''\
def sheet_column(rows, column, decimal="."):
    """A column of those rows as numbers (0 is column A); empty cells are NaN.
    `decimal` is the mark of numbers stored as text."""
    cells = [str(row[column]).strip().replace(decimal, ".") for row in rows]
    return np.array([float(cell) if cell else np.nan for cell in cells])'''

DECIMAL_COMMA = '''\
def decimal_comma(text):
    """The number with a decimal comma; in mathtext, the braces keep TeX from
    putting a space after it."""
    return text.replace(".", "{,}" if "$" in text else ",")'''

POWER_OF_TEN = '''\
def power_of_ten(value, decimals):
    """A tick number as 2.5×10³, in Matplotlib's mathtext."""
    if value == 0:
        return "0"
    mantissa, exponent = f"{value:.{decimals}e}".split("e")
    return rf"$\\mathdefault{{{mantissa}\\times10^{{{int(exponent)}}}}}$"'''

COMMA_FORMATTER = '''\
class CommaFormatter(ScalarFormatter):
    """Matplotlib's own tick numbers, with a decimal comma."""

    def __call__(self, x, pos=None):
        return decimal_comma(super().__call__(x, pos))

    def get_offset(self):
        return decimal_comma(super().get_offset())'''

COMMA_LOG_FORMATTER = '''\
class CommaLogFormatter(LogFormatterSciNotation):
    """Matplotlib's numbers on a log axis, with a decimal comma."""

    def __call__(self, x, pos=None):
        return decimal_comma(super().__call__(x, pos))'''
MINOR_LOG_NUMBERS = '''\
class MinorLogNumbers(LogFormatterSciNotation):
    """Numbers the minor ticks Matplotlib would number, as `major` writes them."""

    def __init__(self, major):
        super().__init__(labelOnlyBase=False)
        self.major = major

    def __call__(self, x, pos=None):
        return self.major(x, pos) if super().__call__(x, pos) else ""'''
"""What the script defines to write tick numbers; render.ticks does the same."""


BROKEN_AXES = '''\
# The widths of the gaps, the automatic ranges, the ticks and the stretches fits
# are sampled on are as figscribe drew them for this data. For other data,
# generate the script again.


def squeezed(breaks, width):
    """The two functions of a "function" scale that is linear, except that
    each (start, end) of `breaks` takes only `width` of the axis."""

    def forward(values):
        values = np.asarray(values, dtype=float)
        shown = values.copy()
        for start, end in breaks:
            part = np.clip((values - start) / (end - start), 0, 1)
            shown = shown - part * (end - start - width)
        return shown

    def inverse(shown):
        shown = np.asarray(shown, dtype=float)
        values = shown.copy()
        removed = 0.0
        for start, end in breaks:
            part = np.clip((shown - (start - removed)) / width, 0, 1)
            values = values + part * (end - start - width)
            removed += end - start - width
        return values

    return forward, inverse


def across_breaks(x, y, x_breaks=(), y_breaks=()):
    """Where the line from one point to the next would cross a break: the
    positions at which np.insert puts a NaN, so that none is drawn there."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    crossing = np.zeros(max(x.size - 1, 0), dtype=bool)
    for values, breaks in ((x, x_breaks), (y, y_breaks)):
        low = np.minimum(values[:-1], values[1:])
        high = np.maximum(values[:-1], values[1:])
        for start, end in breaks:
            crossing |= (high > start) & (low < end)
    return np.flatnonzero(crossing) + 1


def cut_out(ax, x_breaks=(), y_breaks=(), twin=None, frame=True):
    """Leave the breaks of `ax` blank, with slanted marks at their ends; `twin`
    is its right y axis, and without `frame` there are no top and right lines."""

    def hide_markers(axes, x_breaks, y_breaks):
        """A marker within a break would reach out of the gap: take it out."""

        def outside(points):
            inside = np.zeros(len(points), dtype=bool)
            for values, breaks in zip(points.T, (x_breaks, y_breaks)):
                for start, end in breaks:
                    inside |= (values > start) & (values < end)
            return np.where(inside[:, None], np.nan, points)

        for line in axes.lines:
            if line.get_marker() not in ("None", "none", "", " ", None):
                points = outside(line.get_xydata())
                line.set_data(points[:, 0], points[:, 1])
        for scatter in axes.collections:
            if isinstance(scatter, PathCollection):
                points = np.ma.filled(scatter.get_offsets().astype(float), np.nan)
                scatter.set_offsets(outside(points))

    def stretches(breaks, limits):
        low, high = sorted(limits)
        low, high = 2 * low - high, 2 * high - low  # well past the axes
        ends = [low, *np.clip(np.ravel(breaks), low, high), high]
        return list(zip(ends[::2], ends[1::2]))

    def visible(x_breaks, y_breaks, xs, ys):
        corners = (
            [(a, c), (b, c), (b, d), (a, d), (a, c)]
            for a, b in stretches(x_breaks, xs)
            for c, d in stretches(y_breaks, ys)
        )
        return Shape.make_compound_path(*(Shape(c, closed=True) for c in corners))

    xs, ys = ax.get_xlim(), ax.get_ylim()
    hide_markers(ax, x_breaks, y_breaks)
    if twin is not None:
        hide_markers(twin, x_breaks, [])
    shown = visible(x_breaks, y_breaks, xs, ys)
    for artist in [*ax.lines, *ax.collections, *ax.patches]:
        artist.set_clip_path(shown, ax.transData)
    for axis in (ax.xaxis, ax.yaxis):  # the minor grid lines too
        for tick in [*axis.get_major_ticks(), *axis.get_minor_ticks()]:
            tick.gridline.set_clip_path(shown, ax.transData)
    for each in [ax] if twin is None else [ax, twin]:
        for spine in each.spines.values():
            spine.set_clip_path(shown, ax.transData)
            spine.set_clip_on(True)
    if twin is not None:  # its y values are its own: only x cuts it
        along = visible(x_breaks, [], xs, (0.0, 1.0))
        for artist in [*twin.lines, *twin.collections, *twin.patches]:
            artist.set_clip_path(along, ax.get_xaxis_transform())
        twin.spines["right"].set_clip_path(along, ax.get_xaxis_transform())

    marks = {
        "linestyle": "none",
        "color": plt.rcParams["axes.edgecolor"],
        "markeredgewidth": plt.rcParams["axes.linewidth"],
        "markersize": 7,
        "clip_on": False,
        "scalex": False,
        "scaley": False,
    }
    ends = [e for e in np.ravel(x_breaks) if min(xs) < e < max(xs)]
    if ends:
        sides = [0, 1] if frame else [0]
        slant = [(-0.5, -1), (0.5, 1)]
        at = np.repeat(sides, len(ends))
        transform = ax.get_xaxis_transform()
        ax.plot(ends * len(sides), at, marker=slant, transform=transform, **marks)
    ends = [e for e in np.ravel(y_breaks) if min(ys) < e < max(ys)]
    if ends:
        sides = [0, 1] if frame and twin is None else [0]
        slant = [(-1, -0.5), (1, 0.5)]
        at = np.repeat(sides, len(ends))
        transform = ax.get_yaxis_transform()
        ax.plot(at, ends * len(sides), marker=slant, transform=transform, **marks)'''
"""What the script draws broken axes with; render.breaks does the same."""


def _common(artist, default_zorder: float) -> dict[str, str]:
    """The keywords every artist takes, where they differ from Matplotlib's."""
    kwargs = {}
    if artist.label is not None:
        kwargs["label"] = _str(artist.label)
    if not artist.visible:
        kwargs["visible"] = "False"
    if artist.zorder != default_zorder:
        kwargs["zorder"] = _num(artist.zorder)
    if artist.alpha != 1.0:
        kwargs["alpha"] = _num(artist.alpha)
    return kwargs


def _some(**values) -> dict[str, str]:
    """Only the given values that are set, as code."""
    return {k: _str(v) for k, v in values.items() if v is not None}


def _and(names: list[str]) -> str:
    """ "a, mu and sigma"."""
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _bounds(free: list[str], bounds) -> str | None:
    """curve_fit's bounds for the free parameters, or None if there are none."""
    pairs = [bounds.get(n, (None, None)) for n in free]
    if all(low is None and high is None for low, high in pairs):
        return None
    lows = ", ".join("-np.inf" if low is None else repr(float(low)) for low, _ in pairs)
    highs = ", ".join(
        "np.inf" if high is None else repr(float(high)) for _, high in pairs
    )
    return f"([{lows}], [{highs}])"


def _converted_fields(artist) -> list[tuple[str, Conversion | None, bool]]:
    """(field, conversion, whether it is an error) for each column of a plot
    that its conversions may change; errors are scaled, never shifted."""
    if isinstance(artist, LinePlot | ScatterPlot | ErrorbarPlot):
        return [
            ("x", artist.x_conversion, False),
            ("xerr", artist.x_conversion, True),
            ("y", artist.y_conversion, False),
            ("yerr", artist.y_conversion, True),
        ]
    if isinstance(artist, Histogram):
        return [("values", artist.x_conversion, False)]
    return []


def _unit_comment(conversion: Conversion, error: bool) -> str:
    unit, factor = conversion.unit, f"{conversion.factor:g}"
    if conversion.formula is not None:
        if error:
            return f"in {unit}" if unit else "scaled like the values"
        if conversion.from_start:
            return f"{unit} since the start" if unit else "counted from the start"
        return f"in {unit}" if unit else "by a formula"
    if conversion.from_start and not error:
        if unit:
            return f"{unit} since the start"
        return "counted from the start" + (
            f", scaled by {factor}" if conversion.factor != 1 else ""
        )
    return f"in {unit}" if unit else f"scaled by {factor}"


_TIME_TYPE = '"datetime64[us]"'
"""The dtype of a column of times, as the script writes it."""


def _date(number: float) -> str:
    """A place along a date axis, in days as the model holds it."""
    return f'np.datetime64("{date_text(number)}")'


def _hdf5_values(source: Hdf5Source, index: int, read: str) -> str:
    """The expression for a column of an HDF5 file: times or floats."""
    if index in source.time_columns:
        return f"iso_times({read})"
    return f"{read}.astype(float)"


ZONE_CONSTANT = (
    f'# A time zone at the end of a time, such as Z or +01:00.\nZONE = r"{ZONE}"'
)

SHEET_TIMES = '''\
def sheet_times(rows, column):
    """A column of dates as written; empty cells are missing times."""
    cells = [row[column] for row in rows]
    texts = [c.isoformat() if isinstance(c, date) else str(c).strip() for c in cells]
    return np.array([re.sub(ZONE, "", t) for t in texts], dtype="datetime64[us]")'''

ISO_TIMES = '''\
def iso_times(values):
    """ISO text, or datetime64, from the file as times; a time zone is not
    converted."""
    if values.dtype.kind == "M":
        return values.astype("datetime64[us]")
    texts = [re.sub(ZONE, "", value.decode().strip()) for value in values]
    return np.array(texts, dtype="datetime64[us]")'''


def _date_ticks_helper() -> str:
    """`date_ticks` of the script: `render.ticks.date_ticks`, written out."""
    lines = [
        "def date_ticks(axis, locator=None):",
        '    """Ticks of dates and times, as many as fit unless `locator` places',
        "    them, labelled with numbers only: month names depend on the system's",
        '    language."""',
        "    if locator is None:",
        "        space = axis.get_tick_space()",
        '        if axis.axis_name == "y":',
        "            count = max(4, space)",
        "        else:",
        "            count = max(3, space) if space <= 4 else max(5, 3 * space // 4)",
        "        locator = mdates.AutoDateLocator(minticks=2, maxticks=count)",
        *(
            f"        locator.intervald[mdates.{unit}] = {steps}"
            for unit, steps in DATE_STEPS.items()
        ),
        "        axis.set_major_locator(locator)",
        "    formatter = mdates.ConciseDateFormatter(",
        "        locator,",
        "        # Years, months, days, hours, minutes and seconds.",
    ]
    for name, formats in DATE_FORMATS.items():
        written = ", ".join(_str(f) for f in formats)
        one = f"        {name}=[{written}],"
        if len(one) <= WIDTH:
            lines.append(one)
        else:
            lines += [f"        {name}=["]
            lines += textwrap.wrap(
                written + ",",
                WIDTH,
                initial_indent=" " * 12,
                subsequent_indent=" " * 12,
                break_on_hyphens=False,
            )
            lines.append("        ],")
    lines += ["    )", "    axis.set_major_formatter(formatter)"]
    return "\n".join(lines)


def _describe(artist) -> str:
    if artist.label:
        return artist.label
    if isinstance(artist, FitCurve):
        if isinstance(artist.model, ExpressionFit):
            return "fit"
        return f"{artist.model.name} fit"
    return f"{artist.kind} plot"


def _str(text: str) -> str:
    """A string literal as a person would write it: double quotes, a raw
    string for LaTeX, and a line break as \\n."""
    if "\n" not in text:
        if "\\" in text and '"' not in text and not text.endswith("\\"):
            return f'r"{text}"'
        if '"' not in text and "\\" not in text:
            return f'"{text}"'
    if any(ord(c) < 32 for c in text.replace("\n", "")):
        return repr(text)  # other control characters, rare enough to look odd
    escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def _breaks_set(figure: Figure) -> bool:
    """Whether any axis of the figure is drawn broken."""
    return any(
        effective_breaks(figure, i, name)
        for i in range(len(figure.axes))
        for name in ("x", "y")
    )


def _nested(wrappers: list[str], core: str) -> str:
    """`core` inside the calls of `wrappers`, the first one outermost."""
    return "".join(f"{call}(" for call in wrappers) + core + ")" * len(wrappers)


def _num(value: float) -> str:
    value = float(value)
    return str(int(value)) if value.is_integer() and abs(value) < 1e15 else repr(value)


def _value(value) -> str:
    if isinstance(value, str):
        return _str(value)
    if isinstance(value, bool) or value is None:
        return repr(value)
    if isinstance(value, int | float):
        return _num(value)
    if isinstance(value, tuple):
        return "(" + ", ".join(_value(v) for v in value) + ")"
    return "[" + ", ".join(_value(v) for v in value) + "]"


def _span(start: int, count: int) -> str:
    return str(start) if count == 1 else f"{start}:{start + count}"


def _letter(index: int) -> str:
    return ascii_lowercase[index] if index < 26 else f"p{index + 1}"


def _slug(text: str) -> str:
    return re.sub(r"[^0-9a-zA-Z]+", "_", text).strip("_").lower()


def _stem(path: str) -> str:
    """A data file's name as the start of the names of its variables."""
    name = _slug(Path(path).stem) or "data"
    if name[0].isdigit():
        name = f"data_{name}"
    if keyword.iskeyword(name):
        name = f"{name}_data"
    return name


def _identifier(text: str) -> str:
    name = re.sub(r"\W+", "_", text).strip("_") or "col"
    if name[0].isdigit():
        name = f"col{name}"
    if keyword.iskeyword(name):
        name += "_"
    return name


def _index(source: DataSource, column: str | int) -> int:
    return source.columns.index(column) if isinstance(column, str) else column


def _relative(path: Path, script_dir: Path) -> str:
    # The script finds its folder with resolve(), which follows links, so the
    # path is worked out from there: from the folder as it is named, a script
    # in a linked folder (macOS: /var is /private/var) misses its data.
    try:
        # The file keeps its own name: a file that is itself a link stays one.
        data = os.path.join(os.path.realpath(path.parent), path.name)
        return Path(os.path.relpath(data, os.path.realpath(script_dir))).as_posix()
    except ValueError:  # another drive on Windows
        return str(path)


def _utf8_flavour(path: Path) -> str | None:
    """How a UTF-8 file is to be read: "utf-8-sig" with a byte order mark,
    "utf-8" with other than ASCII, None for plain ASCII (or no file), which
    every encoding reads. Without encoding=, NumPy takes the system's: cp1252
    on Windows, which cannot decode every UTF-8 byte."""
    try:
        with open(path, "rb") as file:
            if file.read(3) == b"\xef\xbb\xbf":
                return "utf-8-sig"
            file.seek(0)
            while chunk := file.read(1 << 20):
                if not chunk.isascii():
                    return "utf-8"
    except OSError:
        pass
    return None
