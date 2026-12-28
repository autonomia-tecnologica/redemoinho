"""Role `trusted_device_firewall`: estrutura estatica e execucao com nft e systemd de mentira, sem root."""

from __future__ import annotations

import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ansible as base  # noqa: E402
from desktop_helpers import ROLES, ROOT, _inventory, _play  # noqa: E402

FIREWALL = "trusted_device_firewall"
FIREWALL_VARS = {
    "trusted_device_firewall_enabled": True,
    "trusted_device_firewall_lan_net": "192.0.2.0/24",
    "trusted_device_firewall_confirm_timeout": 2,
    "trusted_device_firewall_revert_secs": 120,
}


class FirewallStructure(unittest.TestCase):
    """Estatico: role do firewall do desktop (sem reusar o `firewall` da VPS)."""

    def main(self) -> list:
        return yaml.safe_load((ROLES / FIREWALL / "tasks" / "main.yml").read_text(encoding="utf-8"))

    def test_defaults_disabled_and_lan_net_required(self):
        data = yaml.safe_load((ROLES / FIREWALL / "defaults" / "main.yml").read_text(encoding="utf-8"))
        self.assertIs(data["trusted_device_firewall_enabled"], False)
        self.assertEqual(data["trusted_device_firewall_required_vars"], ["trusted_device_firewall_lan_net"])
        self.assertEqual(data["trusted_device_firewall_lan_net"], "", "valor da casa nunca no publico")
        self.assertTrue((ROLES / FIREWALL / "tasks" / "required.yml").is_file())
        main = self.main()
        self.assertEqual(len(main), 1)
        self.assertIn("trusted_device_firewall_enabled", main[0]["when"])

    def test_firewall_block_has_only_firewall_tag(self):
        self.assertEqual(sorted(self.main()[0]["tags"]), ["firewall"])

    def test_root_only_per_task_and_only_where_needed(self):
        text = (ROLES / FIREWALL / "tasks" / "main.yml").read_text(encoding="utf-8")
        self.assertNotRegex(text, r"(?m)^\s{4}become:", "become no bloco inteiro")
        self.assertNotRegex(text, r"(?m)^\s+become: true\n\s+ansible\.builtin\.(debug|wait_for)")

    def test_nft_check_before_every_write_to_etc(self):
        tasks = self.main()[0]["block"]
        names = [t.get("name", "") for t in tasks]
        for dest in ("trusted_device_firewall_lan_file", "trusted_device_firewall_conf"):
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
        self.assertIn("trusted_device_firewall_confirm_timeout | int < trusted_device_firewall_revert_secs | int", text)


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
            "trusted_device_firewall_lan_file": str(self.lan),
            "trusted_device_firewall_conf": str(self.conf),
            "trusted_device_firewall_src": str(ROOT / "ansible" / "files" / "trusted-device" / "etc" / "nftables.conf"),
            "trusted_device_firewall_state_dir": str(self.state),
            "trusted_device_firewall_prev": str(self.state / "anterior.nft"),
            "trusted_device_firewall_confirm_file": str(self.confirm),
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
        result = self.run_play(self.inventory({"trusted_device_firewall_lan_net": ""}), "--tags", "firewall")
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("trusted_device_firewall_lan_net", out)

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
        result = self.run_play(self.inventory({"trusted_device_firewall_src": str(bad)}), "--tags", "firewall")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.conf.exists(), "nft -c reprovou: nada foi trocado")
        self.assertFalse(any(c.startswith("systemd-run") for c in self.calls()))

    def test_confirm_timeout_not_below_revert_fails_early(self):
        self.stubs(confirm=True)
        result = self.run_play(
            self.inventory({"trusted_device_firewall_confirm_timeout": 200}), "--tags", "firewall")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.conf.exists())


if __name__ == "__main__":
    unittest.main()
