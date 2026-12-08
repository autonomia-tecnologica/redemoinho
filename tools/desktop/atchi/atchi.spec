# -*- mode: python ; coding: utf-8 -*-
"""The build that derives `dist/atchi`: o único artefato do produto (§3).

Build it from the repository root, with the PyInstaller version the README pins:

    .venv/bin/pyinstaller --clean --noconfirm atchi.spec

**O artefato** carrega a pasta e o app: as tabelas, os arquivos, o intérprete e
a linha de comando. Não há web, nem Vue, nem frontend: a CLI é a única
superfície.

The product carries payloads that no import graph can see, so the list below is
written by hand rather than collected: this file is the one place that says what
travels inside the binary.

A source that is missing at build time stops the build; a source that is present
but EMPTY is collected as nothing, in silence.

`--onefile` is a distribution choice, not a correctness one: `sys.executable` is
the launched binary under `--onedir` too, so `paths.working_folder()` resolves the
Working Folder to the binary's own folder either way (§3). One file is what
§3 promises, and its price is that the whole payload is re-extracted on every
launch.
"""

import sys

ENTRY = "atchi/__main__.py"

# The file this build derives, and it is a rule of the PLATFORM: `.exe` on
# Windows, `.bin` on Linux and macOS (§3). `.app` was refused: on the
# Mac it is a BUNDLE, and the product promises one file.
#
# Written by hand because a spec runs before the package is importable: the
# runtime's half of the same pair is declared in `atchi/core/paths.py`, and
# `tests/tools/desktop/atchi/test_lifecycle.py` holds the two to each other.
NAME = "atchi.exe" if sys.platform == "win32" else "atchi"

# (source, destination). The destination is where the code looks at runtime, and
# repeating the source's last segment is required, not redundant: a directory
# source lands its CONTENTS in the dest folder. The `iterdir()` read in
# `atchi/i18n` anchors on its package directory.
DATAS = [
    ("atchi/i18n/blocks", "atchi/i18n/blocks"),
    ("atchi/i18n/vocabulary", "atchi/i18n/vocabulary"),
    # The notices of everything above, and of everything the import graph brings
    # on its own. The artifact is ONE file, so a third party's licence
    # has nowhere to sit beside it: the texts travel INSIDE, and `atchi license`
    # is the door out: §3 requires what a licence demands to travel with the
    # thing it licenses, and `tests/tools/desktop/atchi/test_licenses.py` holds the declaration to
    # what actually travels. `LICENSE` lands at the bundle's root, which is
    # the same `parents[2]` a checkout gives (`atchi/core/licenses.py`).
    ("LICENSE", "."),
    ("atchi/vendor/licenses", "atchi/vendor/licenses"),
]

a = Analysis(
    [ENTRY],
    # SPECPATH, not ".": the datas sources resolve against the spec's own
    # directory, so an absolute `pyinstaller /path/to/atchi.spec` from elsewhere
    # must find them the same way `pyinstaller atchi.spec` from the root does.
    pathex=[SPECPATH],
    binaries=[],
    datas=DATAS,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # The suite reads the sources and is excluded from the wheel
    # (`pyproject.toml`); it has no business inside the binary either.
    excludes=["atchi.tests"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name=NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # No UPX: it is not installed, and a compressed bootloader is one more
    # moving part between this build and a binary that runs (§3).
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
