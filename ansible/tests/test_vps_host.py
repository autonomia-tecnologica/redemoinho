"""Role vps_host: estrutura estatica e, com ansible instalado, syntax-check, lista de tarefas por tag
e preflight reprovando variavel faltante. Nada conecta em maquina."""

from __future__ import annotations

import unittest

import yaml

import test_ansible as base

ROLE = base.ROLES / "vps_host"
TAGS = ("vps_config", "vps_derived", "vps_beszel", "vps_watch", "vps_backup")


class Structure(unittest.TestCase):
    def test_disabled_by_default_with_required_vars(self):
        data = yaml.safe_load((ROLE / "defaults" / "main.yml").read_text(encoding="utf-8"))
        self.assertIs(data["vps_host_enabled"], False)
        self.assertIn("vps_host_backup_pubkey", data["vps_host_required_vars"])
        for name in data["vps_host_required_vars"]:
            self.assertIn(name, data)
            self.assertEqual(data[name] if name not in ("vps_host_vpn_root", "vps_host_secrets_root") else "", "")

    def test_single_guarded_block_without_never(self):
        main = yaml.safe_load((ROLE / "tasks" / "main.yml").read_text(encoding="utf-8"))
        self.assertEqual(len(main), 1)
        self.assertIn("vps_host_enabled", main[0]["when"])
        self.assertTrue(main[0]["become"])
        self.assertNotIn("never", main[0]["tags"], "firewall e sshd nao sao deste role")

    def test_secret_tasks_use_no_log_and_no_real_values(self):
        text = (ROLE / "tasks" / "main.yml").read_text(encoding="utf-8")
        self.assertGreaterEqual(text.count("no_log: true"), 6)
        self.assertIn("community.sops.sops", text)
        self.assertNotIn("ansible-vault", text)

    def test_validates_sudoers_before_install(self):
        text = (ROLE / "tasks" / "main.yml").read_text(encoding="utf-8")
        self.assertEqual(text.count("validate: visudo -cf %s"), 2)

    def test_every_tag_is_used(self):
        text = (ROLE / "tasks" / "main.yml").read_text(encoding="utf-8")
        for tag in TAGS:
            self.assertIn(f"tags: [{tag}]", text)


@unittest.skipUnless(base.HAVE_ANSIBLE, "ansible-playbook nao instalado")
class Playbook(unittest.TestCase):
    inv = base.FIXTURES / "inv_vps_host.yml"

    def test_syntax_check(self):
        result = base.run(base.SITE, self.inv, "--syntax-check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_each_tag_lists_its_tasks_only(self):
        seen = {}
        for tag in TAGS:
            seen[tag] = base.task_names("vps_host", (tag,))
            self.assertTrue(seen[tag], tag)
        for a in TAGS:
            for b in TAGS:
                if a < b:
                    self.assertFalse(seen[a] & seen[b], f"{a}/{b}: tarefa repetida")

    def test_missing_required_var_fails_preflight_without_value(self):
        text = self.inv.read_text(encoding="utf-8").replace("vps_host_backup_pubkey: ssh-ed25519 AAAAexample nas-backup", "vps_host_backup_pubkey: CHANGEME")
        with base.tempfile.TemporaryDirectory() as tmp:
            inv = base.Path(tmp) / "inv.yml"
            inv.write_text(text, encoding="utf-8")
            result = base.run(base.SITE, inv)
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, out)
        self.assertIn("vps_host_backup_pubkey", out)


if __name__ == "__main__":
    unittest.main()
