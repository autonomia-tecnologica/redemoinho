"""Item 309: unit que roda como root nunca executa o checkout do `nas` (`/srv/redemoinho*`).

O checkout e do usuario `nas` e e puxado do GitHub: root executando script de la e root sem senha
para quem edita o script. O root so executa copia `root:root` instalada pelo deploy.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
NAS = ROOT / "ansible" / "files" / "nas"
sys.path.insert(0, str(ROOT / "tools" / "deploy-kit"))

from deploy_kit.manifest import load_manifest  # noqa: E402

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
        self.assertEqual(len(root_unit_violations("[Service]\nExecStart=/srv/redemoinho-media/a.sh\n")), 1)
        self.assertEqual(len(root_unit_violations("[Service]\nUser=root\n-ExecStart=/bin/sh /srv/redemoinho/p.sh\n")), 1)
        self.assertEqual(root_unit_violations("[Service]\nUser=nas\nExecStart=/srv/redemoinho/x.sh\n"), [])
        ok = "[Service]\nUser=root\nExecStart=/usr/bin/bash /usr/local/lib/redemoinho/x.sh\n"
        self.assertEqual(root_unit_violations(ok), [])

    def test_system_units_of_manifest_do_not_exec_checkout(self) -> None:
        manifest = load_manifest(NAS / "deploy.example.yaml", base=ROOT)
        checked = 0
        for spec in manifest.units:
            if spec.scope != "system":
                continue
            path = ROOT / spec.source
            if spec.repo.name != "core" or not path.is_file():
                continue  # repo irmao (media): fora deste checkout
            checked += 1
            with self.subTest(unit=spec.name):
                self.assertEqual(root_unit_violations(path.read_text(encoding="utf-8")), [])
        self.assertGreaterEqual(checked, 5)

    def test_backup_scripts_are_installed_root_owned(self) -> None:
        manifest = load_manifest(NAS / "deploy.example.yaml", base=ROOT)
        files = {f.dest: f for f in manifest.files}
        unit = (ROOT / "services/backup/systemd/nas-backup.service").read_text(encoding="utf-8")
        for _, value in EXEC.findall(unit):
            script = value.split()[1]
            with self.subTest(script=script):
                spec = files[script]
                self.assertEqual((spec.owner, spec.group, spec.mode), ("root", "root", "0755"))
        self.assertIn("/usr/local/lib/redemoinho/backup/compose.yaml", files)
        self.assertNotIn("/home/exemplo", unit.split("Environment=")[1].split("\n")[0])


if __name__ == "__main__":
    unittest.main()
