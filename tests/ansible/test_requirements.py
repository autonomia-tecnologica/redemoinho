"""Toda coleção Galaxy usada nos roles e playbooks está declarada e fixada.

O `ansible-core` vem do pacman (`deps/arch/core.txt`); as coleções não são pacote do Arch e o
dono é `ansible/requirements.yml`, instalado por `make deps-ansible`. Este teste reprova quando um
role passa a usar `community.*` sem declarar, ou quando a declaração perde a versão exata.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
REQUIREMENTS = ROOT / "ansible" / "requirements.yml"
CORE_DEPS = ROOT / "deps" / "arch" / "core.txt"
USED = re.compile(r"\bcommunity\.([a-z0-9_]+)\.")


def _declared() -> dict[str, object]:
    document = yaml.safe_load(REQUIREMENTS.read_text(encoding="utf-8")) or {}
    collections = document.get("collections") or []
    return {str(item["name"]): item.get("version") for item in collections}


def _used() -> set[str]:
    names: set[str] = set()
    for base in (ROOT / "ansible" / "roles", ROOT / "ansible" / "playbooks"):
        for path in sorted(base.rglob("*.yml")):
            names.update(f"community.{name}" for name in USED.findall(path.read_text(encoding="utf-8")))
    return names


class Requirements(unittest.TestCase):
    def test_every_used_collection_is_declared(self) -> None:
        missing = _used() - set(_declared())
        assert not missing, f"declare em ansible/requirements.yml: {sorted(missing)}"


    def test_declared_collection_has_an_exact_version(self) -> None:
        for name, version in _declared().items():
            assert isinstance(version, str) and version, f"{name} sem versão exata"


    def test_ansible_core_is_declared_for_pacman(self) -> None:
        packages = [
            line.strip()
            for line in CORE_DEPS.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        assert "ansible-core" in packages


if __name__ == "__main__":
    unittest.main()
