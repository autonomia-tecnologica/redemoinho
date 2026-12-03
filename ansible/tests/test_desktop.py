"""Roles `desktop_*`: estrutura (estatica) e execucao real em HOME temporario, conexao local, sem
root, sem rede. Pula a parte dinamica sem `ansible-playbook`."""

from __future__ import annotations

import json
import re
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ansible as base  # noqa: E402

ROOT = base.ANSIBLE.parent
ROLES = base.ROLES
DESKTOP_ROLES = ("desktop_packages", "desktop_dotfiles", "desktop_theme", "desktop_services", "desktop_secrets")


def _inventory(tmp: Path, features: list[str], extra: dict) -> Path:
    data = {
        "all": {
            "vars": {"redemoinho_instance_marker": "teste"},
            "hosts": {
                "desktop": {
                    "ansible_connection": "local",
                    "redemoinho_features": features,
                    "desktop_home": str(tmp / "home"),
                    "desktop_checkout": str(ROOT),
                    **extra,
                }
            },
        }
    }
    path = tmp / "inv.yml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def _play(tmp: Path, inventory: Path, *args: str) -> subprocess.CompletedProcess:
    env = base._env(str(tmp / "ans"))
    env.update(HOME=str(tmp / "home"), PATH=f"{tmp / 'bin'}:{os.environ['PATH']}")
    return subprocess.run(
        [*base._command(), "-i", str(inventory), str(base.SITE), *args],
        capture_output=True, text=True, env=env, cwd=tmp, timeout=180,
    )


class Structure(unittest.TestCase):
    def test_defaults_disabled_with_required_vars(self):
        for role in DESKTOP_ROLES:
            data = yaml.safe_load((ROLES / role / "defaults" / "main.yml").read_text(encoding="utf-8"))
            self.assertIs(data[f"{role}_enabled"], False, role)
            self.assertIsInstance(data[f"{role}_required_vars"], list, role)
            self.assertTrue((ROLES / role / "tasks" / "required.yml").is_file(), role)
            main = yaml.safe_load((ROLES / role / "tasks" / "main.yml").read_text(encoding="utf-8"))
            self.assertEqual(len(main), 1, role)
            self.assertIn(f"{role}_enabled", main[0]["when"], role)

    def test_privilege_only_on_marked_task_of_packages(self):
        for role in DESKTOP_ROLES:
            text = (ROLES / role / "tasks" / "main.yml").read_text(encoding="utf-8")
            if role == "desktop_packages":
                self.assertEqual(len(re.findall(r"(?m)^\s+become: true", text)), 1)
            else:
                self.assertNotRegex(text, r"(?m)^\s+become:", role)

    def test_secrets_use_no_log_and_sops(self):
        text = (ROLES / "desktop_secrets" / "tasks" / "main.yml").read_text(encoding="utf-8")
        self.assertEqual(text.count("no_log: true"), 2)
        self.assertIn("community.sops.sops", text)
        self.assertNotIn("vault", text.lower())

    def test_tags_present(self):
        wanted = {
            "desktop_packages": "packages", "desktop_theme": "theme",
            "desktop_services": "services", "desktop_secrets": "secrets",
        }
        for role, tag in wanted.items():
            main = yaml.safe_load((ROLES / role / "tasks" / "main.yml").read_text(encoding="utf-8"))
            self.assertIn(tag, main[0]["tags"], role)
        text = (ROLES / "desktop_dotfiles" / "tasks" / "main.yml").read_text(encoding="utf-8")
        for tag in ("zshrc", "ui", "dotfiles"):
            self.assertIn(f"tags: [{tag}]", text)

    def test_no_real_value_in_desktop_roles(self):
        for role in DESKTOP_ROLES:
            for path in (ROLES / role).rglob("*.yml"):
                text = path.read_text(encoding="utf-8")
                self.assertNotRegex(text, r"/home/[a-z]", str(path))
                self.assertNotRegex(text, r"age1[0-9a-z]{20}", str(path))


@unittest.skipUnless(base.HAVE_ANSIBLE, "ansible-playbook nao instalado")
class Run(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        (self.tmp / "home").mkdir()
        (self.tmp / "bin").mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def stub(self, name: str, body: str) -> None:
        path = self.tmp / "bin" / name
        path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)

    def test_syntax_check(self):
        inv = _inventory(self.tmp, list(DESKTOP_ROLES), {})
        result = _play(self.tmp, inv, "--syntax-check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_missing_required_var_fails_preflight(self):
        inv = _inventory(self.tmp, ["desktop_packages"], {"desktop_packages_enabled": True})
        result = _play(self.tmp, inv)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("desktop_packages_files", result.stdout + result.stderr)

    def test_zshrc_links_idempotent_and_check_changes_nothing(self):
        inv = _inventory(self.tmp, ["desktop_dotfiles"], {"desktop_dotfiles_enabled": True})
        home = self.tmp / "home"
        check = _play(self.tmp, inv, "--check", "--tags", "zshrc")
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        self.assertFalse((home / ".zshrc").exists())
        first = _play(self.tmp, inv, "--tags", "zshrc")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertTrue((home / ".zshrc").is_symlink())
        second = _play(self.tmp, inv, "--tags", "zshrc")
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertRegex(second.stdout, r"changed=0\b")

    def test_missing_prefix_is_not_an_error(self):
        inv = _inventory(
            self.tmp, ["desktop_dotfiles"],
            {"desktop_dotfiles_enabled": True, "desktop_dotfiles_ui": [".config/nao-existe"]},
        )
        result = _play(self.tmp, inv, "--tags", "ui")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_packages_installs_only_missing_and_check_does_not_run_pacman_s(self):
        log = self.tmp / "pacman.log"
        self.stub("pacman", f'echo "$@" >> {log}\n[ "$1" = "-T" ] && {{ echo faltando-um; exit 127; }}\nexit 0\n')
        lista = self.tmp / "lista.txt"
        lista.write_text("# comentario\nfaltando-um\n\nvim  # inline\n", encoding="utf-8")
        inv = _inventory(
            self.tmp, ["desktop_packages"],
            {"desktop_packages_enabled": True, "desktop_packages_files": [str(lista)]},
        )
        result = _play(self.tmp, inv, "--check", "--tags", "packages")
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, out)
        self.assertIn("faltando-um", out)
        calls = log.read_text().splitlines()
        self.assertTrue(all(c.startswith("-T") for c in calls), calls)
        self.assertIn("-T faltando-um vim", calls[0])

    def test_theme_applies_once_per_tokens_hash(self):
        marker = self.tmp / "theme.ran"
        self.stub("redemoinho", f'echo "$@" >> {marker}\n')
        tokens = self.tmp / "tokens.json"
        tokens.write_text(json.dumps({"a": 1}), encoding="utf-8")
        inv = _inventory(
            self.tmp, ["desktop_theme"],
            {"desktop_theme_enabled": True, "desktop_theme_tokens": str(tokens), "desktop_theme_reload": False},
        )
        for _ in range(2):
            result = _play(self.tmp, inv, "--tags", "theme")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(marker.read_text().splitlines(), ["theme --no-reload"])
        tokens.write_text(json.dumps({"a": 2}), encoding="utf-8")
        _play(self.tmp, inv, "--tags", "theme")
        self.assertEqual(len(marker.read_text().splitlines()), 2)



FIREWALL = "desktop_firewall"
FIREWALL_VARS = {
    "desktop_firewall_enabled": True,
    "desktop_firewall_lan_net": "192.0.2.0/24",
    "desktop_firewall_confirm_timeout": 2,
    "desktop_firewall_revert_secs": 120,
}


class FirewallStructure(unittest.TestCase):
    """Estatico: role do firewall do desktop (sem reusar o `firewall` da VPS)."""

    def main(self) -> list:
        return yaml.safe_load((ROLES / FIREWALL / "tasks" / "main.yml").read_text(encoding="utf-8"))

    def test_defaults_disabled_and_lan_net_required(self):
        data = yaml.safe_load((ROLES / FIREWALL / "defaults" / "main.yml").read_text(encoding="utf-8"))
        self.assertIs(data["desktop_firewall_enabled"], False)
        self.assertEqual(data["desktop_firewall_required_vars"], ["desktop_firewall_lan_net"])
        self.assertEqual(data["desktop_firewall_lan_net"], "", "valor da casa nunca no publico")
        self.assertTrue((ROLES / FIREWALL / "tasks" / "required.yml").is_file())
        main = self.main()
        self.assertEqual(len(main), 1)
        self.assertIn("desktop_firewall_enabled", main[0]["when"])

    def test_dangerous_block_has_never_and_firewall_tags(self):
        self.assertEqual(sorted(self.main()[0]["tags"]), ["firewall", "never"])

    def test_root_only_per_task_and_only_where_needed(self):
        text = (ROLES / FIREWALL / "tasks" / "main.yml").read_text(encoding="utf-8")
        self.assertNotRegex(text, r"(?m)^\s{4}become:", "become no bloco inteiro")
        self.assertNotRegex(text, r"(?m)^\s+become: true\n\s+ansible\.builtin\.(debug|wait_for)")

    def test_nft_check_before_every_write_to_etc(self):
        tasks = self.main()[0]["block"]
        names = [t.get("name", "") for t in tasks]
        for dest in ("desktop_firewall_lan_file", "desktop_firewall_conf"):
            copies = [t for t in tasks if "ansible.builtin.copy" in t and dest in t["ansible.builtin.copy"]["dest"]]
            self.assertEqual(len(copies), 1, dest)
            self.assertEqual(copies[0]["ansible.builtin.copy"]["validate"], "nft -c -f %s")
        self.assertTrue(names)

    def test_order_arm_before_load_and_confirm_before_enable(self):
        text = (ROLES / FIREWALL / "tasks" / "main.yml").read_text(encoding="utf-8")
        order = [text.index(k) for k in (
            "systemd-run", "argv: [nft, -f", "wait_for:", "argv: [systemctl, enable, nftables]",
        )]
        self.assertEqual(order, sorted(order))
        disarm = text.index("Reversor cancelado (confirmado)")
        self.assertLess(text.index("wait_for:"), disarm)
        self.assertLess(disarm, order[-1])

    def test_no_interactive_pause_and_no_literal_lan(self):
        text = (ROLES / FIREWALL / "tasks" / "main.yml").read_text(encoding="utf-8")
        self.assertNotIn("ansible.builtin.pause", text)
        self.assertNotRegex(text, r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
        self.assertNotIn("/home/", text)

    def test_confirm_timeout_must_be_below_revert(self):
        text = (ROLES / FIREWALL / "tasks" / "main.yml").read_text(encoding="utf-8")
        self.assertIn("desktop_firewall_confirm_timeout | int < desktop_firewall_revert_secs | int", text)


@unittest.skipUnless(base.HAVE_ANSIBLE, "ansible-playbook nao instalado")
class FirewallRun(unittest.TestCase):
    """Roda o role com nft, systemd-run e systemctl de mentira num HOME temporario (sem root)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        (self.tmp / "home").mkdir()
        (self.tmp / "bin").mkdir()
        self.log = self.tmp / "calls.log"
        self.conf = self.tmp / "etc" / "nftables.conf"
        self.lan = self.tmp / "etc" / "nftables-lan.nft"
        self.state = self.tmp / "state"
        self.confirm = self.tmp / "home" / ".local" / "state" / "redemoinho" / "firewall-confirmar"
        self.conf.parent.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def stub(self, name: str, body: str) -> None:
        path = self.tmp / "bin" / name
        path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)

    def stubs(self, confirm: bool) -> None:
        touch = f'touch "{self.confirm}"' if confirm else ":"
        self.stub("nft", (
            f'echo "nft $*" >> "{self.log}"\n'
            'case "$*" in *"-c -f"*) grep -q INVALID "$3" && exit 1 ;; esac\n'
            'case "$*" in *list*) exit 1 ;; esac\n'
            f'case "$*" in "-f {self.conf}") {touch} ;; esac\n'
            "exit 0\n"
        ))
        self.stub("systemd-run", f'echo "systemd-run $*" >> "{self.log}"\n')
        self.stub("systemctl", f'echo "systemctl $*" >> "{self.log}"\n')

    def inventory(self, extra: dict | None = None) -> Path:
        values = {
            **FIREWALL_VARS,
            "desktop_firewall_lan_file": str(self.lan),
            "desktop_firewall_conf": str(self.conf),
            "desktop_firewall_src": str(ROOT / "hosts" / "desktop" / "etc" / "nftables.conf"),
            "desktop_firewall_state_dir": str(self.state),
            "desktop_firewall_prev": str(self.state / "anterior.nft"),
            "desktop_firewall_confirm_file": str(self.confirm),
            **(extra or {}),
        }
        return _inventory(self.tmp, [FIREWALL], values)

    def run_play(self, inv: Path, *args: str) -> subprocess.CompletedProcess:
        return _play(self.tmp, inv, "-e", "ansible_become=false", *args)

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_syntax_check(self):
        result = self.run_play(self.inventory(), "--syntax-check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_missing_lan_net_fails_preflight_naming_only_the_var(self):
        self.stubs(confirm=True)
        result = self.run_play(self.inventory({"desktop_firewall_lan_net": ""}), "--tags", "firewall")
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("desktop_firewall_lan_net", out)

    def test_check_mode_writes_nothing_and_arms_nothing(self):
        self.stubs(confirm=True)
        result = self.run_play(self.inventory(), "--check", "--tags", "firewall")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(self.conf.exists())
        self.assertFalse(self.lan.exists())
        self.assertEqual([c for c in self.calls() if not c.startswith("nft -c")], [])

    def test_confirmed_path_arms_loads_disarms_and_enables(self):
        self.stubs(confirm=True)
        result = self.run_play(self.inventory(), "--tags", "firewall")
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, out)
        self.assertIn("define lan_net = 192.0.2.0/24", self.lan.read_text())
        self.assertTrue(self.conf.is_file())
        calls = self.calls()
        arm = next(i for i, c in enumerate(calls) if c.startswith("systemd-run"))
        load = calls.index(f"nft -f {self.conf}")
        disarm = max(i for i, c in enumerate(calls) if c.startswith("systemctl stop desktop-firewall-revert"))
        enable = calls.index("systemctl enable nftables")
        self.assertLess(arm, load)
        self.assertLess(load, disarm)
        self.assertLess(disarm, enable)
        self.assertIn("--on-active=120", calls[arm])
        self.assertFalse(self.confirm.exists(), "sentinela consumida")

    def test_no_confirmation_fails_and_leaves_revert_armed(self):
        self.stubs(confirm=False)
        result = self.run_play(self.inventory(), "--tags", "firewall")
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, out)
        self.assertIn("O reversor desfaz", out)
        calls = self.calls()
        arm = next(i for i, c in enumerate(calls) if c.startswith("systemd-run"))
        self.assertFalse(any(c.startswith("systemctl stop desktop-firewall-revert") for c in calls[arm:]))
        self.assertNotIn("systemctl enable nftables", calls)

    def test_invalid_rules_are_not_copied_over_etc(self):
        self.stubs(confirm=True)
        bad = self.tmp / "bad.nft"
        bad.write_text("INVALID\n", encoding="utf-8")
        result = self.run_play(self.inventory({"desktop_firewall_src": str(bad)}), "--tags", "firewall")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.conf.exists(), "nft -c reprovou: nada foi trocado")
        self.assertFalse(any(c.startswith("systemd-run") for c in self.calls()))

    def test_confirm_timeout_not_below_revert_fails_early(self):
        self.stubs(confirm=True)
        result = self.run_play(
            self.inventory({"desktop_firewall_confirm_timeout": 200}), "--tags", "firewall")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.conf.exists())

if __name__ == "__main__":
    unittest.main()
