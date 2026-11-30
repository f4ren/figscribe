"""The installed program keeps Matplotlib's list of fonts between starts
(decision 0085)."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

import figscribe

LAUNCHER = Path(__file__).parents[1] / "packaging" / "launcher.py"


def _load():
    spec = importlib.util.spec_from_file_location("launcher", LAUNCHER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


launcher = _load()


@pytest.mark.parametrize(
    ("system", "env", "expected"),
    [
        ("darwin", {}, "Library/Caches/figscribe"),
        ("win32", {}, "AppData/Local/figscribe/Cache"),
        ("win32", {"LOCALAPPDATA": "{home}/local"}, "local/figscribe/Cache"),
        ("linux", {}, ".cache/figscribe"),
        ("linux", {"XDG_CACHE_HOME": "{home}/xdg"}, "xdg/figscribe"),
        # The XDG specification says to ignore a relative path.
        ("linux", {"XDG_CACHE_HOME": "xdg"}, ".cache/figscribe"),
    ],
)
def test_where_the_font_list_is_kept(tmp_path, system, env, expected):
    env = {name: value.format(home=tmp_path) for name, value in env.items()}
    folder = launcher.font_list_folder(system, env, tmp_path)
    assert folder == tmp_path / expected / f"matplotlib-{figscribe.__version__}"


def test_the_temporary_folder_of_the_build_tool_is_replaced(tmp_path):
    temporary = tmp_path / "tmp123"
    temporary.mkdir()
    env = {"MPLCONFIGDIR": str(temporary)}
    launcher.keep_font_list("darwin", env, tmp_path)
    kept = Path(env["MPLCONFIGDIR"])
    assert kept == launcher.font_list_folder("darwin", env, tmp_path)
    assert kept.is_dir()
    assert not temporary.exists()


def test_a_folder_with_something_in_it_is_not_removed(tmp_path):
    own = tmp_path / "own"
    own.mkdir()
    (own / "matplotlibrc").write_text("lines.linewidth: 4\n", "utf-8")
    env = {"MPLCONFIGDIR": str(own)}
    launcher.keep_font_list("darwin", env, tmp_path)
    assert (own / "matplotlibrc").exists()


def test_without_a_writable_cache_folder_nothing_changes(tmp_path):
    (tmp_path / "Library").write_text("a file where a folder would go", "utf-8")
    temporary = tmp_path / "tmp123"
    temporary.mkdir()
    env = {"MPLCONFIGDIR": str(temporary)}
    launcher.keep_font_list("darwin", env, tmp_path)
    assert env["MPLCONFIGDIR"] == str(temporary)
    assert temporary.is_dir()


def test_the_entry_point_has_not_read_the_font_list_before_the_launcher_acts():
    """The folder is chosen when `main` is about to run: importing it must not
    import Matplotlib already."""
    code = "import sys, figscribe.cli; sys.exit('matplotlib' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0
