"""Role `trusted_device_login` (root so por tarefa): estrutura estatica e execucao com systemctl e pacman de mentira."""

from __future__ import annotations

import os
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
from desktop_helpers import LOGIN, ROLES, ROOT, _inventory, _play  # noqa: E402


class LoginStructure(unittest.TestCase):
    """Estatico: o login nao depende do gamer, do grub nem do sunshine."""

    def defaults(self):
        return yaml.safe_load((ROLES / LOGIN / "defaults" / "main.yml").read_text(encoding="utf-8"))

    def test_defaults_and_required(self):
        data = self.defaults()
        self.assertIs(data["trusted_device_login_enabled"], False)
        self.assertIsInstance(data["trusted_device_login_required_vars"], list)
        self.assertTrue((ROLES / LOGIN / "tasks" / "required.yml").is_file())
        main = yaml.safe_load((ROLES / LOGIN / "tasks" / "main.yml").read_text(encoding="utf-8"))
        self.assertEqual(len(main), 1)
        self.assertEqual(sorted(main[0]["tags"]), ["login"])
        self.assertIn("trusted_device_login_enabled", main[0]["when"])

    def test_become_only_per_task(self):
        text = (ROLES / LOGIN / "tasks" / "main.yml").read_text(encoding="utf-8")
        self.assertNotRegex(text, r"(?m)^\s{4}become:")
        self.assertGreater(len(re.findall(r"(?m)^\s+become: true", text)), 3)

    def test_does_not_depend_on_gamer_grub_or_sunshine(self):
        for path in (ROLES / LOGIN).rglob("*.yml"):
            code = "\n".join(line for line in path.read_text(encoding="utf-8").lower().splitlines()
                             if not line.lstrip().startswith("#"))
            for word in ("gamer", "grub", "sunshine"):
                self.assertNotIn(word, code, f"{word} em {path}")

    def test_defaults_point_to_repo_files(self):
        data = self.defaults()
        self.assertEqual(data["trusted_device_login_manager"], "greetd.service")
        self.assertIn("sddm.service", data["trusted_device_login_replaces"])
        self.assertEqual(sorted(data["trusted_device_login_packages"]), ["cage", "gnome-keyring", "greetd", "greetd-regreet"])
        dests = {f["dest"] for f in data["trusted_device_login_files"]}
        for dest in ("/etc/greetd/config.toml", "/etc/greetd/regreet.toml", "/etc/greetd/regreet.css",
                     "/etc/greetd/wallpaper.png", "/etc/pam.d/greetd", "/usr/local/bin/redemoinho-sway",
                     "/usr/share/wayland-sessions/redemoinho-sway.desktop"):
            self.assertIn(dest, dests)
        for f in data["trusted_device_login_files"]:
            if not f["src"].startswith("brand/dist/"):  # dist e gerado pelo `redemoinho theme`
                self.assertTrue((ROOT / f["src"]).is_file(), f["src"])
        base_pkgs = (ROOT / "dotfiles/pkg/arch-base.txt").read_text().split()
        for pkg in data["trusted_device_login_packages"]:
            self.assertIn(pkg, base_pkgs)

    def test_greetd_config_runs_regreet_in_cage_as_greeter(self):
        text = (ROOT / "ansible/files/trusted-device/etc/greetd/config.toml").read_text(encoding="utf-8")
        self.assertIn('user = "greeter"', text)
        self.assertIn("cage", text)
        self.assertIn("regreet", text)

    def test_pam_unlocks_the_keyring(self):
        text = (ROOT / "ansible/files/trusted-device/etc/pam.d/greetd").read_text(encoding="utf-8")
        self.assertRegex(text, r"(?m)^auth\s+optional\s+pam_gnome_keyring\.so$")
        self.assertRegex(text, r"(?m)^session\s+optional\s+pam_gnome_keyring\.so auto_start$")

    def test_session_wrapper_uses_login_shell(self):
        path = ROOT / "ansible/files/trusted-device/bin/redemoinho-sway"
        self.assertIn("zsh --login", path.read_text(encoding="utf-8"))
        self.assertTrue(os.access(path, os.X_OK))
        desktop = (ROOT / "ansible/files/trusted-device/etc/wayland-sessions/redemoinho-sway.desktop").read_text(encoding="utf-8")
        self.assertIn("Exec=/usr/local/bin/redemoinho-sway", desktop)

    def test_no_literal_home_no_pause(self):
        for path in (ROLES / LOGIN).rglob("*.yml"):
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"/home/[a-z]", str(path))
            self.assertNotIn("ansible.builtin.pause", text)


@unittest.skipUnless(base.HAVE_ANSIBLE, "ansible-playbook nao instalado")
class LoginRun(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        (self.tmp / "home").mkdir()
        (self.tmp / "bin").mkdir()
        (self.tmp / "etc").mkdir()
        self.log = self.tmp / "calls.log"
        self.dest = self.tmp / "etc" / "greetd.toml"
        self.stub("pacman", "exit 0\n")
        self.stub_systemctl(sddm="enabled", greetd="enabled")

    def tearDown(self):
        self._tmp.cleanup()

    def stub(self, name: str, body: str) -> None:
        path = self.tmp / "bin" / name
        path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)

    def stub_systemctl(self, sddm: str, greetd: str) -> None:
        self.stub("systemctl", f'echo "systemctl $*" >> "{self.log}"\n'
                  'if [ "$1" = is-enabled ]; then\n'
                  f'  case "$2" in sddm.service) echo {sddm} ;; greetd.service) echo {greetd} ;; esac\n'
                  '  exit 0\nfi\nexit 0\n')

    def inventory(self) -> Path:
        return _inventory(self.tmp, [LOGIN], {
            "trusted_device_login_enabled": True,
            "trusted_device_login_files": [
                {"src": "ansible/files/trusted-device/etc/greetd/config.toml", "dest": str(self.dest), "mode": "0644"},
            ],
        })

    def run_play(self, inv: Path, *args: str) -> subprocess.CompletedProcess:
        return _play(self.tmp, inv, "-e", "ansible_become=false", *args)

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_syntax_check(self):
        result = self.run_play(self.inventory(), "--syntax-check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_switch_disables_sddm_and_enables_greetd_without_start(self):
        result = self.run_play(self.inventory(), "--tags", "login")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(self.dest.is_file())
        calls = self.calls()
        self.assertIn("systemctl disable sddm.service", calls)
        self.assertIn("systemctl enable --force greetd.service", calls)
        self.assertLess(calls.index("systemctl disable sddm.service"),
                        calls.index("systemctl enable --force greetd.service"))
        self.assertFalse(any(" start" in c or "restart" in c or "stop" in c for c in calls), calls)

    def test_skips_disable_when_sddm_is_not_enabled(self):
        self.stub_systemctl(sddm="disabled", greetd="enabled")
        result = self.run_play(self.inventory(), "--tags", "login")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("systemctl disable sddm.service", self.calls())
        self.assertIn("systemctl enable --force greetd.service", self.calls())

    def test_fails_when_greetd_does_not_end_up_enabled(self):
        self.stub_systemctl(sddm="disabled", greetd="disabled")
        result = self.run_play(self.inventory(), "--tags", "login")
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_fails_closed_without_packages(self):
        self.stub("pacman", "exit 1\n")
        result = self.run_play(self.inventory(), "--tags", "login")
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, out)
        self.assertIn("Faltam pacotes do login", out)
        self.assertFalse(self.dest.exists())
        self.assertFalse(any("greetd" in c for c in self.calls()), self.calls())

    def test_fails_when_a_source_file_is_missing(self):
        inv = self.inventory()
        data = yaml.safe_load(inv.read_text())
        data["all"]["hosts"]["desktop"]["trusted_device_login_files"].append(
            {"src": "brand/dist/nao-gerado.css", "dest": str(self.tmp / "etc" / "x.css"), "mode": "0644"})
        inv.write_text(yaml.safe_dump(data), encoding="utf-8")
        result = self.run_play(inv, "--tags", "login")
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, out)
        self.assertIn("redemoinho theme", out)
        self.assertFalse(self.dest.exists())

    def test_tag_of_a_role_outside_the_features_fails_instead_of_doing_nothing(self):
        result = self.run_play(self.inventory(), "--tags", "system")
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, out)
        self.assertIn("nenhum role", out)
        self.assertIn("trusted_device_system", out)

    def test_unknown_tag_says_no_role_declares_it(self):
        result = self.run_play(self.inventory(), "--tags", "tag-que-ninguem-tem")
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, out)
        self.assertIn("Nenhum role do repo declara essa tag", out)

    def test_check_mode_writes_nothing(self):
        result = self.run_play(self.inventory(), "--check", "--tags", "login")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(self.dest.exists())


if __name__ == "__main__":
    unittest.main()
