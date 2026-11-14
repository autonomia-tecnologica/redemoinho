"""The template every vendored service answers — one place for the unpacking.

Authelia, Caddy and gitleaks travel inside `at-cli` the same way: the vendor's
archive, byte for byte, found by the platform and unpacked into `App/services/<name>/`
only when the platform stamp disagrees. What differs between them is data, and
that data is a `ServiceSpec`; what is the same is here, once. Each service module
keeps its own names (`ensure`, `binary`, `payload`, `PAYLOAD`, `_machine`) as thin
callers, so the tests and the rest of AT still reach each service by its own word.

This module imports no service and no instance path: the caller hands in the
folders, so it cannot pull `gitleaks` into `at-deploy` (which carries `caddy` and
`authelia` only) — the boundary stays where `at_deploy/tests/test_boundary.py`
holds it.
"""

from __future__ import annotations

import os
import shutil
import tarfile
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

from at.core import files


@dataclass(frozen=True)
class ServiceSpec:
    """What one vendored service differs by."""

    systems: dict[str, str]  # `sys.platform` -> the vendor's word for the system
    machines: dict[str, str]  # lower-case machine -> the vendor's word for it
    separator: str  # between system and machine: `_` or `-`
    pattern: str  # the archive's glob with `{name}` and `{ext}`
    binary: str  # the unpacked file's name
    member: str | None = None  # the binary's path inside the archive; `None` is the root
    zip_windows: bool = False  # the vendor ships a `.zip` for Windows

    @property
    def inside(self) -> str:
        """The binary's name inside the archive, nesting included."""
        return self.member or self.binary


def platform_name(spec: ServiceSpec, system: str, machine: str) -> str | None:
    """The vendor's word for this platform, or `None` when the release has none."""
    found_system = spec.systems.get(system)
    found_machine = spec.machines.get(machine)
    if found_system is None or found_machine is None:
        return None
    return f"{found_system}{spec.separator}{found_machine}"


def extension(spec: ServiceSpec, name: str) -> str:
    """`zip` for Windows when the vendor ships it, `tar.gz` for everything else."""
    return "zip" if spec.zip_windows and name.startswith("windows") else "tar.gz"


def payload(spec: ServiceSpec, folder: Path, name: str | None) -> Path | None:
    """The vendor's archive for this platform, or `None` when there is none.

    `None` and not the first of many: two archives for one platform is a build
    that does not know which one it carries.
    """
    if name is None:
        return None
    found = sorted(folder.glob(spec.pattern.format(name=name, ext=extension(spec, name))))
    if len(found) != 1:
        return None
    return found[0]


def unpacked(binary: Path, stamp: Path, name: str | None) -> bool:
    """Whether the folder already carries the binary this platform runs."""
    if not binary.is_file() or not stamp.is_file():
        return False
    return stamp.read_text(encoding="utf-8").strip() == name


def _open(source: Path):
    """The vendor's archive, whichever of the two shapes it came in."""
    if source.suffix == ".zip":
        return zipfile.ZipFile(source)
    return tarfile.open(source, "r:gz")


def _member(archive, name: str):
    """The named member as a file object; `KeyError` when the archive has none."""
    if isinstance(archive, zipfile.ZipFile):
        return archive.open(name)
    return archive.extractfile(name)


def unpack(spec: ServiceSpec, source: Path, where: Path, binary: Path, stamp: Path,
           name: str | None, error: type[Exception]) -> Path:
    """Unpack `source`'s binary onto `binary`, then write the platform stamp.

    Written beside the target and moved onto it, so a binary that is half
    unpacked is never one the folder would try to run.
    """
    where.mkdir(parents=True, exist_ok=True)
    with _open(source) as archive:
        try:
            packed = _member(archive, spec.inside)
        except KeyError as exc:
            raise error(f"{source.name} carries no {spec.inside}") from exc
        if packed is None:  # pragma: no cover — a member that is not a file
            raise error(f"{source.name} carries no {spec.inside}")
        handle, temporary = tempfile.mkstemp(dir=where, prefix=f".{spec.binary}.")
        try:
            with os.fdopen(handle, "wb") as out, packed:
                shutil.copyfileobj(packed, out)
            os.chmod(temporary, 0o755)
            os.replace(temporary, binary)
        except BaseException:
            os.unlink(temporary)
            raise

    files.atomic_write_text(stamp, f"{name}\n")
    return binary
