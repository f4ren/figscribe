"""Try the frozen program the way a person would, before an installer is made
from it (decision 0066).

    python packaging/smoke.py [PROJECT]

Run after `make_installer.py`, with the Python that has figscribe installed: it
runs the script the frozen program writes. Four things are tried: it says its
version, it keeps its list of fonts from one start to the next, it writes a script
from a bundled example that a normal Python runs and
that draws the figure (and, for a spreadsheet, an HDF5 file and a column of dates,
one that the frozen program had to read the data for), it asks GitHub for the
latest release over a secure connection, and its window starts (here without a
screen) and stays up.
The licenses of what is inside have to be in the program's folder and beside the
installer's contents too.
"""

from __future__ import annotations

import os
import platform
import plistlib
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from make_installer import FROZEN, OUT, frozen_program, version

REPO = Path(__file__).resolve().parents[1]
EXAMPLE = REPO / "examples" / "beam-profile" / "beam.figscribe"
SHEET_EXAMPLE = REPO / "examples" / "pendulum" / "pendulum.figscribe"
"""Its data is a spreadsheet, which a compiled library of its own reads."""
WINDOW_SECONDS = 15


def fail(message: str) -> int:
    print(f"FAILED: {message}", file=sys.stderr)
    return 1


def license_problem(system: str) -> str | None:
    """What is wrong with the license files of the frozen program, if anything:
    they are in its folder (put there before macOS signs the app) and where the
    installer of the system keeps them."""
    wrapper = {
        "Darwin": OUT / "dmg",
        "Windows": FROZEN / "figscribe",
        "Linux": OUT / "figscribe.AppDir" / "usr" / "share" / "doc" / "figscribe",
    }[system]
    inside = [p.parent for p in FROZEN.rglob("THIRD-PARTY-NOTICES.txt")]
    if not any(folder.name == "licenses" for folder in inside):
        return f"no licenses folder in {FROZEN}"
    for folder in [*inside, wrapper]:
        notices = folder / "THIRD-PARTY-NOTICES.txt"
        if not notices.is_file() or not (folder / "LICENSE.txt").is_file():
            return f"the license files are missing in {folder}"
        text = notices.read_text(encoding="utf-8")
        for word in (
            "PySide6",
            "GNU LESSER GENERAL PUBLIC LICENSE",
            "numpy",
            "matplotlib",
            "crates.io/crates/calamine/",  # the Rust code in the readers
            "HDF5 (Hierarchical Data Format 5)",
            *(("libglib2.0-0",) if system == "Linux" else ()),
        ):
            if word not in text:
                return f"{notices} does not mention {word}"
    return None


def unwanted_library() -> str | None:
    """A library that must not be collected from the build machine: those under a
    copyleft license that are in no wheel of Pillow's (see notices.PARTS), and
    GNU readline, which is under the GPL."""
    words = ("imagequant", "fribidi", "libreadline", "libhistory", "readline.cpython")
    for path in FROZEN.rglob("*"):
        if any(word in path.name.lower() for word in words):
            if path.suffix.lower() not in (".py", ".pyc", ".pyi"):
                return f"{path} must not be in the installer"
    return None


def document_type_problem(system: str) -> str | None:
    """The macOS app has to say it opens `.figscribe` files, or Finder does not
    hand them to it."""
    if system != "Darwin":
        return None
    plist = FROZEN / "figscribe.app" / "Contents" / "Info.plist"
    with plist.open("rb") as file:
        types = plistlib.load(file).get("CFBundleDocumentTypes", [])
    if not any("figscribe" in t.get("CFBundleTypeExtensions", []) for t in types):
        return f"{plist} does not list .figscribe as a document type"
    return None


def hdf5_project(folder: Path) -> Path:
    """A figure of an HDF5 file whose script cannot be written without reading
    it: a broken axis is drawn to place its ticks. Drawing it computes the
    baseline, the smoothing, the normalising and the peaks in the program."""
    import h5py
    import numpy as np

    from figscribe.io.hdf5file import hdf5_source
    from figscribe.model import (
        Axes,
        AxisSpec,
        Baseline,
        ColumnRef,
        Figure,
        LinePlot,
        Peaks,
        Project,
        Smoothing,
        dumps,
    )

    data = folder / "run.h5"
    t = np.concatenate([np.linspace(0, 1, 50), np.linspace(9, 10, 50)])
    U = 0.1 * t + np.exp(-(((t - 0.5) / 0.1) ** 2)) + np.exp(-(((t - 9.5) / 0.1) ** 2))
    with h5py.File(data, "w") as file:
        file.create_dataset("run/t", data=t, compression="gzip")
        file.create_dataset("run/U", data=U, compression="lzf")
    source = hdf5_source(data, folder)
    line = LinePlot(
        x=ColumnRef(source=source.id, column="t"),
        y=ColumnRef(source=source.id, column="U"),
        baseline=Baseline(),
        smoothing=Smoothing(),
        normalize="max",
        peaks=Peaks(),
    )
    panel = Axes(x=AxisSpec(breaks=[(2.0, 8.0)]), artists=[line])
    project = folder / "run.figscribe"
    figure = Figure(axes=[panel])
    project.write_text(dumps(Project(sources=[source], figures=[figure])), "utf-8")
    return project


def dates_project(folder: Path) -> Path:
    """A figure over dates, with a broken y axis so that the program has to read
    the dates and draw them to write the script."""
    from figscribe.io.csvfile import csv_source
    from figscribe.model import (
        Axes,
        AxisSpec,
        ColumnRef,
        Figure,
        LinePlot,
        Project,
        Smoothing,
        dumps,
    )

    data = folder / "log.csv"
    rows = [
        f"2026-11-01 {hour:02d}:00,{hour % 3 + (100 if hour > 11 else 0)}"
        for hour in range(24)
    ]
    data.write_text("\n".join(["time,T", *rows]) + "\n", "utf-8")
    source = csv_source(data, folder)
    line = LinePlot(
        x=ColumnRef(source=source.id, column="time"),
        y=ColumnRef(source=source.id, column="T"),
        smoothing=Smoothing(method="moving", window=3),
    )
    panel = Axes(y=AxisSpec(breaks=[(10.0, 90.0)]), artists=[line])
    project = folder / "log.figscribe"
    figure = Figure(axes=[panel])
    project.write_text(dumps(Project(sources=[source], figures=[figure])), "utf-8")
    return project


def data_script_problem(
    program: Path, project: Path, words: tuple[str, ...], env: dict[str, str]
) -> str | None:
    """What is wrong with the script the frozen program writes for `project`:
    it has to hold every one of `words`, and a normal Python has to run it."""
    script = project.with_suffix(".py")
    made = subprocess.run(
        [program, "script", project, "-o", script],
        capture_output=True,
        text=True,
        env=env,
        timeout=300,
    )
    if made.returncode or not script.exists():
        return f"no script for {project.name}: {made.stdout} {made.stderr}"
    text = script.read_text("utf-8")
    missing = [word for word in words if word not in text]
    if missing:
        return f"the script for {project.name} has no {missing}: {made.stderr}"
    ran = subprocess.run(
        [sys.executable, script],
        cwd=project.parent,
        capture_output=True,
        text=True,
        env={**env, "MPLBACKEND": "Agg"},
        timeout=300,
    )
    if ran.returncode:
        return f"the script for {project.name} did not run: {ran.stderr}"
    return None


def font_list_problem(
    program: Path, project: Path, home: Path, env: dict[str, str]
) -> str | None:
    """The program has to keep Matplotlib's list of fonts: making it takes
    seconds at every start (decision 0085). Tried with a home folder of its own,
    where `project` is drawn twice."""
    env = {
        **env,
        "HOME": str(home),
        "USERPROFILE": str(home),
        "LOCALAPPDATA": str(home / "local"),
        "XDG_CACHE_HOME": str(home / "xdg"),
    }
    written = []
    for _ in range(2):
        made = subprocess.run(
            [program, "script", project, "-o", project.with_suffix(".again.py")],
            capture_output=True,
            text=True,
            env=env,
            timeout=300,
        )
        if made.returncode:
            return f"no script for {project.name}: {made.stdout} {made.stderr}"
        lists = list(home.rglob("figscribe/**/fontlist-*.json"))
        if len(lists) != 1:
            return f"no list of fonts is kept in {home}: {lists} {made.stderr}"
        written.append(lists[0].stat().st_mtime_ns)
    if written[0] != written[1]:
        return "the second start made the list of fonts again"
    return None


def main(argv: list[str]) -> int:
    system = platform.system()
    example = Path(argv[0]) if argv else EXAMPLE
    program = frozen_program(system, console=True)
    window = frozen_program(system, console=False)
    if not program.exists():
        return fail(f"{program} was not made")
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}

    said = subprocess.run(
        [program, "--version"], capture_output=True, text=True, env=env
    )
    if said.stdout.strip() != f"figscribe {version()}":
        return fail(f"--version said {said.stdout!r} {said.stderr!r}")
    print("version ok", flush=True)

    problem = license_problem(system)
    if problem:
        return fail(problem)
    print("licenses ok", flush=True)

    problem = unwanted_library()
    if problem:
        return fail(problem)

    problem = document_type_problem(system)
    if problem:
        return fail(problem)

    # Resolved: macOS keeps temporary folders behind a link, and a script's
    # data path is worked out from the folder as it is named.
    with tempfile.TemporaryDirectory() as unresolved:
        folder = str(Path(unresolved).resolve())
        script = Path(folder) / "figure.py"
        made = subprocess.run(
            [program, "script", example, "-o", script],
            capture_output=True,
            text=True,
            env=env,
            timeout=300,
        )
        if made.returncode or not script.exists():
            return fail(f"no script: {made.stdout} {made.stderr}")
        ran = subprocess.run(
            [sys.executable, script],
            cwd=folder,
            capture_output=True,
            text=True,
            env={**env, "MPLBACKEND": "Agg"},
            timeout=300,
        )
        if ran.returncode or not list(Path(folder).glob("*.pdf")):
            return fail(f"the script did not draw: {ran.stdout} {ran.stderr}")
        sheet = Path(folder) / "sheet.py"
        read = subprocess.run(
            [program, "script", SHEET_EXAMPLE, "-o", sheet],
            capture_output=True,
            text=True,
            env=env,
            timeout=300,
        )
        if read.returncode or "rows_of_sheet" not in sheet.read_text("utf-8"):
            return fail(f"the spreadsheet was not read: {read.stdout} {read.stderr}")
        # Without the values the scripts would have no broken axis.
        for make, words in (
            (hdf5_project, ("Broken axes", "savgol_filter", "find_peaks")),
            (dates_project, ("Broken axes", "uniform_filter1d", "datetime64")),
        ):
            problem = data_script_problem(program, make(Path(folder)), words, env)
            if problem:
                return fail(problem)
        project = dates_project(Path(folder))
        problem = font_list_problem(program, project, Path(folder) / "home", env)
        if problem:
            return fail(problem)
    print("script ok", flush=True)

    # A frozen program may not find the certificates of the system. A runner may
    # be refused for asking too often, which the program says in its own words;
    # that is a warning, a certificate it cannot check or a crash is not.
    asked = subprocess.run(
        [program, "check-update"], capture_output=True, text=True, env=env, timeout=120
    )
    said_why = asked.returncode == 1 and asked.stderr.startswith("figscribe: ")
    if asked.returncode and not said_why:
        return fail(f"check-update: {asked.returncode} {asked.stdout} {asked.stderr}")
    if asked.returncode:
        print(f"WARNING: no answer to check-update: {asked.stderr}", flush=True)
    else:
        print("check-update ok", flush=True)

    shown = subprocess.Popen(
        [window, example], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )
    time.sleep(WINDOW_SECONDS)
    alive = shown.poll() is None
    shown.terminate()
    output = shown.communicate(timeout=30)[0].decode(errors="replace")
    if not alive:
        return fail(f"the window closed on its own: {output}")
    print("window ok", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
