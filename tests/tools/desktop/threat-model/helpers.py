"""Shared test helpers: import path, fixtures and a pin built from the fixture bundle."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "threat-model"
REPO = TOOL.parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
STIX = FIXTURES / "stix" / "minimal-attack.json"
MODEL = FIXTURES / "model"
STATE = FIXTURES / "state"
I18N = FIXTURES / "i18n" / "pt-BR.yaml"

if str(TOOL) not in sys.path:
    sys.path.insert(0, str(TOOL))

URL = "https://github.com/mitre-attack/attack-stix-data/releases/download/{v}/{n}"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def deps_text(sha: str, version: str = "v20.1", name: str = "minimal-attack.json",
              approved: bool = True) -> str:
    lines = ["# Pacote de teste."]
    if approved:
        lines.append("# aprovado: fixture do teste")
    lines.append("# Matriz de teste.")
    lines.append(f"{name} {version} {URL.format(v=version, n=name)} sha256:{sha}")
    return "\n".join(lines) + "\n"
