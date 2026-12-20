"""Cloud images of the lab: download once into the state and check the pinned sha256.

The download is `curl` over HTTPS only (redirects too); the check is `emulation/lib.py verify`
against a one-line manifest written from the pin in `deps/pins/lab-images.txt`. An image that
does not match is removed and `up` stops.
"""
from __future__ import annotations

import contextlib
import io
import subprocess
from pathlib import Path

from lab_reuse import emulation_lib
from lab_topology import Image


class ImageError(RuntimeError):
    """Image missing, unreachable or with the wrong checksum."""


def manifest_path(images_dir: Path, image: Image) -> Path:
    return images_dir / f"{image.filename}.sha256"


def write_manifest(images_dir: Path, image: Image) -> Path:
    path = manifest_path(images_dir, image)
    path.write_text(f"{image.sha256}  {image.filename}\n", encoding="utf-8")
    return path


def verify(images_dir: Path, image: Image) -> tuple[bool, str]:
    """(ok, message) from `emulation/lib.py verify` for the image in `images_dir`."""
    manifest = write_manifest(images_dir, image)
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = emulation_lib().verify(str(images_dir / image.filename), str(manifest))
    return code == 0, (out.getvalue() + err.getvalue()).strip()


def curl_argv(image: Image, target: Path, curl: str = "curl") -> list[str]:
    return [curl, "--fail", "--location", "--silent", "--show-error", "--proto", "=https",
            "--proto-redir", "=https", "--retry", "2", "--output", str(target), image.url]


def ensure(images_dir: Path, image: Image, curl: str = "curl", say=print) -> Path:
    """Path of the checked image, downloading it when absent or wrong."""
    path = images_dir / image.filename
    if path.is_file():
        ok, message = verify(images_dir, image)
        if ok:
            say(f"imagem {image.ident}: já baixada, {message}")
            return path
        say(f"imagem {image.ident}: checksum não confere, baixo de novo")
        path.unlink()
    part = images_dir / f"{image.filename}.part"
    say(f"imagem {image.ident}: baixando {image.url}")
    result = subprocess.run(curl_argv(image, part, curl), capture_output=True, text=True)
    if result.returncode != 0:
        part.unlink(missing_ok=True)
        raise ImageError(f"download de {image.ident} falhou: {result.stderr.strip()[-300:]}")
    part.rename(path)
    ok, message = verify(images_dir, image)
    if not ok:
        path.unlink(missing_ok=True)
        raise ImageError(f"imagem {image.ident} recusada: {message}")
    path.chmod(0o600)
    say(f"imagem {image.ident}: {message}")
    return path
