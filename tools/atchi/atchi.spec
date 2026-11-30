# -*- mode: python ; coding: utf-8 -*-
"""The build that derives `dist/atchi` — the app's artifact (§3, ).

Build it from the repository root, with the PyInstaller version the README pins:

    .venv/bin/pyinstaller --clean --noconfirm atchi.spec

**The one artifact** carries the folder and the app: the tables, the files, the
interpreter and the command line.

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
# Windows, `.bin` on Linux and macOS (§3, ). `.app` was refused — on the
# Mac it is a BUNDLE, and the product promises one file.
#
# Written by hand because a spec runs before the package is importable: the
# runtime's half of the same pair is declared in `atchi/core/paths.py`, and
# `atchi/tests/test_lifecycle.py` holds the two to each other.
NAME = "atchi.exe" if sys.platform == "win32" else "atchi"

# (source, destination). The destination is where the code looks at runtime, and
# repeating the source's last segment is required, not redundant: a directory
# source lands its CONTENTS in the dest folder. The two `iterdir()` reads in
# `atchi/i18n` and `atchi/data/schema` anchor on their package directories.
DATAS = [
    ("atchi/i18n/blocks", "atchi/i18n/blocks"),
    ("atchi/i18n/vocabulary", "atchi/i18n/vocabulary"),
    ("atchi/data/defaults", "atchi/data/defaults"),
    # The notices of everything above, and of everything the import graph brings
    # on its own (). The artifact is ONE file, so a third party's licence
    # has nowhere to sit beside it: the texts travel INSIDE, and `atchi license`
    # is the door out — §3 requires what a licence demands to travel with the
    # thing it licenses, and `atchi/tests/test_licenses.py` holds the declaration to
    # what actually travels. `LICENSE.md` lands at the bundle's root, which is
    # the same `parents[2]` a checkout gives (`atchi/core/licenses.py`).
    ("LICENSE.md", "."),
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
    # `_cffi_backend` is the cffi runtime's own C extension, and no import graph
    # reaches it: `nacl.bindings` loads it through cffi, at RUNTIME. The
    # `hook-nacl.py` of `pyinstaller-hooks-contrib` collects `nacl`'s `_lib/`
    # extensions and leaves this one behind, so a binary built without it dies on
    # `import nacl.bindings` — `No module named '_cffi_backend'` — which is the
    # product's one runtime dependency failing to travel. Named here by hand, like
    # every other payload no import graph can see.
    #
    # A GRAMMAR DE CADA IDIOMA, pelo mesmo motivo: `atchi.nlu.grammar.of` carrega o
    # idioma por `importlib.import_module` DINÂMICO, e o grafo do PyInstaller não
    # segue import dinâmico — sem esta linha o binário sobe, a tabela abre, e uma
    # frase com data ou número (`hoje`, `3`) estoura com `No module named
    # 'atchi.nlu.grammar.pt_BR'` no meio da rota: o 502 que não diz de onde veio.
    # Um por idioma que `atchi/i18n.SUPPORTED` nomeia.
    hiddenimports=[
        "_cffi_backend",
        "atchi.nlu.grammar.pt_BR",
        "atchi.nlu.grammar.en_US",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # The suite reads the TypeScript sources and is excluded from the wheel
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
