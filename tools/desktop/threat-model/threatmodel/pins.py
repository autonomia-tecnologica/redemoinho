"""Pinned ATT&CK packages declared in `deps/pins/mitre-attack.txt`.

The deps file is the single source of the version, URL and sha256 of each STIX bundle. A file
without the approval line, or a line outside the expected shape, is refused (fail closed).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

APPROVAL = re.compile(r"^#\s*aprovado:\s*(\S.*)$")
LINE = re.compile(
    r"^(?P<name>[a-z]+-attack\.json)\s+(?P<version>v\d+(?:\.\d+)*)\s+(?P<url>\S+)"
    r"\s+sha256:(?P<sha>[0-9a-f]{64})$"
)
URL_PREFIX = "https://github.com/mitre-attack/attack-stix-data/releases/download/"


class PinError(ValueError):
    """The deps file is malformed or unapproved."""


@dataclass(frozen=True)
class Pin:
    name: str
    version: str
    url: str
    sha256: str

    @property
    def domain(self) -> str:
        """STIX domain, e.g. `enterprise-attack`."""
        return self.name.removesuffix(".json")


def parse_pins(text: str) -> list[Pin]:
    """Pins of the deps file, in file order; raises PinError on any problem."""
    approved = False
    pins: list[Pin] = []
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            if APPROVAL.match(line):
                approved = True
            continue
        match = LINE.match(line)
        if not match:
            raise PinError(
                f"linha {number}: fora do formato <arquivo> <versão> <url> sha256:<hash>"
            )
        pin = Pin(match["name"], match["version"], match["url"], match["sha"])
        expected = f"{URL_PREFIX}{pin.version}/{pin.name}"
        if pin.url != expected:
            raise PinError(f"linha {number}: URL diferente da release fixa ({expected})")
        pins.append(pin)
    if not approved:
        raise PinError("falta a linha '# aprovado: <motivo>' (dependência sem aprovação)")
    if not pins:
        raise PinError("nenhum pacote declarado")
    names = [pin.name for pin in pins]
    if len(set(names)) != len(names):
        raise PinError("arquivo declarado mais de uma vez")
    if len({pin.version for pin in pins}) != 1:
        raise PinError("as matrizes precisam da mesma versão")
    return pins


def load_pins(path: Path) -> list[Pin]:
    return parse_pins(path.read_text(encoding="utf-8"))
