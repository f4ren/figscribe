# PyInstaller spec for figscribe, for all three systems (decision 0066).
# Run through packaging/make_installer.py, which sets the folders and writes the
# licenses (packaging/notices.py) that go into the program's folder.
import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

import figscribe

root = Path(SPECPATH).parent  # noqa: F821 - SPECPATH is set by PyInstaller
icons = root / "packaging" / "icons"

analysis = Analysis(  # noqa: F821
    [str(root / "packaging" / "launcher.py")],
    # Fonts, icons and the examples ship inside the package; the licenses of
    # everything in it come with them, in `licenses`.
    datas=collect_data_files("figscribe")
    + [(os.environ["FIGSCRIBE_LICENSES"], "licenses")],
    # GNU readline, which Python's module of that name loads on Linux, is under
    # the GPL; no part of figscribe reads lines from a terminal.
    excludes=["tkinter", "pytest", "readline"],
)
# Copyleft libraries that PyInstaller finds on the build machine, for Pillow to
# load at run time (its text layout, which figscribe does not use: Matplotlib
# sets the text). Left out; smoke.py checks that neither is in the program.
LEFT_OUT = ("libfribidi", "fribidi", "libimagequant", "libreadline", "libhistory")
analysis.binaries = [
    entry
    for entry in analysis.binaries
    if not Path(entry[0]).name.lower().startswith(LEFT_OUT)
]

if sys.platform.startswith("linux"):
    # The notices name what comes from the build machine too (decision 0084).
    sys.path.insert(0, str(root / "packaging"))
    import notices

    notices.add_system_libraries(
        Path(os.environ["FIGSCRIBE_LICENSES"]), analysis.binaries
    )

archive = PYZ(analysis.pure)  # noqa: F821


def program(name: str, console: bool):
    return EXE(  # noqa: F821
        archive,
        analysis.scripts,
        [],
        exclude_binaries=True,
        name=name,
        console=console,
        icon=str(icons / "figscribe.ico") if sys.platform == "win32" else None,
    )


if sys.platform == "win32":
    # A window program has no console, so `figscribe-cli script …` and
    # `figscribe-cli mcp` are a second program that has one.
    programs = [program("figscribe", False), program("figscribe-cli", True)]
else:
    programs = [program("figscribe", sys.platform != "darwin")]

collected = COLLECT(  # noqa: F821
    *programs,
    analysis.binaries,
    analysis.datas,
    name="figscribe",
)

if sys.platform == "darwin":
    app = BUNDLE(  # noqa: F821
        collected,
        name="figscribe.app",
        icon=str(icons / "figscribe.icns"),
        bundle_identifier="io.github.f4ren.figscribe",
        info_plist={
            "CFBundleName": "figscribe",
            "CFBundleDisplayName": "figscribe",
            "CFBundleShortVersionString": figscribe.__version__,
            "CFBundleVersion": figscribe.__version__,
            "NSHighResolutionCapable": True,
            "LSApplicationCategoryType": "public.app-category.graphics-design",
            # Finder offers figscribe for a project and opens it on a double click
            # (the program gets the file as an event, see gui/app.py).
            "CFBundleDocumentTypes": [
                {
                    "CFBundleTypeName": "figscribe project",
                    "CFBundleTypeExtensions": ["figscribe"],
                    "CFBundleTypeRole": "Editor",
                    "LSHandlerRank": "Owner",
                    "CFBundleTypeIconFile": "figscribe.icns",
                }
            ],
        },
    )
