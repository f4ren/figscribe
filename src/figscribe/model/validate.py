"""Cross-object checks that per-object validation cannot express.

Pydantic validates one object at a time, so it cannot know whether a
`ColumnRef` names a source that exists or whether an `Axes` fits in its grid.
These checks live here, outside the model classes, to keep the model dumb.
`loads()` deliberately does not call them, so that a project file with a dangling
reference can still be opened and repaired; callers run them after loading and
before rendering. They return a list of issues rather than raising, so the GUI
can show all of them at once.

A conflict within one source, such as a decimal separator that is also the
delimiter, is reported here too rather than refused by pydantic, for the same
reason: the file stays loadable.
"""

from __future__ import annotations

from collections.abc import Callable, Sized
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from figscribe.model.artists import (
    AllanDeviationPlot,
    ArtistBase,
    ColorMesh,
    ErrorbarPlot,
    FitCurve,
    FunctionPlot,
    Histogram,
    ImagePlot,
    LinePlot,
    ReferenceLine,
    ResidualPlot,
    ScatterPlot,
    ShadedSpan,
)
from figscribe.model.axes import Axes
from figscribe.model.breaks import breaks_blocked, line_breaks, own_breaks
from figscribe.model.data import ArrayRef, ColumnRef, CsvSource, DataSource, Hdf5Source
from figscribe.model.figure import Figure
from figscribe.model.project import Project
from figscribe.model.sharing import sharing_group, typed_limits, typed_ticks
from figscribe.model.styles import style_problems
from figscribe.model.timeaxes import (
    SINCE_START,
    IsTime,
    as_dates,
    date_axis,
    is_day,
    marked_places,
    not_on_dates,
    peaks_on_dates,
    time_columns_of,
    unshowable,
)
from figscribe.times import date_text

FITTABLE = (LinePlot, ScatterPlot, ErrorbarPlot)
"""Plots of points with x and y columns: those whose rows can be left out."""

FIT_TARGETS = (*FITTABLE, AllanDeviationPlot)
"""Artist types a FitCurve can target: the plots of points, and the Allan
deviation, whose points are derived (decision 0064)."""


@dataclass(frozen=True)
class ReferenceIssue:
    """One problem found in a project. Not part of the file format."""

    location: str
    """Dotted path to the offending field, e.g. "figures[0].axes[1].artists[0].x"."""
    object_id: str | None
    """Id of the nearest identified object, so the GUI can select it."""
    message: str

    def __str__(self) -> str:
        return f"{self.location}: {self.message}"


def validate_references(
    project: Project, data: Callable[[ColumnRef], Sized] | None = None
) -> list[ReferenceIssue]:
    """Return every cross-object problem in `project`, empty list if sound.

    With `data`, the columns of each plot are also checked for equal length.
    """
    issues: list[ReferenceIssue] = unbreakable(project)
    source_ids = {s.id for s in project.sources}
    sources = {s.id: s for s in project.sources}

    _check_unique_ids(project, issues)
    is_time = time_columns_of(project)

    for si, source in enumerate(project.sources):
        if isinstance(source, CsvSource) and source.decimal == source.delimiter:
            issues.append(
                ReferenceIssue(
                    f"sources[{si}].decimal",
                    source.id,
                    f"decimal separator {source.decimal!r} is also the delimiter",
                )
            )

    for fi, figure in enumerate(project.figures):
        fpath = f"figures[{fi}]"
        _check_grid(figure, fpath, issues)
        _check_breaks(figure, fpath, issues)
        for field, why in style_problems(figure):
            issues.append(ReferenceIssue(f"{fpath}.{field}", figure.id, why))

        fit_ids = {
            a.id
            for axes in figure.axes
            for a in axes.artists
            if isinstance(a, FitCurve)
        }

        for ai, axes in enumerate(figure.axes):
            apath = f"{fpath}.axes[{ai}]"
            _check_axis_ticks(figure, ai, apath, issues)
            _check_minor_grid(axes, apath, issues)
            _check_date_axes(figure, ai, apath, is_time, issues)
            _check_unshowable(figure, ai, apath, is_time, issues)
            _check_ranges(figure, ai, apath, data, is_time, issues)
            _check_far_marks(figure, ai, apath, data, is_time, issues)

            artists_by_id = {a.id: a for a in axes.artists}
            for field, why in style_problems(axes):
                issues.append(ReferenceIssue(f"{apath}.{field}", axes.id, why))

            for ti, artist in enumerate(axes.artists):
                tpath = f"{apath}.artists[{ti}]"
                for field, why in style_problems(artist):
                    issues.append(ReferenceIssue(f"{tpath}.{field}", artist.id, why))

                if artist.axis == "right" and axes.y_right is None:
                    issues.append(
                        ReferenceIssue(
                            tpath,
                            artist.id,
                            "draws against the right y-axis, "
                            "but the axes has no y_right",
                        )
                    )

                dates_why = not_on_dates(figure, ai, artist, is_time)
                if dates_why is not None:
                    why = f"is not drawn: {dates_why}"
                    issues.append(ReferenceIssue(tpath, artist.id, why))
                # The checks of what the data gives are for what is drawn.
                drawn = None if dates_why else data
                if drawn is not None:
                    for why in _in_a_break(figure, ai, artist, drawn):
                        issues.append(ReferenceIssue(tpath, artist.id, why))
                why = None if dates_why else _off_the_log_scale(artist, axes)
                if why is not None:
                    issues.append(ReferenceIssue(tpath, artist.id, why))
                if getattr(artist, "band", None) and artist.yerr is None:
                    issues.append(
                        ReferenceIssue(
                            f"{tpath}.band",
                            artist.id,
                            "has an error band but no y errors to shade",
                        )
                    )

                if drawn is not None:
                    why = _text_where_numbers_are_plotted(artist, drawn)
                    if why is not None:
                        issues.append(ReferenceIssue(tpath, artist.id, why))
                if dates_why is None and peaks_on_dates(figure, ai, artist, is_time):
                    why = f"there are no peaks over dates; {SINCE_START}"
                    issues.append(ReferenceIssue(tpath, artist.id, why))
                if drawn is not None and isinstance(artist, FitCurve | ResidualPlot):
                    # Fits and residuals of what cannot be computed.
                    from figscribe.process import not_computable

                    why = not_computable(figure, drawn).get(artist.id)
                    if why is not None:
                        why = f"is not drawn: {why}"
                        issues.append(ReferenceIssue(tpath, artist.id, why))
                if drawn is not None and isinstance(artist, FITTABLE):
                    # Imported here: the data package imports the model.
                    from figscribe.process import cannot_compute

                    why = cannot_compute(artist, drawn)
                    if why is not None:
                        why = f"is not drawn: {why}"
                        issues.append(ReferenceIssue(tpath, artist.id, why))
                if drawn is not None and isinstance(artist, FIT_TARGETS):
                    why = _unequal_or_unreadable(artist, drawn)
                    if why is not None:
                        issues.append(ReferenceIssue(tpath, artist.id, why))
                if drawn is not None:
                    for why in _not_drawn(artist, axes, drawn):
                        issues.append(ReferenceIssue(tpath, artist.id, why))
                    if isinstance(artist, FitCurve):
                        if artist.drawn_result() is None:
                            why = (
                                "is not fitted, so no curve is drawn; try Fit "
                                "again with the current data, in its panel"
                                if artist.result is None
                                else "did not converge, so no curve is drawn; give "
                                "it other start values, in Change the fit"
                            )
                            issues.append(ReferenceIssue(tpath, artist.id, why))
                        why = _nothing_to_fit(artist, artists_by_id, drawn)
                        if why is not None:
                            issues.append(ReferenceIssue(tpath, artist.id, why))

                if isinstance(artist, FunctionPlot):
                    for field, why in _function_problems(figure, ai, artist, drawn):
                        where = f"{tpath}.{field}"
                        issues.append(ReferenceIssue(where, artist.id, why))
                if isinstance(artist, FitCurve):
                    for field, why in _curve_problems(
                        figure, ai, artist, artists_by_id, drawn
                    ):
                        where = f"{tpath}.{field}"
                        issues.append(ReferenceIssue(where, artist.id, why))

                for field, ref in data_refs(artist):
                    if ref not in source_ids:
                        issues.append(
                            ReferenceIssue(
                                f"{tpath}.{field}",
                                artist.id,
                                f"references unknown data source {ref!r}",
                            )
                        )
                for field, column in column_refs(artist):
                    source = sources.get(column.source)
                    if source is not None and _lacks(source, column):
                        issues.append(
                            ReferenceIssue(
                                f"{tpath}.{field}",
                                artist.id,
                                f"uses the column {column.column!r}, which "
                                f"{Path(source.path).name} does not have",
                            )
                        )

                if isinstance(artist, FitCurve):
                    target = artists_by_id.get(artist.target)
                    if target is None:
                        issues.append(
                            ReferenceIssue(
                                f"{tpath}.target",
                                artist.id,
                                f"fits artist {artist.target!r}, "
                                "which is not in this axes",
                            )
                        )
                    elif (
                        artist.fit_range is not None
                        and isinstance(target, FITTABLE)  # an Allan range is in time,
                        and target.x_range is not None  # the fit range in τ
                        and not (
                            target.x_range[0] <= artist.fit_range[0]
                            and artist.fit_range[1] <= target.x_range[1]
                        )
                    ):
                        dates = as_dates(target, "x", is_time)
                        low, high, plot_low, plot_high = (
                            date_text(end) if dates else f"{end:g}"
                            for end in (*artist.fit_range, *target.x_range)
                        )
                        issues.append(
                            ReferenceIssue(
                                f"{tpath}.fit_range",
                                artist.id,
                                f"the fit range {low} to {high} reaches beyond "
                                f"the plot's range {plot_low} to {plot_high}; only "
                                "the points within both are fitted",
                            )
                        )
                    elif not isinstance(target, FIT_TARGETS):
                        issues.append(
                            ReferenceIssue(
                                f"{tpath}.target",
                                artist.id,
                                f"fits artist {artist.target!r}, which is not a data "
                                f"artist but a {target.kind!r}",
                            )
                        )
                    _check_fit_parameters(artist, tpath, issues)

                if isinstance(artist, FitCurve):
                    target = artists_by_id.get(artist.target)
                    if getattr(target, "smoothing", None) is not None:
                        why = (
                            "fits smoothed data: neighbouring points are no longer "
                            "independent, so its uncertainties and χ²ᵣ say nothing"
                        )
                        issues.append(ReferenceIssue(tpath, artist.id, why))

                if isinstance(artist, ResidualPlot) and artist.target not in fit_ids:
                    issues.append(
                        ReferenceIssue(
                            f"{tpath}.target",
                            artist.id,
                            f"references {artist.target!r}, "
                            "which is not a fit in this figure",
                        )
                    )

                if isinstance(artist, Histogram) and isinstance(artist.bins, list):
                    edges = artist.bins
                    if len(edges) < 2:
                        issues.append(
                            ReferenceIssue(
                                f"{tpath}.bins",
                                artist.id,
                                "explicit bin edges need at least two values",
                            )
                        )
                    elif any(b <= a for a, b in pairwise(edges)):
                        issues.append(
                            ReferenceIssue(
                                f"{tpath}.bins",
                                artist.id,
                                "bin edges must increase strictly",
                            )
                        )

    return issues


def missing_columns(project: Project) -> list[tuple[ArtistBase, str, ColumnRef]]:
    """(plot, field, reference) for every column a plot uses by name that its
    data file does not have, e.g. after the file changed."""
    sources = {s.id: s for s in project.sources}
    return [
        (artist, field, column)
        for figure in project.figures
        for axes in figure.axes
        for artist in axes.artists
        for field, column in column_refs(artist)
        if column.source in sources and _lacks(sources[column.source], column)
    ]


def column_refs(artist: ArtistBase) -> list[tuple[str, ColumnRef]]:
    return [
        (name, value)
        for name in type(artist).model_fields
        if isinstance(value := getattr(artist, name), ColumnRef)
    ]


def _lacks(source: DataSource, column: ColumnRef) -> bool:
    """Whether `column` names a column the source's file does not have; files
    without column names are addressed by number and not checked here. Two
    dimensions of an HDF5 file have none, so every name is missing there."""
    if not isinstance(column.column, str):
        return False
    if isinstance(source, Hdf5Source) and source.holds == "image":
        return True
    return bool(source.columns) and column.column not in source.columns


def unequal_columns(
    artist: LinePlot | ScatterPlot | ErrorbarPlot | AllanDeviationPlot,
    data: Callable[[ColumnRef], Sized],
) -> str | None:
    """Why the columns of a plot cannot be drawn together: the first that has
    another number of values than x, or than the values of an Allan deviation.
    None if they all match."""
    fields = ("x", "y", "xerr", "yerr")
    if isinstance(artist, AllanDeviationPlot):
        fields = ("values", "time")
    (first, base), *others = [
        (name, ref)
        for name in fields
        if (ref := getattr(artist, name, None)) is not None
    ]
    count = len(data(base))
    for name, ref in others:
        if (other := len(data(ref))) != count:
            return (
                f"{name} ({ref.column}) has {other} values, "
                f"{first} ({base.column}) has {count}"
            )
    return None


def file_refs(artist) -> list[ColumnRef | ArrayRef]:
    """Every column and whole table the artist reads."""
    return [
        value
        for name in type(artist).model_fields
        if isinstance(value := getattr(artist, name), ColumnRef | ArrayRef)
    ]


def _text_where_numbers_are_plotted(artist, data) -> str | None:
    """Why a cell the artist plots is no number; None if all are."""
    # Imported here: the data package imports the model.
    from figscribe.io.errors import CellError, DataError

    for ref in file_refs(artist):
        try:
            data(ref)
        except CellError as exc:
            return str(exc)
        except DataError:
            continue  # a missing column or file is told elsewhere
    return None


def _unequal_or_unreadable(artist, data) -> str | None:
    # Imported here: the data package imports the model.
    from figscribe.io.errors import DataError

    try:
        return unequal_columns(artist, data)
    except DataError:
        return None  # a file that cannot be read is shown above the preview


def axis_values(figure: Figure, index: int, field: str, data, functions=True):
    """What is drawn against the `field` axis ("x" or "y") of the panel
    `index` and of those sharing it, in data units: where points, a histogram's
    values, reference lines and curves with ends of their own lie.
    Approximate: the ends of error bars, curves along the data and shaded
    ranges are not counted."""
    import numpy as np

    from figscribe.allan import allan_points
    from figscribe.convert import convert, plot_data

    found = []
    upright = "vertical" if field == "x" else "horizontal"
    for i in sharing_group(figure, index, field):
        x_limits = typed_limits(figure, i, "x")
        for artist in figure.axes[i].artists:
            if field == "y" and artist.axis == "right":
                continue
            try:
                if isinstance(artist, FITTABLE):
                    found.append(getattr(plot_data(artist, data), field))
                elif isinstance(artist, AllanDeviationPlot):
                    points = allan_points(artist, data)
                    if points is not None:
                        found.append(points["xy".index(field)])
                elif isinstance(artist, Histogram) and field == "x":
                    found.append(convert(data(artist.values), artist.x_conversion))
                elif isinstance(artist, ReferenceLine):
                    if artist.orientation == upright:
                        found.append([artist.at])
                elif isinstance(artist, FitCurve):
                    found.append(_curve_values(artist, field, x_limits))
                elif isinstance(artist, FunctionPlot) and functions:
                    found.append(_function_values(figure, i, artist, field, data))
            except Exception:  # a plot that cannot be drawn counts for nothing
                continue
    if not found:
        return np.array([])
    return np.concatenate([np.asarray(v, dtype=float).ravel() for v in found])


def _curve_values(fit: FitCurve, field: str, x_limits):
    """Samples of a fitted curve whose ends the user gave, which may reach
    beyond the data; none of one that lies along them."""
    import numpy as np

    from figscribe.fit import evaluate

    ends = fit.given_ends(x_limits)
    if ends is None or fit.drawn_result() is None:
        return []
    xs = np.linspace(*ends, 100)
    return xs if field == "x" else evaluate(fit.model, fit.result.parameters, xs)


def _function_values(figure: Figure, index: int, artist, field: str, data):
    """Samples of a function, where it scales the axis: none beside data, whose
    limits it does not move."""
    import numpy as np

    from figscribe.function import evaluator, sets_limits, x_span

    f = evaluator(artist)
    if f is None:
        return []
    own = "x" if field == "x" else "y"
    if sets_limits(figure, index, artist) not in (own, "both"):
        return []
    span = x_span(figure, index, artist, data)
    if span is None:
        return []
    xs = np.linspace(*span, 100)
    return xs if field == "x" else f(xs)


def _function_problems(figure: Figure, index: int, artist, data) -> list:
    """(field, why) for a function that draws nothing, or not all of itself."""
    from figscribe.function import log_x, problem, x_span
    from figscribe.render.breaks import curve_parts, overlapping

    if (why := problem(artist)) is not None:
        return [("expression", why)]
    span = x_span(figure, index, artist, data)
    if span is None:
        if data is None:
            return []
        why = (
            "has no x range to be drawn over; type one for the function, or "
            "limits for the x axis"
        )
        return [("curve_range", why)]
    low, high = span
    if low <= 0 and log_x(figure, index):
        why = f"starts at {low:g}, which a logarithmic axis cannot show"
        return [("curve_range", why)]
    breaks = line_breaks(figure, index, "x")
    if overlapping(breaks, low, high) and not curve_parts(low, high, breaks, 2):
        return [("curve_range", "lies within a break, so it is not drawn")]
    return []


def _curve_problems(
    figure: Figure, index: int, fit: FitCurve, artists: dict, data
) -> list[tuple[str, str]]:
    """(field, why) for the ends given to a fitted curve."""
    import numpy as np

    from figscribe.convert import plot_data
    from figscribe.fit import FitError
    from figscribe.io.errors import DataError

    found = []
    x_limits = typed_limits(figure, index, "x")
    if fit.curve_to_limits and x_limits is None:
        found.append(
            (
                "curve_to_limits",
                "draws its curve to the axis limits, but the x axis has no range "
                "typed; type one in the axis",
            )
        )
    ends = fit.given_ends(x_limits)
    if ends is None:
        return found
    to_limits = fit.curve_to_limits and x_limits is not None
    field = "curve_to_limits" if to_limits else "curve_range"
    low, high = ends
    if figure.axes[index].x.scale == "log" and low <= 0:
        found.append(
            (
                field,
                f"its curve starts at {low:g}, which a logarithmic axis cannot show",
            )
        )
    target = artists.get(fit.target)
    if data is None or not isinstance(target, FIT_TARGETS):
        return found
    try:
        shown = plot_data(target, data)
        x = np.asarray(shown.x, dtype=float)
        x = x[np.isfinite(x) & shown.used]  # the data, fitted or not
    except (DataError, FitError, KeyError, ValueError, IndexError):
        return found  # said elsewhere
    if not x.size:
        return found
    leaves = low < x.min() or high > x.max()
    if leaves and fit.mark_extrapolated and fit.looks_alike_beyond():
        found.append(
            (
                "extrapolated_linestyle",
                "its curve reaches beyond the data and looks the same there, so "
                "the two cannot be told apart; give the part beyond another line "
                "style, color or width",
            )
        )
    if not to_limits and (high < x.min() or low > x.max()):
        found.append(
            (
                field,
                f"draws its curve from {low:g} to {high:g}, away from the data "
                f"(x from {x.min():g} to {x.max():g})",
            )
        )
    return found


def _shown_breaks(figure: Figure, index: int, field: str, data):
    """The breaks the axis is drawn with. With an automatic range, an axis
    whose data all lie within one break is drawn whole."""
    import numpy as np

    breaks = line_breaks(figure, index, field)
    group = [figure.axes[i] for i in sharing_group(figure, index, field)]
    if not breaks or any(getattr(axes, field).limits for axes in group):
        return breaks
    if any(  # their extent along the axis is not among the values
        isinstance(a, ColorMesh) or (field == "y" and isinstance(a, Histogram))
        for axes in group
        for a in axes.artists
    ):
        return breaks
    values = axis_values(figure, index, field, data)
    values = values[np.isfinite(values)]
    if values.size and any(a <= values.min() and values.max() <= b for a, b in breaks):
        return []
    return breaks


def _in_a_break(figure: Figure, index: int, artist, data) -> list[str]:
    """What of the plot or reference line falls into a break, where nothing is
    shown."""
    import numpy as np

    from figscribe.convert import plot_data

    x_breaks = _shown_breaks(figure, index, "x", data)
    # The breaks of the y axis are the left one's.
    y_breaks = []
    if artist.axis != "right":
        y_breaks = _shown_breaks(figure, index, "y", data)
    if not (x_breaks or y_breaks):
        return []
    if isinstance(artist, ReferenceLine):
        breaks = x_breaks if artist.orientation == "vertical" else y_breaks
        hidden = any(a < artist.at < b for a, b in breaks)
        return ["lies in a break and is not shown"] if hidden else []
    if not isinstance(artist, (*FITTABLE, AllanDeviationPlot)):
        return []
    try:
        if isinstance(artist, AllanDeviationPlot):
            from figscribe.allan import allan_points

            points = allan_points(artist, data)
            if points is None:  # a series with gaps is not drawn at all
                return []
            x, y = points[0], points[1]
        else:
            shown = plot_data(artist, data)
            x, y = shown.x, shown.y
    except Exception:  # what is wrong with the data is said elsewhere
        return []
    x, y = np.asarray(x, float), np.asarray(y, float)
    hidden = np.zeros(x.shape, dtype=bool)
    for values, breaks in ((x, x_breaks), (y, y_breaks)):
        for start, end in breaks:
            hidden |= (values > start) & (values < end)
    count = int(hidden.sum())
    if not count:
        return []
    if count == 1:
        return ["1 point lies in a break and is not shown"]
    return [f"{count} points lie in a break and are not shown"]


def _off_the_log_scale(artist, axes: Axes) -> str | None:
    """Why a reference line or shaded range cannot be seen on its log axis."""
    if not isinstance(artist, ReferenceLine | ShadedSpan):
        return None
    if artist.orientation == "vertical":
        spec = axes.x
    else:
        right = artist.axis == "right" and axes.y_right is not None
        spec = axes.y_right if right else axes.y
    if spec.scale != "log":
        return None
    if isinstance(artist, ReferenceLine):
        where = f"is at {artist.at:g}" if artist.at <= 0 else None
    else:
        low = min(artist.start, artist.end)
        where = f"starts at {low:g}" if low <= 0 else None
    return f"{where}, which a log scale does not show" if where else None


def _not_drawn(artist, axes: Axes, data) -> list[str]:
    """What of the artist's data cannot be seen: a column without a finite
    value, or values at or below zero on a log axis or color scale; as the plot
    shows them, after its units."""
    # Imported here: the data package imports the model, and NumPy is only
    # needed once there is data.
    import numpy as np

    from figscribe.convert import convert
    from figscribe.io.errors import DataError

    right = getattr(artist, "axis", "left") == "right" and axes.y_right is not None
    y_scale = (axes.y_right if right else axes.y).scale
    shown: list[tuple[str, object, str]] = []  # (name, reference, scale)
    conversions = {
        "x": getattr(artist, "x_conversion", None),
        "y": getattr(artist, "y_conversion", None),
        "values": getattr(artist, "x_conversion", None),
    }
    if isinstance(artist, FITTABLE):
        shown = [("x", artist.x, axes.x.scale), ("y", artist.y, y_scale)]
    elif isinstance(artist, Histogram):
        shown = [("values", artist.values, axes.x.scale)]
    elif isinstance(artist, ImagePlot | ColorMesh):
        reference = artist.data if isinstance(artist, ImagePlot) else artist.c
        shown = [("values", reference, artist.norm)]
    found = []
    if isinstance(artist, AllanDeviationPlot):
        return _allan_not_drawn(artist, data)
    if isinstance(artist, (*FITTABLE, Histogram)) and artist.x_range is not None:
        found += _nothing_in_range(artist, data)
    if isinstance(artist, FITTABLE) and artist.left_out:
        try:
            count = len(data(artist.x))
        except DataError:
            return []
        for row in artist.left_out:
            if row >= count:
                found.append(
                    f"row {row + 1} is left out, but the data has {count} rows"
                )
                break
    computed = None
    if isinstance(artist, FITTABLE):
        from figscribe.convert import plot_data
        from figscribe.process import processes

        if processes(artist):
            try:
                computed = plot_data(artist, data).y
            except (DataError, ValueError):
                return found  # told as what cannot be computed
    for name, reference, scale in shown:
        try:
            values = np.asarray(data(reference)).ravel()
        except DataError:
            return []  # a file that cannot be read is shown above the preview
        what = (
            f"{name} ({reference.column})" if isinstance(reference, ColumnRef) else name
        )
        values = convert(values, conversions[name])
        if name == "y" and computed is not None:
            values = computed
        finite = values[np.isfinite(values)]
        if values.size and not finite.size:
            found.append(f"{what} has no values to draw")
        elif scale == "log" and (below := int(np.count_nonzero(finite <= 0))):
            found.append(
                f"{below} of {values.size} values of {what} are zero or below, "
                "which a log scale does not show"
            )
    return found


def data_refs(artist: ArtistBase) -> list[tuple[str, str]]:
    """Return (field name, source id) for every data reference on `artist`.

    Walks the declared fields instead of listing them per artist type, so that a
    newly added artist cannot slip past this check.
    """
    refs: list[tuple[str, str]] = []
    for name in type(artist).model_fields:
        value = getattr(artist, name)
        if isinstance(value, (ColumnRef, ArrayRef)):
            refs.append((name, value.source))
    return refs


def _nothing_to_fit(fit: FitCurve, artists: dict, data) -> str | None:
    """A fit that was run, but has no point left to run on, draws nothing."""
    from figscribe.convert import plot_data
    from figscribe.fit import FitError, fitted_points
    from figscribe.io.errors import DataError

    target = artists.get(fit.target)
    if fit.drawn_result() is None or not isinstance(target, FIT_TARGETS):
        return None
    try:
        shown = plot_data(target, data)
        if fitted_points(shown, getattr(target, "left_out", ()), fit.fit_range).any():
            return None
    except (DataError, FitError, KeyError, ValueError):
        return None  # said elsewhere: unreadable data, a row that is not there
    return (
        "no point is left to fit, because of the ranges, the rows left out or "
        "values that are not finite, so the fit is not drawn"
    )


def _nothing_in_range(artist, data) -> list[str]:
    """A range that keeps no row draws nothing."""
    from figscribe.convert import convert, within
    from figscribe.io.errors import DataError

    try:
        if isinstance(artist, Histogram):
            values = convert(data(artist.values), artist.x_conversion)
            what = "value"
        else:
            values = convert(data(artist.x), artist.x_conversion)
            what = "row"
    except DataError:
        return []
    if values.size and not within(values, artist.x_range).any():
        column = artist.values if isinstance(artist, Histogram) else artist.x
        dates = artist.x_conversion is None and data(column).dtype.kind == "M"
        low, high = (date_text(end) if dates else f"{end:g}" for end in artist.x_range)
        return [f"no {what} lies within the range {low} to {high}, so none is drawn"]
    return []


def _allan_not_drawn(artist: AllanDeviationPlot, data) -> list[str]:
    """A series with gaps is not drawn; one too short has nothing to show."""
    import numpy as np

    from figscribe.allan import samples
    from figscribe.io.errors import DataError

    # A formula set on the conversion alone gets past the plot's own check.
    ignored = []
    if artist.x_conversion is not None and artist.x_conversion.formula is not None:
        from figscribe.convert import linear

        if linear(artist.x_conversion)[1] != 0:
            ignored = [
                "τ is a duration: the formula adds or subtracts a number, which is "
                "not used (decision 0047)"
            ]
    try:
        values, _ = samples(artist, data)
    except DataError:
        return ignored  # the preview says why
    if artist.x_range is not None and not values.size:
        low, high = artist.x_range
        return [
            *ignored,
            f"no sample lies within the range {low:g} to {high:g} after the "
            "first, so nothing is drawn",
        ]
    what = f"values ({artist.values.column})"
    gaps = int(np.count_nonzero(~np.isfinite(values)))
    if gaps:
        return [
            *ignored,
            f"{what} has {gaps} of {values.size} entries that are not numbers; an "
            "Allan deviation needs an unbroken series, so it is not drawn",
        ]
    points = values.size + (1 if artist.data_type == "frequency" else 0)
    if points < 3:
        return [
            *ignored,
            f"{what} has {values.size} values, too few for an Allan deviation "
            f"({3 - points + values.size} at the least)",
        ]
    return ignored


def _check_date_axes(
    figure: Figure,
    index: int,
    path: str,
    is_time: IsTime,
    issues: list[ReferenceIssue],
) -> None:
    """Settings that mean nothing on an axis of dates."""
    axes = figure.axes[index]
    for field, name in (("x", "x"), ("y", "y"), ("y_right", "right y")):
        spec = getattr(axes, field)
        if spec is None or not date_axis(figure, index, field, is_time):
            continue
        shows = f"the {name} axis shows dates, which"
        for setting, why in (
            ("scale" if spec.scale != "linear" else None, "have no logarithmic scale"),
            ("breaks" if spec.breaks else None, "cannot have breaks yet"),
        ):
            if setting is not None:
                issues.append(
                    ReferenceIssue(
                        f"{path}.{field}.{setting}", axes.id, f"{shows} {why}"
                    )
                )


def _check_unshowable(
    figure: Figure,
    index: int,
    path: str,
    is_time: IsTime,
    issues: list[ReferenceIssue],
) -> None:
    for obj, field, what in unshowable(figure, index, is_time):
        if field is not None and field[1] == "limits":
            if not date_axis(figure, index, field[0], is_time):
                continue  # told with the other ranges
        if field is None:
            why = (
                "is not drawn: its place is no date, perhaps typed for numbers; "
                "set it again"
            )
        else:
            kind = "no date" if date_axis(figure, index, field[0], is_time) else None
            kind = kind or "at or below zero, which a log scale does not show"
            why = f"{what} {'is' if field[1] == 'limits' else 'are'} {kind}"
        issues.append(ReferenceIssue(path, obj.id, why))


def _check_ranges(
    figure: Figure,
    index: int,
    path: str,
    data,
    is_time: IsTime,
    issues: list[ReferenceIssue],
) -> None:
    """A typed range with all the data on one side of it, such as one left from
    another version of the file, shows none of them."""
    axes = figure.axes[index]
    for field, name in (("x", "x"), ("y", "y"), ("y_right", "right y")):
        spec = getattr(axes, field)
        if spec is None or spec.limits is None:
            continue
        low, high = sorted(spec.limits)
        log = any(
            getattr(figure.axes[i], field).scale == "log"
            for i in sharing_group(figure, index, field)
        )
        if date_axis(figure, index, field, is_time) and not (
            is_day(low) and is_day(high)
        ):
            continue  # told as no date
        if log and low <= 0 and not date_axis(figure, index, field, is_time):
            why = (
                f"the typed {name} range reaches zero or below, which a log scale "
                "does not show"
            )
            issues.append(ReferenceIssue(f"{path}.{field}.limits", axes.id, why))
            continue
        if data is None:
            continue
        values = _plotted(figure, index, field, data, is_time)
        if not values or not (max(values)[1] < low or min(values)[0] > high):
            continue
        dates = date_axis(figure, index, field, is_time)
        ends = (date_text(end) if dates else f"{end:g}" for end in (low, high))
        why = f"the typed {name} range {' to '.join(ends)} shows none of the data"
        issues.append(ReferenceIssue(f"{path}.{field}.limits", axes.id, why))


FAR_DAYS = 3650.0
"""How far from the data, in days, a mark on a date axis has to be, and ten
times their span, to be taken for a number typed for another axis."""


def _check_far_marks(
    figure: Figure,
    index: int,
    path: str,
    data,
    is_time: IsTime,
    issues: list[ReferenceIssue],
) -> None:
    """A number such as 12 is a date too, in January 1970: a mark left from a
    numeric axis stretches a date axis over decades."""
    if data is None:
        return
    axes = figure.axes[index]
    for artist in axes.artists:
        if not artist.visible:
            continue
        for value, field in marked_places(axes, artist):
            if not date_axis(figure, index, field, is_time) or not is_day(value):
                continue
            plotted = _plotted(figure, index, field, data, is_time)
            if not plotted:
                continue
            low, high = plotted[0]
            if max(low - value, value - high) > max(FAR_DAYS, 10 * (high - low)):
                why = (
                    "lies years away from the data, perhaps typed for numbers; "
                    "set it again"
                )
                issues.append(ReferenceIssue(path, artist.id, why))
                break


def _plotted(
    figure: Figure, index: int, field: str, data, is_time: IsTime
) -> list[tuple[float, float]]:
    """(lowest, highest) of what each plot of data draws against the axis, its
    panel's or one sharing it."""
    # Imported here: the data package imports the model.
    import numpy as np

    from figscribe.convert import convert, plot_data, within

    name = "x" if field == "x" else "y"
    found = []
    for i in sharing_group(figure, index, field):
        axes = figure.axes[i]
        for artist in axes.artists:
            right = artist.axis == "right" and axes.y_right is not None
            if name == "y" and right != (field == "y_right"):
                continue
            if not artist.visible or not_on_dates(figure, i, artist, is_time):
                continue
            try:
                if isinstance(artist, Histogram) and name == "x":
                    values = convert(data(artist.values), artist.x_conversion)
                    values = values[within(values, artist.x_range)]
                elif isinstance(artist, FIT_TARGETS):
                    shown = plot_data(artist, data)
                    values = getattr(shown, name)[shown.used]
                else:
                    continue
            except Exception:  # a file changed or gone, among others
                continue  # what cannot be read or computed is told elsewhere
            values = np.asarray(values, dtype=float)
            values = values[np.isfinite(values)]
            if values.size:
                found.append((float(values.min()), float(values.max())))
    if not found:
        return []
    return [(min(a for a, _ in found), max(b for _, b in found))]


def _check_unique_ids(project: Project, issues: list[ReferenceIssue]) -> None:
    seen: dict[str, str] = {}
    for si, source in enumerate(project.sources):
        _see(seen, source.id, f"sources[{si}]", issues)
    for fi, figure in enumerate(project.figures):
        _see(seen, figure.id, f"figures[{fi}]", issues)
        for ai, axes in enumerate(figure.axes):
            _see(seen, axes.id, f"figures[{fi}].axes[{ai}]", issues)
            for ti, artist in enumerate(axes.artists):
                _see(
                    seen,
                    artist.id,
                    f"figures[{fi}].axes[{ai}].artists[{ti}]",
                    issues,
                )


def _see(
    seen: dict[str, str],
    oid: str,
    location: str,
    issues: list[ReferenceIssue],
) -> None:
    if oid in seen:
        issues.append(
            ReferenceIssue(location, oid, f"duplicate id, already used by {seen[oid]}")
        )
    else:
        seen[oid] = location


def _check_fit_parameters(
    fit: FitCurve, path: str, issues: list[ReferenceIssue]
) -> None:
    """Fixed and bounded parameters must be the model's."""
    if not fit.fixed and not fit.parameter_bounds:
        return
    # Imported here: the fit package needs SciPy, which reading a model must not.
    from figscribe.fit import FitError, parameter_names

    try:
        names = parameter_names(fit.model)
    except (FitError, ValueError):
        return  # an expression that does not compile is reported when fitted
    for name in fit.fixed:
        if name not in names:
            issues.append(
                ReferenceIssue(
                    f"{path}.fixed",
                    fit.id,
                    f"holds {name!r} fixed, which the model does not have",
                )
            )
    for name in fit.parameter_bounds:
        if name not in names:
            issues.append(
                ReferenceIssue(
                    f"{path}.parameter_bounds",
                    fit.id,
                    f"bounds {name!r}, which the model does not have",
                )
            )


def _check_grid(figure: Figure, path: str, issues: list[ReferenceIssue]) -> None:
    layout = figure.layout

    for name, ratios, expected in (
        ("width_ratios", layout.width_ratios, layout.cols),
        ("height_ratios", layout.height_ratios, layout.rows),
    ):
        if ratios is not None and len(ratios) != expected:
            issues.append(
                ReferenceIssue(
                    f"{path}.layout.{name}",
                    figure.id,
                    f"has {len(ratios)} values, but the grid has {expected}",
                )
            )

    in_grid = {a.id for a in figure.axes if a.inset is None}
    for ai, axes in enumerate(figure.axes):
        if axes.inset is not None and axes.inset.parent not in in_grid:
            issues.append(
                ReferenceIssue(
                    f"{path}.axes[{ai}].inset.parent",
                    axes.id,
                    f"sits in {axes.inset.parent!r}, which is not a panel "
                    "in this figure's grid",
                )
            )
    _check_spans(figure, path, issues)


def unbreakable(project: Project) -> list[ReferenceIssue]:
    """Breaks set on axes that cannot be broken, which are drawn whole."""
    issues: list[ReferenceIssue] = []
    for fi, figure in enumerate(project.figures):
        for ai, axes in enumerate(figure.axes):
            for field in ("x", "y", "y_right"):
                spec = getattr(axes, field)
                # Where panels share the axis, each break blocked is named at
                # the panel that has it.
                if spec is None or not spec.breaks:
                    continue
                if (why := breaks_blocked(figure, ai, field)) is not None:
                    path = f"figures[{fi}].axes[{ai}].{field}.breaks"
                    issues.append(ReferenceIssue(path, axes.id, why))
    return issues


def _check_breaks(figure: Figure, path: str, issues: list[ReferenceIssue]) -> None:
    """Panels sharing an axis that are given different breaks: one set is
    drawn for all."""
    said = set()
    for ai, axes in enumerate(figure.axes):
        for field in ("x", "y"):
            found = own_breaks(figure, ai, field)
            group = (field, tuple(sharing_group(figure, ai, field)))
            if group in said or all(b == found[0] for b in found):
                continue
            said.add(group)
            issues.append(
                ReferenceIssue(
                    f"{path}.axes[{ai}].{field}.breaks",
                    axes.id,
                    f"panels sharing the {field} axis have different breaks; "
                    "those of the first are drawn",
                )
            )


def outside_the_grid(project: Project) -> list[ReferenceIssue]:
    """Panels that reach beyond their figure's grid, which cannot be drawn."""
    issues: list[ReferenceIssue] = []
    for fi, figure in enumerate(project.figures):
        _check_spans(figure, f"figures[{fi}]", issues)
    return issues


def _check_spans(figure: Figure, path: str, issues: list[ReferenceIssue]) -> None:
    layout = figure.layout
    for ai, axes in enumerate(figure.axes):
        if axes.inset is not None:
            continue  # an inset is placed by its bounds
        if axes.row + axes.rowspan > layout.rows:
            issues.append(
                ReferenceIssue(
                    f"{path}.axes[{ai}]",
                    axes.id,
                    f"spans rows {axes.row}-{axes.row + axes.rowspan - 1}, "
                    f"but the grid has {layout.rows}",
                )
            )
        if axes.col + axes.colspan > layout.cols:
            issues.append(
                ReferenceIssue(
                    f"{path}.axes[{ai}]",
                    axes.id,
                    f"spans columns {axes.col}-{axes.col + axes.colspan - 1}, "
                    f"but the grid has {layout.cols}",
                )
            )


def _check_minor_grid(axes: Axes, path: str, issues: list[ReferenceIssue]) -> None:
    """Grid lines only at minor ticks, on axes that have none, draw nothing."""
    if not axes.grid or axes.grid_which != "minor":
        return
    names = ("x", "y") if axes.grid_axis == "both" else (axes.grid_axis,)
    if not any(getattr(axes, name).minor_ticks for name in names):
        which = "the axes have" if len(names) == 2 else f"the {names[0]} axis has"
        issues.append(
            ReferenceIssue(
                f"{path}.grid_which",
                axes.id,
                f"draws grid lines at minor ticks, but {which} none; switch "
                "them on in the axis or draw the lines at the numbered ticks",
            )
        )


def _check_axis_ticks(
    figure: Figure, index: int, path: str, issues: list[ReferenceIssue]
) -> None:
    # Imported here: the renderer imports the model, and listing the assistant
    # tools must not load Matplotlib.
    from figscribe.render.ticks import as_drawn, counted_interval, too_many_ticks

    axes = figure.axes[index]
    for name in ("x", "y", "y_right"):
        spec = getattr(axes, name)
        if spec is None:
            continue
        # An automatic range depends on the data, which is not known here; the
        # renderer falls back to automatic ticks in either case.
        if spec.limits is not None:
            counted = as_drawn(figure, index, name, spec)
            interval = counted_interval(counted, spec.limits)
            typed = typed_ticks(figure, index, name)
            problem = too_many_ticks(spec, interval, spec.limits, typed)
            if problem is not None:
                field, message = problem
                issues.append(
                    ReferenceIssue(f"{path}.{name}.{field}", axes.id, message)
                )
        if spec.tick_labels is None:
            continue
        if spec.ticks is None:
            issues.append(
                ReferenceIssue(
                    f"{path}.{name}.tick_labels",
                    axes.id,
                    "tick labels given without tick positions",
                )
            )
        elif len(spec.tick_labels) != len(spec.ticks):
            issues.append(
                ReferenceIssue(
                    f"{path}.{name}.tick_labels",
                    axes.id,
                    f"has {len(spec.tick_labels)} labels for {len(spec.ticks)} ticks",
                )
            )
