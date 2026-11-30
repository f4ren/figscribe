"""The program the installers freeze: what `figscribe` does, as a script.

PyInstaller needs a file to start from; the command `figscribe` of a pip
installation is generated, and in a bundle it does not exist. `figscribe script`
and `figscribe mcp` work through this file too: the bundle's program takes the
same arguments.

It also keeps Matplotlib's list of fonts from one start to the next. PyInstaller
gives Matplotlib an empty temporary folder at every start, so the list was made
again each time, which takes seconds (about nine on a Mac). That guards a
program unpacked anew each time; this one is a folder, and the list names the
fonts shipped with Matplotlib relative to Matplotlib (decision 0085).
"""

import contextlib
import os
import sys
from collections.abc import Mapping, MutableMapping
from pathlib import Path

from figscribe import __version__
from figscribe.cli import main  # imports Matplotlib only once it is run


def font_list_folder(system: str, env: Mapping[str, str], home: Path) -> Path:
    """Where the list is kept: in the user's cache, one folder for each version,
    so that fonts installed meanwhile are found after an update."""
    if system == "darwin":
        cache = home / "Library" / "Caches" / "figscribe"
    elif system == "win32":
        local = env.get("LOCALAPPDATA") or home / "AppData" / "Local"
        cache = Path(local) / "figscribe" / "Cache"
    else:
        xdg = Path(env.get("XDG_CACHE_HOME", ""))
        cache = (xdg if xdg.is_absolute() else home / ".cache") / "figscribe"
    return cache / f"matplotlib-{__version__}"


def keep_font_list(system: str, env: MutableMapping[str, str], home: Path) -> None:
    """Point Matplotlib at that folder, before it is imported. Not at its usual
    one: a `matplotlibrc` there would change what figscribe draws."""
    folder = font_list_folder(system, env, home)
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        return  # the temporary folder stays: slow, but it works
    if not os.access(folder, os.W_OK):
        return
    temporary = env.get("MPLCONFIGDIR")
    env["MPLCONFIGDIR"] = str(folder)
    if temporary:
        with contextlib.suppress(OSError):
            os.rmdir(temporary)  # only if empty, as PyInstaller made it


if __name__ == "__main__":
    # Without a home folder, Matplotlib's temporary one stays.
    with contextlib.suppress(RuntimeError):
        keep_font_list(sys.platform, os.environ, Path.home())
    sys.exit(main())
