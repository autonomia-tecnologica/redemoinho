"""release.sbom — the composition of Atchi, published as one CycloneDX artifact.

**'s whole reason.** `release.build` already reads where every number of
this release comes from — `builder.json` (the pinned interpreter) and the two
`requirements*.txt` (runtime and build/dev dependencies, hash and all) — but
publishes none of it. A scanner
that wants to audit what shipped has nowhere to read it from. This file is
that publication: one line per component, and every version and hash read
from the SAME place `release.build` already trusts it from — never typed here.

**What is OUT, on purpose.** The container images the environment pins are not
here: this is the artifact's own composition, not any environment's. And a component whose version has no
declared home — `builder.json`'s apt packages carry a NAME (`binutils`) and no
pinned version — does not enter until it earns one: a line half made would be
a number this file typed instead of read.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from atchi import __version__ as VERSION

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

REQUIREMENTS = ROOT / "requirements.txt"
REQUIREMENTS_DEV = ROOT / "requirements-dev.txt"

# Where it lands, beside the binaries `release.build` already copies to `dist/`.
FILENAME = "atchi.cdx.json"

# `name==version`, on the requirements file's own pinning line — the one line
# per package that is never a continuation (`_HASH_RE`'s lines start with
# spaces, this one never does).
_PIN_RE = re.compile(r"^([A-Za-z0-9._-]+)==([^\s\\]+)")
# One pinned wheel's hash, on a continuation line. A package pins MORE than
# one when a wheel differs per platform, and every one of them travels — a
# scanner comparing a single artifact only ever matches one.
_HASH_RE = re.compile(r"--hash=sha256:([0-9a-f]{64})")


def _packages(path: Path, scope: str) -> list[dict]:
    """Every package a requirements file pins, each with every hash it carries."""
    found: list[dict] = []
    current: dict | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        pinned = _PIN_RE.match(line)
        if pinned is not None:
            current = {
                "type": "library",
                "name": pinned.group(1),
                "version": pinned.group(2),
                "scope": scope,
                "hashes": [],
            }
            found.append(current)
            continue
        if current is None:
            continue
        for digest in _HASH_RE.findall(line):
            current["hashes"].append({"alg": "SHA-256", "content": digest})
    return found


def _interpreter(said: dict) -> dict:
    """The builder's own Python — the one every artifact of this release runs
    on, read from `builder.json` (`release.build.declared`) and not typed here.
    """
    _, _, digest = said["pinned"].partition("@sha256:")
    return {
        "type": "framework",
        "name": "python",
        "version": said["version"],
        "hashes": [{"alg": "SHA-256", "content": digest}],
        "scope": "required",
    }


def build(said: dict) -> dict:
    """The whole CycloneDX document — one line per component, read and not typed."""
    components = [_interpreter(said)]
    components += _packages(REQUIREMENTS, "required")
    components += _packages(REQUIREMENTS_DEV, "excluded")
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {
            "component": {"type": "application", "name": "atchi", "version": VERSION},
        },
        "components": components,
    }


def write(said: dict, out: Path) -> Path:
    """Write the SBOM into `out` (the release's own `dist/`) and answer its path."""
    where = out / FILENAME
    where.write_text(
        json.dumps(build(said), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return where
