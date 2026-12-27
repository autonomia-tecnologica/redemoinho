"""Role `trusted_device_system` (root so por tarefa): estrutura estatica e execucao com systemctl de mentira."""

from __future__ import annotations

import grp
import os
import pwd
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ansible as base  # noqa: E402
from desktop_helpers import ROLES, ROOT, SYSTEM, _inventory, _play  # noqa: E402


class SystemStructure(unittest.TestCase):
    """Estatico: role do sistema do desktop (root so por tarefa)."""

    def test_defaults_and_required(self):
        data = yaml.safe_load((ROLES / SYSTEM / "defaults" / "main.yml").read_text(encoding="utf-8"))
        self.assertIs(data["trusted_device_system_enabled"], False)
        self.assertIsInstance(data["trusted_device_system_required_vars"], list)
        self.assertTrue((ROLES / SYSTEM / "tasks" / "required.yml").is_file())
        main = yaml.safe_load((ROLES / SYSTEM / "tasks" / "main.yml").read_text(encoding="utf-8"))
        self.assertEqual(len(main), 1)
        self.assertEqual(sorted(main[0]["tags"]), ["system"])
        self.assertIn("trusted_device_system_enabled", main[0]["when"])

    def test_become_only_per_task(self):
        text = (ROLES / SYSTEM / "tasks" / "main.yml").read_text(encoding="utf-8")
        self.assertNotRegex(text, r"(?m)^\s{4}become:")
        self.assertGreater(len(re.findall(r"(?m)^\s+become: true", text)), 3)

    def test_grub_only_writes_and_warns(self):
        text = (ROLES / SYSTEM / "tasks" / "main.yml").read_text(encoding="utf-8")
        self.assertIn("grub-mkconfig -o /boot/grub/grub.cfg", text)
        self.assertNotIn("grub-mkconfig\", ", text)
        self.assertNotRegex(text, r"ansible\.builtin\.command:\s*\n\s+argv:\s*\[grub")

    def test_no_literal_home_no_pause(self):
        for path in (ROLES / SYSTEM).rglob("*.yml"):
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"/home/[a-z]", str(path))
            self.assertNotIn("ansible.builtin.pause", text)


@unittest.skipUnless(base.HAVE_ANSIBLE, "ansible-playbook nao instalado")
class SystemRun(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        (self.tmp / "home").mkdir()
        (self.tmp / "bin").mkdir()
        self.log = self.tmp / "calls.log"
        self.stub("systemctl", f'echo "systemctl $*" >> "{self.log}"\n')
        self.unit = self.tmp / "etc" / "gamer-session.service"
        self.grub = self.tmp / "etc" / "grub"
        self.wrapper = self.tmp / "bin" / "gamer-session"
        self.gamer = self.tmp / "gamer"
        self.user = pwd.getpwuid(os.getuid()).pw_name
        self.group = grp.getgrgid(os.getgid()).gr_name
        for pasta in (self.unit.parent, self.grub.parent, self.gamer):
            pasta.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self._tmp.cleanup()

    def stub(self, name: str, body: str) -> None:
        path = self.tmp / "bin" / name
        path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)

    def inventory(self, user: str | None = None) -> Path:
        return _inventory(self.tmp, [SYSTEM], {
            "trusted_device_system_enabled": True,
            "desktop_system_login_manager": "",
            "trusted_device_system_gamer_user": user or self.user,
            "trusted_device_system_gamer_group": self.group,
            "trusted_device_system_gamer_home": str(self.gamer),
            "trusted_device_system_units": [{"src": "ansible/files/trusted-device/systemd/gamer-session.service",
                                      "dest": str(self.unit), "enable": True}],
            "trusted_device_system_files": [
                {"src": "ansible/files/trusted-device/etc/default/grub", "dest": str(self.grub), "mode": "0644", "grub": True},
                {"src": "dotfiles/home/.local/bin/gamer-session", "dest": str(self.wrapper), "mode": "0755"},
            ],
            "trusted_device_system_gamer_units": [{"src": "ansible/files/trusted-device/systemd/sunshine.service",
                                            "dest": str(self.gamer / ".config/systemd/user/sunshine.service")}],
            "trusted_device_system_gamer_files": [
                {"src": "ansible/files/trusted-device/etc/sunshine/sunshine.conf", "dest": str(self.gamer / ".config/sunshine/sunshine.conf")},
            ],
        })

    def run_play(self, inv: Path, *args: str) -> subprocess.CompletedProcess:
        return _play(self.tmp, inv, "-e", "ansible_become=false", *args)

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_syntax_check(self):
        result = self.run_play(self.inventory(), "--syntax-check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_missing_gamer_user_fails_and_writes_nothing(self):
        result = self.run_play(self.inventory("usuario-que-nao-existe-xyz"), "--tags", "system")
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, out)
        self.assertIn("nao existe", out)
        self.assertFalse(self.unit.exists())

    def test_applies_units_files_gamer_and_enables_without_start(self):
        result = self.run_play(self.inventory(), "--tags", "system")
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, out)
        self.assertTrue(self.unit.is_file())
        self.assertTrue(self.grub.is_file())
        self.assertTrue(self.wrapper.is_file())
        self.assertTrue((self.gamer / ".config/sunshine/sunshine.conf").is_file())
        self.assertTrue((self.gamer / ".config/systemd/user/sunshine.service").is_file())
        self.assertIn("grub-mkconfig", out)
        calls = self.calls()
        self.assertIn("systemctl daemon-reload", calls)
        self.assertIn("systemctl enable gamer-session.service", calls)
        self.assertFalse(any("start" in c or "restart" in c for c in calls), calls)

    def test_second_run_does_not_reload_units(self):
        inv = self.inventory()
        self.assertEqual(self.run_play(inv, "--tags", "system").returncode, 0)
        self.log.unlink()
        result = self.run_play(inv, "--tags", "system")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("systemctl daemon-reload", self.calls())
        self.assertNotIn("grub-mkconfig", result.stdout)

    def test_check_mode_writes_nothing(self):
        result = self.run_play(self.inventory(), "--check", "--tags", "system")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(self.unit.exists())
        self.assertFalse(self.grub.exists())
        self.assertFalse(self.wrapper.exists())


if __name__ == "__main__":
    unittest.main()
