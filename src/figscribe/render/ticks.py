"""Tick decisions shared by the renderer and the code generator.

Both ask these functions what to do, so the preview and the generated script
cannot drift apart; the script gets the answers written out as plain
Matplotlib calls.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Literal

from matplotlib import dates as mdates
from matplotlib.dates import AutoDateLocator, ConciseDateFormatter
from matplotlib.ticker import (
    AutoLocator,
    FuncFormatter,
    LogFormatterSciNotation,
    ScalarFormatter,
)

from figscribe.model import Axes, AxisSpec, Figure
from figscribe.model.breaks import line_breaks
from figscribe.render.breaks import pieces

MAX_MAJOR_TICKS = 50
"""Per axis. On a 175 mm double-column axis that is one every 3.5 mm, closer
than any tick numbers fit; each tick costs about 3 ms per redraw."""

MAX_MINOR_TICKS = 250
"""Per axis. On 175 mm that is one every 0.7 mm; denser ticks merge into a grey
band. Each costs about 1.4 ms per redraw."""

PREFIXES = {"p": -12, "n": -9, "µ": -6, "m": -3, "k": 3, "M": 6, "G": 9, "T": 12}
"""SI prefixes and their powers of ten."""


TICK_PARAMS = {
    "tick_direction": "direction",
    "tick_width": "major.width",
    "tick_length": "major.size",
    "minor_tick_width": "minor.width",
    "minor_tick_length": "minor.size",
}
"""Figure fields that set the same rcParam of both axes, "xtick." and "ytick."."""


def tick_style(figure: Figure) -> dict[str, object]:
    """The rcParams for the figure's frame and ticks; empty for Matplotlib's own."""
    style: dict[str, object] = {}
    if figure.frame_width is not None:
        style["axes.linewidth"] = figure.frame_width
    for field, param in TICK_PARAMS.items():
        if (value := getattr(figure, field)) is not None:
            style[f"xtick.{param}"] = value
            style[f"ytick.{param}"] = value
    if figure.open_frame:
        style["axes.spines.top"] = False
        style["axes.spines.right"] = False
        style["xtick.top"] = False
        style["ytick.right"] = False
    elif figure.ticks_all_sides:
        style["xtick.top"] = True
        style["ytick.right"] = True
    return style


def grid_calls(axes: Axes) -> list[dict[str, object]]:
    """The keywords of each `grid()` call of a panel, in order; none while its
    grid is off. "which" is left out for Matplotlib's own, the major ticks.
    A "linewidth" of None stands for half of the style's grid lines, which
    only the style knows."""
    if not axes.grid:
        return []
    major = {
        "color": axes.grid_color,
        "linewidth": axes.grid_linewidth,
        "linestyle": axes.grid_linestyle,
    }
    own = {
        "color": axes.grid_minor_color,
        "linewidth": axes.grid_minor_linewidth,
        "linestyle": axes.grid_minor_linestyle,
    }

    def given(which: str | None, style: dict, *always: str) -> dict[str, object]:
        kept = {k: v for k, v in style.items() if v is not None or k in always}
        return ({"which": which} if which else {}) | kept

    if axes.grid_which == "major":
        return [given(None, major)]
    minor = {key: major[key] if own[key] is None else own[key] for key in major}
    if axes.grid_which == "minor":
        return [given("minor", minor)]
    if own["linewidth"] is None and major["linewidth"] is not None:
        minor["linewidth"] = major["linewidth"] / 2
    elif own["linewidth"] is None:
        minor["linewidth"] = None
    return [given("major", major), given("minor", minor, "linewidth")]


def reversed_axis(spec: AxisSpec) -> bool:
    """Whether the axis runs backwards: by its flag, or by a range given highest
    end first. The panel's box, the renderer and the script all ask this."""
    return spec.inverted or (
        spec.limits is not None and spec.limits[0] > spec.limits[1]
    )


def scaling(spec: AxisSpec) -> tuple[str, str] | None:
    """Whether figscribe writes the numbers of the axis itself, and the factor
    between the tick value and the number shown, as the script writes it:
    ("/", "1e3") for kHz, ("*", "1e3") for mV, ("*", "1") for a number format
    of its own and for plain numbers on a stepped log axis; None when
    Matplotlib's own labels stay."""
    if spec.tick_labels is not None:
        return None
    if spec.prefix is not None:
        power = PREFIXES[spec.prefix]
        return ("/", f"1e{power}") if power > 0 else ("*", f"1e{-power}")
    if spec.number_format != "auto":
        return ("*", "1")
    if spec.scale == "log" and spec.major_step is not None and spec.ticks is None:
        # Matplotlib would write 1350 as 1.35×10³ on a log axis.
        return ("*", "1")
    return None


def shown(value: float, how: tuple[str, str]) -> str:
    """A tick value as the axis shows it; the script's formatter does the same."""
    return f"{_scaled(value, how):g}"


def _scaled(value: float, how: tuple[str, str]) -> float:
    op, factor = how
    return value / float(factor) if op == "/" else value * float(factor)


def tick_text(value: float, spec: AxisSpec, comma: bool) -> str:
    """The number at one tick of an axis whose numbers figscribe writes itself;
    the script's formatter does the same."""
    if (zero := zero_below(spec)) is not None and abs(value) < zero:
        value = 0.0
    number = _scaled(value, scaling(spec))
    if spec.number_format == "scientific":
        text = power_of_ten(number, spec.decimals)
    else:
        if spec.number_format == "fixed":
            # + 0 turns the -0.0 of rounding -0.001 into 0.0. Python's "z"
            # format would need 3.11, which the script must not.
            plain = f"{round(number, spec.decimals) + 0:.{spec.decimals}f}"
        else:
            plain = f"{number:g}"
        text = FuncFormatter.fix_minus(plain)  # "−", not "-"
    return decimal_comma(text) if comma else text


def power_of_ten(value: float, decimals: int) -> str:
    """A tick number as 2.5×10³, in Matplotlib's mathtext."""
    if value == 0:
        return "0"
    mantissa, exponent = f"{value:.{decimals}e}".split("e")
    return rf"$\mathdefault{{{mantissa}\times10^{{{int(exponent)}}}}}$"


def decimal_comma(text: str) -> str:
    """The number with a decimal comma; in mathtext, the braces keep TeX from
    putting a space after it."""
    return text.replace(".", "{,}" if "$" in text else ",")


class CommaFormatter(ScalarFormatter):
    """Matplotlib's own tick numbers, with a decimal comma."""

    def __call__(self, x, pos=None):
        return decimal_comma(super().__call__(x, pos))

    def get_offset(self):
        return decimal_comma(super().get_offset())


class CommaLogFormatter(LogFormatterSciNotation):
    """Matplotlib's numbers on a log axis, with a decimal comma."""

    def __call__(self, x, pos=None):
        return decimal_comma(super().__call__(x, pos))


def comma_formatter(
    spec: AxisSpec, comma: bool, shared: Sequence[AxisSpec] = ()
) -> Literal["linear", "log"] | None:
    """Which of the two formatters above gives the axis its decimal comma; None
    without the comma, for typed tick labels, and where figscribe writes the
    numbers itself.

    `shared` holds the settings of the other panels' axes that are one with this
    one: labels or numbers of their own there are not to be replaced.
    """
    if not comma or any(
        s.tick_labels is not None or scaling(s) is not None for s in (spec, *shared)
    ):
        return None
    return "linear" if spec.scale == "linear" else "log"


def zero_below(spec: AxisSpec) -> float | None:
    """Tick values smaller than this are the tick at zero; None where nothing
    has to be done. Ticks every `major_step` can put it at 1e-17, which
    Matplotlib's own labels hide and a formatter of ours would print; fixed
    decimals round it away.

    A millionth of the step is far above that noise, and far below the step of
    a panel that shares the axis and sets a finer one.
    """
    if spec.number_format == "fixed" or spec.scale == "log":
        return None
    if spec.ticks is not None or spec.major_step is None:
        return None
    return float(f"{spec.major_step * 1e-6:.3g}")  # as the script writes it


def minor_numbers(spec: AxisSpec) -> Literal["silent", "ours"] | None:
    """What becomes of the numbers Matplotlib puts at minor ticks, on a log
    axis spanning less than a decade, where figscribe writes the numbers.

    With major ticks set by the user, they go ("silent"). Without, such an axis
    may have no major tick at all, so the same minor ticks are numbered our way
    ("ours"). None: there is nothing to do.
    """
    if spec.scale != "log" or scaling(spec) is None:
        return None
    if spec.ticks is not None or spec.major_step is not None:
        return "silent"
    return "ours" if spec.minor_ticks else None


class MinorLogNumbers(LogFormatterSciNotation):
    """Numbers the minor ticks Matplotlib would number, as `major` writes them."""

    def __init__(self, major):
        super().__init__(labelOnlyBase=False)
        self.major = major

    def __call__(self, x, pos=None):
        return self.major(x, pos) if super().__call__(x, pos) else ""


Minor = tuple[Literal["off", "on", "parts", "step"], float | int | None]


def minor_ticks(spec: AxisSpec) -> Minor:
    """How the minor ticks are made.

    "parts": AutoMinorLocator(n), on linear axes; "step": MultipleLocator at
    a fixed distance, on a log axis with a fixed major step, where
    AutoMinorLocator refuses to work; "on" leaves them to Matplotlib (also on
    a log axis without a major step); "off" hides them.
    """
    if not spec.minor_ticks:
        return ("off", None)
    if spec.minor_divisions is None:
        return ("on", None)
    if spec.scale != "log":
        return ("parts", spec.minor_divisions)
    if spec.major_step is not None and spec.ticks is None:
        return ("step", spec.major_step / spec.minor_divisions)
    return ("on", None)


def as_drawn(figure: Figure, index: int, field: str, spec: AxisSpec) -> AxisSpec:
    """`spec` with the breaks its axis is drawn with, which may be set on a
    panel sharing it: what `counted_interval` counts the ticks with."""
    if field == "y_right":
        return spec
    return spec.model_copy(update={"breaks": line_breaks(figure, index, field)})


def counted_interval(
    spec: AxisSpec, interval: tuple[float, float]
) -> tuple[float, float]:
    """The interval ticks are counted over: on a broken axis only as long as
    what the breaks leave of it."""
    if not spec.breaks:
        return interval
    low, high = sorted(interval)
    visible = sum(b - a for a, b in pieces(spec.breaks, low, high))
    # Breaks that leave nothing of the range: the axis is drawn whole.
    return (low, low + visible) if visible else (low, high)


def too_many_ticks(
    spec: AxisSpec,
    interval: tuple[float, float],
    named: tuple[float, float] | None = None,
    typed: list[float] | None = None,
) -> tuple[str, str] | None:
    """The field to blame and why, if the axis's own tick step or divisions
    would place more ticks within `interval` than can be drawn; None if not.

    Matplotlib only warns about such counts and then spends minutes drawing
    them. Ticks it places on its own are never this many, so only what the
    model sets is counted, and only ticks inside the range, as the user sees.
    `named` is the range the message names, where it is not `interval`;
    `typed` the ticks of the axis, which a panel sharing it may have set.
    """
    low, high = sorted(interval)
    how = scaling(spec) or ("*", "1")
    # On a broken axis the ticks are counted over less than the range shown.
    first, last = sorted(named or interval)
    span = f"from {shown(first, how)} to {shown(last, how)}"
    if spec.ticks is None and spec.major_step is not None:
        count = _multiples(low, high, spec.major_step)
        if count > MAX_MAJOR_TICKS:
            return (
                "major_step",
                f"major ticks every {shown(spec.major_step, how)} {span} would be "
                f"{_number(count)} major ticks; at most {MAX_MAJOR_TICKS} can be drawn",
            )
    ticks = _ticks_of(spec, typed)
    if _follow_typed_ticks(spec, ticks):
        # Matplotlib's own minor ticks, four or five to the distance of the
        # first two typed ticks, however far the range reaches beyond them.
        major = abs(ticks[1] - ticks[0])
        count = (high - low) / major * 4 if major > 0 else 0.0
        if count > MAX_MINOR_TICKS:
            return (
                "minor_ticks",
                f"minor ticks between ticks {shown(major, how)} apart {span} would "
                f"be {_number(count)} minor ticks; at most {MAX_MINOR_TICKS} can be "
                "drawn",
            )
        return None
    if spec.minor_divisions is None or minor_ticks(spec)[0] not in ("parts", "step"):
        return None
    if spec.ticks is None and spec.major_step is not None:
        major = spec.major_step
    elif ticks is not None and len(ticks) >= 2:
        major = abs(ticks[1] - ticks[0])  # what AutoMinorLocator uses
    elif spec.scale == "linear":
        auto = AutoLocator().tick_values(low, high)
        major = auto[1] - auto[0]
    else:
        return None
    parts = spec.minor_divisions
    count = (high - low) / major * (parts - 1) if major > 0 else 0.0
    if count > MAX_MINOR_TICKS:
        return (
            "minor_divisions",
            f"{parts - 1} minor ticks between major ones {span} would be "
            f"{_number(count)} minor ticks; at most {MAX_MINOR_TICKS} can be drawn",
        )
    return None


def _ticks_of(spec: AxisSpec, typed: list[float] | None) -> list[float] | None:
    """The typed ticks the axis of `spec` has; a major step set there takes
    the place of a partner's."""
    if spec.ticks is None and spec.major_step is not None:
        return None
    return spec.ticks if typed is None else typed


def _follow_typed_ticks(spec: AxisSpec, ticks: list[float] | None) -> bool:
    """Whether Matplotlib places minor ticks by the typed major ones."""
    return (
        spec.minor_ticks
        and spec.minor_divisions is None
        and spec.scale == "linear"
        and ticks is not None
        and len(ticks) >= 2
    )


def _multiples(low: float, high: float, step: float) -> float:
    """How many whole multiples of `step` lie within low..high."""
    if not (high - low) / step < 1e15:  # floor and ceil fail on inf
        return math.inf
    # The tolerance keeps 0.3 / 0.1 = 2.9999999999999996 a whole step.
    return math.floor(high / step + 1e-9) - math.ceil(low / step - 1e-9) + 1


def _number(count: float) -> str:
    return f"{count:.0f}" if math.isfinite(count) else "countless"


def ticks_that_fit(
    spec: AxisSpec,
    interval: tuple[float, float],
    typed: list[float] | None = None,
) -> AxisSpec:
    """`spec` without the tick step or divisions that would give too many
    ticks within `interval`; Matplotlib then places those ticks itself."""
    while (problem := too_many_ticks(spec, interval, typed=typed)) is not None:
        off = False if problem[0] == "minor_ticks" else None
        spec = spec.model_copy(update={problem[0]: off})
    return spec


DATE_FORMATS = {
    # Numbers only (decision 0082): month names would follow the system's
    # language in the window, but not in a script. By level: years, months,
    # days, hours, minutes, seconds.
    "formats": ["%Y", "%Y-%m", "%m-%d", "%H:%M", "%H:%M", "%S.%f"],
    "zero_formats": ["", "%Y", "%m-%d", "%m-%d", "%H:%M", "%H:%M"],
    "offset_formats": [
        "",
        "%Y",
        "%Y-%m",
        "%Y-%m-%d",
        "%Y-%m-%d",
        "%Y-%m-%d %H:%M",
    ],
}
"""How a date axis labels its ticks, as ConciseDateFormatter takes it."""


DATE_STEPS = {
    "MONTHLY": [1, 2, 3, 4, 6, 12],
    "HOURLY": [1, 2, 3, 4, 6, 12, 24],
    "MINUTELY": [1, 2, 5, 10, 15, 30, 60],
    "SECONDLY": [1, 2, 5, 10, 15, 30, 60],
}
"""The steps between date ticks. Matplotlib's own lack the longest ones, which a
narrow axis needs (it then warns), and jump from every minute to every fifth."""


def date_label_count(space: int, name: str) -> int:
    """How many date labels at most fit an axis with room for `space` numbers
    (Matplotlib's get_tick_space): a date is wider than a number."""
    if name == "y":
        return max(4, space)  # side by side they are one line high
    if space <= 4:
        return max(3, space)
    return max(5, 3 * space // 4)


def date_ticks(axis, spec: AxisSpec) -> None:
    """The ticks of a date axis and their numbers; typed ticks and labels
    stay. The script does the same."""
    if spec.ticks is None:
        count = date_label_count(axis.get_tick_space(), axis.axis_name)
        locator = AutoDateLocator(minticks=2, maxticks=count)
        for unit, steps in DATE_STEPS.items():
            locator.intervald[getattr(mdates, unit)] = steps
        axis.set_major_locator(locator)
    if spec.tick_labels is None:
        locator = axis.get_major_locator()
        axis.set_major_formatter(ConciseDateFormatter(locator, **DATE_FORMATS))
