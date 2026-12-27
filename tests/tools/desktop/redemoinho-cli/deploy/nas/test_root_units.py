"""Item 309: unit que roda como root nunca executa o checkout do `nas` (`/srv/redemoinho*`).

O checkout e do usuario `nas` e e puxado do GitHub: root executando script de la e root sem senha
para quem edita o script. O root so executa copia `root:root` instalada pelo deploy.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[6]
NAS = ROOT / "ansible" / "files" / "local-server"


def _manifest() -> dict:
    return yaml.safe_load((NAS / "deploy.example.yaml").read_text(encoding="utf-8")) or {}

CHECKOUT = re.compile(r"/srv/redemoinho")
EXEC = re.compile(r"^-?(Exec\w+)=(.*)$", re.MULTILINE)


def root_unit_violations(text: str) -> list[str]:
    """Linhas Exec* com caminho no checkout, se a unit roda como root (sem User= ou User=root)."""
    user = re.search(r"^User=(\S+)", text, re.MULTILINE)
    if user and user.group(1) != "root":
        return []
    return [
        f"{key}={value}"
        for key, value in EXEC.findall(text)
        if CHECKOUT.search(value)
    ]


class RootUnitTests(unittest.TestCase):
    def test_detector_flags_checkout_execstart(self) -> None:
        bad = "[Service]\nUser=root\nExecStart=/usr/bin/bash /srv/redemoinho/x.sh\n"
        self.assertEqual(len(root_unit_violations(bad)), 1)
        self.assertEqual(len(root_unit_violations("[Service]\nExecStart=/srv/redemoinho-extras/a.sh\n")), 1)
        self.assertEqual(len(root_unit_violations("[Service]\nUser=root\n-ExecStart=/bin/sh /srv/redemoinho/p.sh\n")), 1)
        self.assertEqual(root_unit_violations("[Service]\nUser=admin\nExecStart=/srv/redemoinho/x.sh\n"), [])
        ok = "[Service]\nUser=root\nExecStart=/usr/bin/bash /usr/local/lib/redemoinho/x.sh\n"
        self.assertEqual(root_unit_violations(ok), [])

    def test_system_units_of_manifest_do_not_exec_checkout(self) -> None:
        checked = 0
        for spec in _manifest().get("units") or []:
            if spec.get("scope") != "system":
                continue
            path = ROOT / str(spec.get("source", ""))
            if spec.get("repo") != "core" or not path.is_file():
                continue  # repo irmao (media): fora deste checkout
            checked += 1
            with self.subTest(unit=spec.get("name")):
                self.assertEqual(root_unit_violations(path.read_text(encoding="utf-8")), [])
        self.assertGreaterEqual(checked, 5)

    def test_backup_scripts_are_installed_root_owned(self) -> None:
        files = {f.get("dest"): f for f in _manifest().get("files") or []}
        unit = (ROOT / "services/local-server/backup/systemd/nas-backup.service").read_text(encoding="utf-8")
        for _, value in EXEC.findall(unit):
            script = value.split()[1]
            with self.subTest(script=script):
                spec = files[script]
                self.assertEqual((spec.get("owner"), spec.get("group"), spec.get("mode")), ("root", "root", "0755"))
        self.assertIn("/usr/local/lib/redemoinho/backup/compose.yaml", files)
        self.assertNotIn("/home/nas", unit.split("Environment=")[1].split("\n")[0])


if __name__ == "__main__":
    unittest.main()
