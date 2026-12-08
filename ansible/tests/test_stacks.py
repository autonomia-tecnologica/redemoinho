"""Role stacks: o restart por mudanca de config passa o INFRA correto ao config-restart.sh.

O config-restart.sh herdou INFRA=/srv/infra do deploy legado (deploy.sh); o deploy pelo
Ansible usa stacks_src_dir (vps_infra, /srv/redemoinho/ansible/files/vps). Sem o override de
environment, o script compara o hash de policy.hujson no caminho errado e nunca reinicia
o Headscale quando a policy muda, então a policy nova nao entra. Nada conecta em maquina.
"""

from __future__ import annotations

import unittest

import yaml

import test_ansible as base

ROLE = base.ROLES / "stacks"


class RestartConfig(unittest.TestCase):
    def _restart_task(self):
        main = yaml.safe_load((ROLE / "tasks" / "main.yml").read_text(encoding="utf-8"))
        for entry in main:
            tasks = entry.get("block", []) if isinstance(entry, dict) else []
            for task in tasks:
                if task.get("name", "").startswith("Reinicio por mudanca de config"):
                    return task
        self.fail("tarefa 'Reinicio por mudanca de config' nao achada")

    def test_restart_passes_infra_from_stacks_src_dir(self):
        task = self._restart_task()
        env = task.get("environment", {})
        self.assertEqual(env.get("INFRA"), "{{ stacks_src_dir }}")

    def test_restart_infra_is_not_the_legacy_path(self):
        task = self._restart_task()
        env = task.get("environment", {})
        self.assertNotIn("/srv/infra", env.get("INFRA", ""))
        self.assertIn("stacks_src_dir", env.get("INFRA", ""))

    def test_restart_passes_tailnet_ip_for_authelia_health(self):
        task = self._restart_task()
        env = task.get("environment", {})
        # O Authelia do compose escuta só no IP da tailnet; o health em 127.0.0.1:9091 falha.
        self.assertIn("VPS_TAILNET_IP", env.get("VPS_TAILNET_IP", ""))

    def test_restart_guarded_by_script_and_check_mode(self):
        task = self._restart_task()
        self.assertIn("stacks_config_restart_script | length > 0", task["when"])
        self.assertIn("not ansible_check_mode", task["when"])


if __name__ == "__main__":
    unittest.main()
