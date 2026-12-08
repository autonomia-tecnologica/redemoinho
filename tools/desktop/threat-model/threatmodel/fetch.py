"""Idempotent download of the pinned STIX bundles into `frameworks/mitre-attack/<version>/`.

A file already present with the pinned hash is kept; a present file with another hash is refused
and left untouched (the person decides). A download whose hash diverges is discarded. The only
network access of the tool lives here, and only the pinned HTTPS URLs are opened.
"""

from __future__ import annotations

import hashlib
import shutil
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

from .pins import Pin

CHUNK = 1 << 20
SUMS = "SHA256SUMS"

Opener = Callable[[str], BinaryIO]


class FetchError(RuntimeError):
    """A pinned file is missing, unreachable or has another hash."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def default_opener(url: str) -> BinaryIO:
    if not url.startswith("https://"):
        raise FetchError(f"só HTTPS: {url}")
    return urllib.request.urlopen(url, timeout=60)  # noqa: S310 (pinned https URL)


def version_dir(frameworks: Path, version: str) -> Path:
    return frameworks / "mitre-attack" / version


def verify(path: Path, pin: Pin) -> str:
    """Hash of a present file; raises FetchError when it diverges from the pin."""
    actual = sha256_file(path)
    if actual != pin.sha256:
        raise FetchError(
            f"{path.name}: sha256 divergente; esperado {pin.sha256}, calculado {actual}"
        )
    return actual


def fetch_one(pin: Pin, dest: Path, opener: Opener) -> str:
    """Make sure `dest/pin.name` exists with the pinned hash; returns `kept` or `downloaded`."""
    target = dest / pin.name
    if target.exists():
        verify(target, pin)
        return "kept"
    partial = dest / f"{pin.name}.part"
    try:
        with opener(pin.url) as response, partial.open("wb") as handle:
            shutil.copyfileobj(response, handle, CHUNK)
        verify(partial, pin)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    partial.replace(target)
    return "downloaded"


def write_sums(pins: list[Pin], dest: Path) -> None:
    lines = [f"{pin.sha256}  {pin.name}\n" for pin in sorted(pins, key=lambda p: p.name)]
    (dest / SUMS).write_text("".join(lines), encoding="utf-8")


def fetch_all(pins: list[Pin], frameworks: Path, opener: Opener = default_opener) -> list[str]:
    """Fetch every pin; returns one pt-BR report line per file."""
    dest = version_dir(frameworks, pins[0].version)
    dest.mkdir(parents=True, exist_ok=True)
    report = []
    for pin in pins:
        state = fetch_one(pin, dest, opener)
        word = "já presente, hash confere" if state == "kept" else "baixado, hash confere"
        report.append(f"{pin.name} {pin.version}: {word}")
    write_sums(pins, dest)
    return report
