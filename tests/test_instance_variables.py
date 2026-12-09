"""Brake: the instance stores values, not definition.

The public repo is the state of the network; `instance/` keeps only the owner's data, and the data
lives in one unified `instance/redemoinho.yaml`. Under `instance/ansible`, `instance/hosts` and
`instance/services` there is no per-stack `.env` folder and no playbook, role, compose, unit or
config copied from the public tree. The test reads the private instance, so it is skipped in CI or
in a fresh clone. `LEGACY` is the list of folders still waiting for migration: it only shrinks.
"""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSTANCE = ROOT / "instance"
AREAS = ("ansible", "hosts", "services")

# Definition still living in the instance, each with the follow-up that removes it. Entries are
# relative to `instance/`; adding one requires a decision, and the list must only shrink.
LEGACY = {
    "hosts/desktop":
        "playbook e units legacy do desktop; outra sessão migra para o ansible público",
    "services/tizenlite-watchdog":
        "ferramenta pessoal da TV; migrar para o público ou para o extras",
    "services/visualizer":
        "decisão arch-131: o visualizer saiu para a instância (revisão da pessoa)",
}

# Under the instance areas, only these names are values. Everything else is definition and belongs
# to the public tree or to the unified `instance/redemoinho.yaml`.
ALLOWED = {
    "ansible": ("inventory", "versions.lock.yml", "README.md"),
    "hosts": ("deploy.yaml",),
    "services": (),
}


def _legacy(relative: Path) -> bool:
    return any(
        relative == Path(prefix) or Path(prefix) in relative.parents for prefix in LEGACY
    )


def offenders(base: Path) -> list[str]:
    """Files under the instance areas that are not values (relative paths)."""
    problems: list[str] = []
    for area in AREAS:
        root = base / area
        if not root.is_dir():
            continue
        allowed = ALLOWED[area]
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(base)
            if any(part.startswith(".") for part in relative.parts):
                continue
            if any(part in ("__pycache__", ".pytest_cache") for part in relative.parts):
                continue
            if _legacy(relative):
                continue
            if area == "ansible" and relative.parts[1] == "inventory":
                continue
            if path.name in allowed:
                continue
            problems.append(f"{relative}: definition in the instance; use instance/redemoinho.yaml")
    return problems


class InstanceVariablesOnly(unittest.TestCase):
    def test_unified_values_file_exists(self):
        if not INSTANCE.is_dir():
            self.skipTest("instância ausente")
        self.assertTrue(
            (INSTANCE / "redemoinho.yaml").is_file(),
            "a instância precisa da config unificada instance/redemoinho.yaml",
        )

    def test_instance_keeps_only_values(self):
        if not INSTANCE.is_dir():
            self.skipTest("instância ausente")
        problems = offenders(INSTANCE)
        self.assertEqual(
            problems,
            [],
            "\n".join(problems) + "\nO público é a definição; a instância guarda só valor "
            "(instance/redemoinho.yaml, inventário e o manifesto do NAS).",
        )

    def test_brake_rejects_a_per_stack_env(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            target = base / "services" / "web" / "site.env"
            target.parent.mkdir(parents=True)
            target.write_text("DOMAIN=example.test\n", encoding="utf-8")
            self.assertTrue(offenders(base))

    def test_brake_accepts_the_unified_config(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            inventory = base / "ansible" / "inventory" / "host_vars" / "nas" / "vars.yml"
            inventory.parent.mkdir(parents=True)
            inventory.write_text("nas_manifest_file: /tmp/deploy.yaml\n", encoding="utf-8")
            manifest = base / "hosts" / "nas" / "deploy.yaml"
            manifest.parent.mkdir(parents=True)
            manifest.write_text("version: 1\n", encoding="utf-8")
            self.assertEqual(offenders(base), [])


if __name__ == "__main__":
    unittest.main()
