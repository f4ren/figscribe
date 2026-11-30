"""The licenses of what an installer contains (decision 0066).

    python packaging/notices.py [FOLDER]

writes `THIRD-PARTY-NOTICES.txt` and `LICENSE.txt` into FOLDER (default
`packaging/out/licenses`). `make_installer.py` does it before it freezes the
program and puts the folder into every installer.

The packages are those figscribe needs with the extras the installers have
(`chat`, `mcp`), found in the environment the program is frozen from, with the
license files each one carries; so the list is the one of the installer it goes
into, on that system. A package without a license file stops the build: an
installer must not leave out what a license asks to be handed on.

Two things no wheel carries are added: Qt for Python (PySide6 and shiboken6 say
LGPL in their metadata but ship no text) and the Python the program runs on.
The texts of the LGPL and the GPL are in `packaging/licenses`.

On Linux, PyInstaller also takes libraries from the machine it builds on, which
no wheel's license covers. The spec has `add_system_libraries` name each with
its Ubuntu package, where that package's source is, and the package's copyright
file (decision 0084). The GNU readline library is under the GPL and is left out.

Wheels with compiled Rust code carry the license of the Python package only,
and a list of the Rust libraries (crates) compiled in, in their `sboms` folder.
Each crate is listed with the license it is taken under, and the standard texts
of those (`packaging/licenses/spdx`) follow (decision 0080).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement

HERE = Path(__file__).resolve().parent
LICENSES = HERE / "licenses"
OUT = HERE / "out"

# figscribe with the extras of the installers. PyInstaller is added by itself:
# its bootloader is part of every installer (and its license has an exception
# for that), the packages it needs to freeze are not.
ROOT = "figscribe[chat,mcp]"
FREEZER = "pyinstaller"

QT_SOURCE = (
    "https://code.qt.io/cgit/pyside/pyside-setup.git (the tag v{version}) and "
    "https://download.qt.io/official_releases/QtForPython/"
)
QT_SOURCE_OF_QT = "https://download.qt.io/official_releases/qt/"
QT_THIRD_PARTY = "https://doc.qt.io/qt-6/licenses-used-in-qt.html"

# Where a crate offers a choice, the first of these that is offered is taken;
# with each, the files of its text in `licenses/spdx`.
LICENSE_TEXTS = {
    "MIT": ("MIT",),
    "Apache-2.0": ("Apache-2.0",),
    "BSD-3-Clause": ("BSD-3-Clause",),
    "BSD-2-Clause": ("BSD-2-Clause",),
    "Zlib": ("Zlib",),
    "Unicode-3.0": ("Unicode-3.0",),
    "Unicode-DFS-2016": ("Unicode-DFS-2016",),
    "Apache-2.0 WITH LLVM-exception": ("Apache-2.0", "LLVM-exception"),
    "MIT-open-group": ("MIT-open-group",),
}

# The parts of a package's list that are no Rust crates: the license under
# which the notices name one themselves, or None where there is nothing to add,
# because the package's own license files name it, it is the package's own code,
# or it is not in what the package ships. A part not named here stops the build.
PARTS: dict[str, dict[str, str | None]] = {
    "cryptography": {"openssl": "Apache-2.0"},  # in no file of the package
    "pillow": dict.fromkeys(
        [
            # named in Pillow's license file
            "FreeType",
            "HarfBuzz",
            "libavif",
            "libjpeg / libjpeg-turbo",
            "libtiff",
            "libwebp",
            "libxcb",
            "Little CMS 2",
            "OpenJPEG",
            "raqm",
            "zlib",
            # Pillow's own, or needing no notice (0BSD)
            "fribidi-shim",
            "pythoncapi_compat",
            # used to build it, not in it
            "pybind11",
            # not in the wheels: loaded from the system where it is there, and
            # left out for its license; smoke.py checks that neither is frozen
            "FriBiDi",
            "libimagequant",
            # in the Linux wheels, added from UNLISTED where the file is
            "libXau",
        ]
    ),
    # copied into the Linux wheels, named in SciPy's license files
    "scipy": {"libgfortran": None, "libquadmath": None},
}

# Libraries a package ships that neither its license files nor its list name,
# found by the start of their file names.
UNLISTED = {
    # The HDF5 library's own are named in h5py's license files, what it is
    # built with is not: libaec on Linux (with libsz, its szip interface),
    # zlib on macOS and Windows.
    "h5py": {
        "libaec": (
            "BSD-2-Clause",
            "Copyright 2026 Mathis Rosenhauer, Moritz Hanke, Joerg Behrens, "
            "Luis Kornblueh",
        ),
        "libz.": ("Zlib", "(C) 1995-2026 Jean-loup Gailly and Mark Adler"),
        "z.dll": ("Zlib", "(C) 1995-2026 Jean-loup Gailly and Mark Adler"),
    },
    "pillow": {
        "libXau": (
            "MIT-open-group",
            "Copyright 1988, 1993, 1994, 1998 The Open Group",
        )
    },
}

# The Ubuntu packages whose libraries go into the AppImage, each with the license
# figscribe takes its library under (a package's other files may be under
# others). A library of a package not named here stops the build: see what it is
# under before adding it, and leave a GPL one out in figscribe.spec. The source
# is pointed to, not shipped: where a library is "LGPL 2 or later" it is taken
# under version 3, and cairo under the MPL, which both allow that.
SYSTEM_PACKAGES = {
    **dict.fromkeys(
        [
            "libatk-bridge2.0-0",
            "libatk1.0-0",
            "libatspi2.0-0",
            "libblkid1",
            "libdatrie1",
            "libgcrypt20",
            "libgdk-pixbuf-2.0-0",
            "libglib2.0-0",
            "libgpg-error0",
            "libgraphite2-3",
            "libgtk-3-0",
            "libkeyutils1",
            "libmount1",
            "libpango-1.0-0",
            "libpangocairo-1.0-0",
            "libpangoft2-1.0-0",
            "libsystemd0",
            "libthai0",
        ],
        "LGPL-3.0",  # "or later" in each of them
    ),
    "libcairo-gobject2": "MPL-1.1",  # or LGPL-2.1
    "libcairo2": "MPL-1.1",  # or LGPL-2.1
    **dict.fromkeys(
        [
            "libbrotli1",
            "libcom-err2",
            "libepoxy0",
            "libexpat1",
            "libffi8",
            "libfontconfig1",
            "libgssapi-krb5-2",
            "libharfbuzz0b",
            "libk5crypto3",
            "libkrb5-3",
            "libkrb5support0",
            "libncursesw6",
            "libpixman-1-0",
            "libtinfo6",
            "libx11-6",
            "libx11-xcb1",
            "libxau6",
            "libxcb-glx0",
            "libxcb-randr0",
            "libxcb-render0",
            "libxcb-shm0",
            "libxcb-sync1",
            "libxcb-xfixes0",
            "libxcomposite1",
            "libxcursor1",
            "libxdamage1",
            "libxdmcp6",
            "libxext6",
            "libxfixes3",
            "libxi6",
            "libxinerama1",
            "libxkbcommon0",
            "libxrandr2",
            "libxrender1",
        ],
        "MIT and similar",
    ),
    **dict.fromkeys(
        [
            "libbsd0",
            "libcap2",
            "liblz4-1",
            "libmd0",
            "libpcre2-8-0",
            "libpcre3",
            "libuuid1",
            "libzstd1",
        ],
        "BSD",
    ),
    "libbz2-1.0": "bzip2 license",
    "libdbus-1-3": "AFL-2.1",  # or GPL-2.0-or-later
    "libfreetype6": "FreeType License",  # or GPL-2.0-or-later
    "libgcc-s1": "GPL-3.0 with the GCC Runtime Library Exception",
    "libjpeg-turbo8": "IJG and BSD",
    "liblzma5": "public domain",
    "libpng16-16": "libpng license",
    "libselinux1": "public domain",
    "libssl3": "Apache-2.0",
    "libstdc++6": "GPL-3.0 with the GCC Runtime Library Exception",
    "zlib1g": "Zlib",
}

# Texts of licenses taken that the notices do not hold already (the LGPL and GPL
# of version 3 are there for Qt).
TAKEN_TEXTS = {"MPL-1.1": "MPL-1.1"}

SYSTEM_SOURCE = "https://launchpad.net/ubuntu/+source/{source}/{version}"
COMMON_LICENSES = Path("/usr/share/common-licenses")

SYSTEM_INTRO = """\
Libraries of Ubuntu that are in the AppImage, each with the license figscribe
takes it under, the files it provides and where its source is available under
that license. The libraries are separate files in the AppImage and may be
replaced with other builds: unpack it with `--appimage-extract`. The texts of
the LGPL-3.0 and the GPL-3.0 are with Qt's, above. The copyright file of each
package follows, then the further license texts.
"""


@dataclass(frozen=True)
class SystemPackage:
    """A package of the build machine, with the text of its copyright file."""

    name: str
    version: str
    source: str
    copyright: str


CRATES_INTRO = """\
Some of the packages above contain compiled code from the Rust libraries
(crates) listed here, as each package's own list of its parts names them. Where
a crate offers a choice of licenses, figscribe takes it under the one named.
Each crate's source, with its copyright notices, is at the address given. The
texts of the licenses follow.
"""

Find = Callable[[str], metadata.Distribution]


def normalize(name: str) -> str:
    """A package name the way pip compares them."""
    return re.sub(r"[-_.]+", "-", name).lower()


def is_qt(name: str) -> bool:
    return normalize(name).startswith("pyside6") or normalize(name) == "shiboken6"


def closure(
    roots: list[str], find: Find = metadata.distribution
) -> dict[str, metadata.Distribution]:
    """The packages the requirements `roots` (such as `app[extra]`) lead to,
    by normalized name, with the requirements that apply here: the markers
    of the system and the extras each requirement asks for."""
    found: dict[str, metadata.Distribution] = {}
    seen: set[tuple[str, frozenset[str]]] = set()
    pending = [Requirement(root) for root in roots]
    while pending:
        requirement = pending.pop()
        key = (normalize(requirement.name), frozenset(requirement.extras))
        if key in seen:
            continue
        seen.add(key)
        try:
            dist = find(requirement.name)
        except metadata.PackageNotFoundError:
            raise SystemExit(
                f"{requirement.name} is required but not installed here"
            ) from None
        found[key[0]] = dist
        extras = {"", *requirement.extras}
        for text in dist.requires or []:
            child = Requirement(text)
            if child.marker is None or any(
                child.marker.evaluate({"extra": extra}) for extra in extras
            ):
                pending.append(child)
    return found


def license_files(dist: metadata.Distribution) -> list[tuple[str, str]]:
    """The license files a package carries, as (name, text): those in the
    `licenses` folder of its metadata, and the ones older tools put beside it."""
    files = []
    for file in dist.files or []:
        parts = file.parts
        if not parts[0].endswith((".dist-info", ".egg-info")):
            continue
        rest = parts[1:]
        if rest and rest[0] == "licenses" and len(rest) > 1:
            name = "/".join(rest[1:])
        elif len(rest) == 1 and re.match(r"(?i)(licen[cs]e|copying|notice)", rest[0]):
            name = rest[0]
        else:
            continue
        text = Path(dist.locate_file(file)).read_text(
            encoding="utf-8", errors="replace"
        )
        files.append((name, text.strip("\n")))
    return sorted(files)


def crates(dists: dict[str, metadata.Distribution]) -> list[dict]:
    """The Rust crates compiled into the packages `dists`, from the lists
    (CycloneDX) in their metadata, each once, with the packages it is "in"."""
    found: dict[tuple[str, str], dict] = {}
    for _, dist in sorted(dists.items()):
        for file in dist.files or []:
            if "sboms" not in file.parts or file.suffix != ".json":
                continue
            path = Path(dist.locate_file(file))
            for part in json.loads(path.read_text("utf-8")).get("components", []):
                if not part.get("purl", "").startswith("pkg:cargo/"):
                    continue  # other parts have their texts in the package
                key = (part["name"], part["version"])
                crate = found.setdefault(key, {**part, "in": []})
                if dist.metadata["Name"] not in crate["in"]:
                    crate["in"].append(dist.metadata["Name"])
    return [found[key] for key in sorted(found)]


def choose(expression: str) -> list[str]:
    """The licenses figscribe takes of an SPDX `expression`: of each part of
    an AND, the first in `LICENSE_TEXTS` that an OR offers."""
    chosen = []
    for part in expression.split(" AND "):
        offered = part.strip("() ").split(" OR ")
        taken_here = next((name for name in LICENSE_TEXTS if name in offered), None)
        if taken_here is None:
            raise SystemExit(
                f"no license text for {part!r} of {expression!r}; add it to "
                "packaging/licenses/spdx and LICENSE_TEXTS"
            )
        chosen.append(taken_here)
    return chosen


def taken(crate: dict) -> list[str]:
    """The licenses the crate is taken under."""
    named = [
        entry.get("expression") or entry.get("license", {}).get("id")
        for entry in crate.get("licenses", [])
    ]
    if not named or not all(named):
        raise SystemExit(f"the crate {crate['name']} names no license")
    return list(dict.fromkeys(n for text in named for n in choose(text)))


OTHERS_INTRO = """\
Libraries compiled into or shipped with the packages above whose license files
do not name them, under the licenses whose texts follow.
"""


def _compiled_sections(found: list[dict], others: list[tuple[str, str]]) -> list[str]:
    lines, files = [], []
    for crate in found:
        names = taken(crate)
        files += [file for name in names for file in LICENSE_TEXTS[name]]
        author = f" by {crate['author']}" if crate.get("author") else ""
        lines.append(
            f"{crate['name']} {crate['version']} ({', '.join(names)}){author}\n"
            f"    in {', '.join(crate['in'])}; "
            f"https://crates.io/crates/{crate['name']}/{crate['version']}"
        )
    sections = []
    if found:
        body = CRATES_INTRO + "\n" + "\n".join(lines)
        sections.append(_section("Rust code compiled into these packages", body))
    if others:
        body = OTHERS_INTRO + "\n" + "\n".join(line for line, _ in others)
        sections.append(_section("Further libraries in these packages", body))
        for _, name in others:
            files += LICENSE_TEXTS[name]
    for file in dict.fromkeys(files):
        text = (LICENSES / "spdx" / f"{file}.txt").read_text(encoding="utf-8")
        sections.append(_section(f"License text: {file}", text))
    return sections


def other_parts(dists: dict[str, metadata.Distribution]) -> list[tuple[str, str]]:
    """(lines to add to the notices, license) for every part compiled into the
    packages that is no Rust crate and that no license file of its names."""
    found = []
    for name, dist in sorted(dists.items()):
        known = PARTS.get(name, {})
        for file in dist.files or []:
            if "sboms" not in file.parts or file.suffix != ".json":
                continue
            path = Path(dist.locate_file(file))
            for part in json.loads(path.read_text("utf-8")).get("components", []):
                purl = part.get("purl", "").lower()
                if purl.startswith("pkg:cargo/") or purl.startswith(
                    f"pkg:pypi/{name}@"
                ):
                    continue  # a crate, or the package itself and its modules
                if part["name"] not in known:
                    raise SystemExit(
                        f"{name} has a part the notices do not know: "
                        f"{part['name']}; see whether it ships and who names its "
                        "license, then add it to PARTS in packaging/notices.py"
                    )
                if license_ := known[part["name"]]:
                    title = f"{part['name']} {part.get('version', '')}"
                    found.append((f"{title} ({license_})\n    in {name}", license_))
        for library, (license_, holder) in UNLISTED.get(name, {}).items():
            if any(file.name.startswith(library) for file in dist.files or []):
                line = f"{library.rstrip('.')} ({license_})\n    in {name}; {holder}"
                found.append((line, license_))
    return found


def from_the_system(
    binaries: Iterable[tuple[str, str, str]], python: Iterable[str | Path]
) -> list[Path]:
    """The libraries among PyInstaller's `binaries` (name, path, kind) that are
    in none of the folders `python`, where Python and the wheels are."""
    own = [Path(folder).resolve() for folder in python]
    return [
        Path(source)
        for _, source, kind in sorted(binaries)
        if kind != "SYMLINK"
        and not any(Path(source).resolve().is_relative_to(f) for f in own)
    ]


def _said(*command: str) -> str | None:
    said = subprocess.run(command, capture_output=True, text=True)
    return None if said.returncode else said.stdout


def dpkg_package(path: Path) -> SystemPackage:
    """The Ubuntu package that `path` comes from."""
    for text in dict.fromkeys([str(path.resolve()), str(path)]):
        # With /usr merged into /, dpkg may know either of the two names.
        for candidate in (text, text.removeprefix("/usr")):
            if found := _said("dpkg", "-S", candidate):
                owner = found.split(": ")[0]
                name = owner.split(":")[0]
                query = _said(
                    "dpkg-query", "-W", "-f=${Version}\\n${source:Package}", owner
                )
                copyright_file = Path("/usr/share/doc") / name / "copyright"
                if query is None or not copyright_file.is_file():
                    raise SystemExit(f"no version or copyright file of {name}")
                version, source = query.split("\n")
                text_ = copyright_file.read_text(encoding="utf-8", errors="replace")
                return SystemPackage(name, version, source, text_)
    raise SystemExit(f"{path} comes from no package")


def system_notices(
    files: list[Path],
    find: Callable[[Path], SystemPackage] = dpkg_package,
    common: Path = COMMON_LICENSES,
) -> str:
    """The notices for the libraries `files` of the build machine."""
    found: dict[str, tuple[SystemPackage, list[str]]] = {}
    for file in files:
        package = find(file)
        if package.name not in SYSTEM_PACKAGES:
            raise SystemExit(
                f"{file} is of the package {package.name}, whose license has not "
                "been looked at; see SYSTEM_PACKAGES in packaging/notices.py"
            )
        found.setdefault(package.name, (package, []))[1].append(file.name)
    lines, texts, referred = [], [], []
    for name, (package, names) in sorted(found.items()):
        lines.append(
            f"{name} {package.version} ({SYSTEM_PACKAGES[name]})\n"
            f"    {', '.join(sorted(names))}\n"
            f"    "
            + SYSTEM_SOURCE.format(source=package.source, version=package.version)
        )
        texts.append(_section(f"Copyright of {name}", package.copyright.strip("\n")))
        if taken_text := TAKEN_TEXTS.get(SYSTEM_PACKAGES[name]):
            referred.append(taken_text)
        referred += re.findall(
            r"/usr/share/common-licenses/([A-Za-z0-9.+-]*[A-Za-z0-9+])",
            package.copyright,
        )
    texts_referred, missing = {}, []
    for name in sorted(set(referred)):
        # Some copyright files write GPL-2.0 for the file called GPL-2.
        names = [name, name.removesuffix(".0")]
        there = next((n for n in names if (common / n).is_file()), None)
        if there is None:
            missing.append(str(common / name))
        else:
            texts_referred[there] = (common / there).read_text(
                encoding="utf-8", errors="replace"
            )
    if missing:
        raise SystemExit(
            f"copyright files refer to {', '.join(missing)}, which is not there"
        )
    sections = [
        _section(
            "Libraries from the Linux build machine",
            SYSTEM_INTRO + "\n" + "\n".join(lines),
        ),
        *texts,
    ]
    for name, text in sorted(texts_referred.items()):
        sections.append(_section(f"License text: {name}", text.strip("\n")))
    return "\n".join(sections)


def add_system_libraries(folder: Path, binaries: list[tuple[str, str, str]]) -> None:
    """Append the libraries of the build machine among PyInstaller's `binaries`
    to the notices in `folder`."""
    files = from_the_system(binaries, [sys.prefix, sys.base_prefix])
    with (folder / "THIRD-PARTY-NOTICES.txt").open("a", encoding="utf-8") as out:
        out.write("\n" + system_notices(files) + "\n")


def python_license() -> str:
    """The license text of the Python the program is frozen from."""
    candidates = [
        Path(os.__file__).parent / "LICENSE.txt",
        Path(sys.base_prefix) / "LICENSE.txt",
        Path(sys.base_prefix) / "LICENSE",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8", errors="replace").strip("\n")
    raise SystemExit(
        "the license of Python was not found in " + ", ".join(map(str, candidates))
    )


RULE = "=" * 78

HEADER = """\
Third-party software in figscribe

figscribe is free software under the MIT license (LICENSE.txt). It contains
the programs below, each under its own license, which is given in full. This
list is made when the installer is built, from the packages that went into it.
"""


def _section(title: str, body: str) -> str:
    return f"{RULE}\n{title}\n{RULE}\n\n{body.strip(chr(10))}\n"


def _qt_section(versions: dict[str, str]) -> str:
    version = versions.get("pyside6", "")
    shiboken = versions.get("shiboken6", version)
    lgpl = (LICENSES / "LGPL-3.0.txt").read_text(encoding="utf-8")
    gpl = (LICENSES / "GPL-3.0.txt").read_text(encoding="utf-8")
    intro = f"""\
figscribe uses Qt through Qt for Python (PySide6 {version}, shiboken6 {shiboken}),
under the GNU Lesser General Public License, version 3 (the text follows, and
the GNU General Public License, version 3, which it refers to). Qt for Python
and Qt are also available under other licenses; figscribe uses them under this one.

The Qt libraries are separate files in the folder of this program, not
compiled into it. You may replace them with another build of the same version
of Qt for Python, and the program will use that.

The source code of Qt for Python: {QT_SOURCE.format(version=version)}
The source code of Qt: {QT_SOURCE_OF_QT}
Third-party code inside Qt and its licenses: {QT_THIRD_PARTY}
"""
    return "\n".join(
        [
            _section("Qt for Python and Qt (LGPL-3.0)", intro),
            _section("GNU Lesser General Public License, version 3", lgpl),
            _section("GNU General Public License, version 3", gpl),
        ]
    )


def render(dists: dict[str, metadata.Distribution], python_license: str) -> str:
    """The text of THIRD-PARTY-NOTICES.txt for the packages `dists`."""
    sections = [HEADER]
    qt = {name: dist.version for name, dist in dists.items() if is_qt(name)}
    if qt:
        sections.append(_qt_section({normalize(n): v for n, v in qt.items()}))
    missing = []
    for name, dist in sorted(dists.items()):
        if is_qt(name):
            continue
        texts = license_files(dist)
        if not texts:
            missing.append(name)
            continue
        meta = dist.metadata
        kind = meta.get("License-Expression") or ""
        title = f"{meta['Name']} {dist.version}" + (f" ({kind})" if kind else "")
        body = "\n\n".join(
            f"--- {file} ---\n\n{text}" if len(texts) > 1 else text
            for file, text in texts
        )
        sections.append(_section(title, body))
    if missing:
        raise SystemExit(
            "no license file in the metadata of " + ", ".join(missing) + "; "
            "an installer must carry its license (decision 0066)"
        )
    sections += _compiled_sections(crates(dists), other_parts(dists))
    sections.append(_section("Python", python_license))
    return "\n".join(sections)


def write(folder: Path) -> Path:
    """Write the notices and figscribe's own license into `folder`; returns the
    notices file."""
    folder.mkdir(parents=True, exist_ok=True)
    notices = folder / "THIRD-PARTY-NOTICES.txt"
    dists = closure([ROOT])
    try:
        dists[FREEZER] = metadata.distribution(FREEZER)
    except metadata.PackageNotFoundError:
        raise SystemExit(f"{FREEZER} is not installed here") from None
    notices.write_text(render(dists, python_license()), encoding="utf-8", newline="\n")
    shutil.copy(HERE.parent / "LICENSE", folder / "LICENSE.txt")
    return notices


if __name__ == "__main__":
    target = write(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT / "licenses")
    print(f"wrote {target} ({target.stat().st_size / 1e3:.0f} kB)")
