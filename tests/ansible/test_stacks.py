"""Role stacks: o restart por mudanca de config passa o INFRA correto ao config-restart.sh.

O config-restart.sh herdou INFRA=/srv/infra do deploy legado (deploy.sh); o deploy pelo
Ansible usa stacks_src_dir (border_server_infra, /srv/redemoinho/ansible/files/border-server). Sem o override de
environment, o script compara o hash de policy.hujson no caminho errado e nunca reinicia
o Headscale quando a policy muda, então a policy nova nao entra. Nada conecta em maquina.
"""

from __future__ import annotations

import unittest

import yaml

import test_ansible as base

ROLE = base.ROLES / "stacks"


class ConvergeOrFail(unittest.TestCase):
    """O deploy tenta todas as stacks e so termina sem erro quando o estado do repo esta de pe."""

    def _tasks(self):
        main = yaml.safe_load((ROLE / "tasks" / "main.yml").read_text(encoding="utf-8"))
        return [task for entry in main for task in entry.get("block", [])]

    def test_a_failing_up_does_not_stop_the_other_stacks_or_the_restart(self):
        up = next(t for t in self._tasks() if t.get("name") == "Compose up, na ordem declarada")
        self.assertIs(up.get("ignore_errors"), True)

    def test_the_run_ends_failing_once_and_names_every_stack_not_up(self):
        names = [t.get("name") for t in self._tasks()]
        final = names.index("Falha unica com todas as stacks que nao subiram")
        self.assertGreater(final, names.index("Reinicio por mudanca de config (o Headscale le a config so na subida)"))
        task = self._tasks()[final]
        self.assertIn("stacks_up.results", task["ansible.builtin.fail"]["msg"])
        self.assertEqual(final, len(names) - 1)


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

    def test_up_passes_the_nas_tailnet_ip_for_the_auth_relay(self):
        """arch-328: o Caddy da VPS repassa o auth. ao Authelia do NAS; o compose exige LOCAL_SERVER_TAILNET_IP."""
        text = (ROLE / "tasks" / "main.yml").read_text(encoding="utf-8")
        self.assertIn('LOCAL_SERVER_TAILNET_IP: "{{ border_server_local_server_tailnet_ip', text)

    def test_restart_guarded_by_script_and_check_mode(self):
        task = self._restart_task()
        self.assertIn("stacks_config_restart_script | length > 0", task["when"])
        self.assertIn("not ansible_check_mode", task["when"])


class Catalog(unittest.TestCase):
    """A borda e definicao de servico: compose em services/border-server/edge, nao em ansible/files."""

    def catalog(self) -> dict:
        data = yaml.safe_load((ROLE / "defaults" / "main.yml").read_text(encoding="utf-8"))
        return data["stacks_catalog"]

    def test_edge_services_use_the_compose_in_services(self):
        catalog = self.catalog()
        for name in ("caddy", "headscale", "beszel"):
            with self.subTest(stack=name):
                self.assertEqual(catalog[name]["compose"], "../../../services/border-server/edge/compose.yaml")

    def test_the_vps_is_only_a_vpn_gateway(self):
        """arch-328: sem Authelia, Redis nem a página apps no catálogo da VPS."""
        catalog = self.catalog()
        self.assertEqual(set(catalog), {"caddy", "headscale", "beszel"})
        services = {svc for stack in catalog.values() for svc in stack["services"]}
        self.assertEqual(services, {"caddy", "headscale", "beszel-agent"})

    def test_no_stack_points_at_a_compose_in_ansible_host(self):
        for name, stack in self.catalog().items():
            with self.subTest(stack=name):
                self.assertNotIn("host/compose.yaml", stack["compose"])

    def test_up_passes_machine_config_for_the_edge_compose(self):
        text = (ROLE / "tasks" / "main.yml").read_text(encoding="utf-8")
        self.assertIn("MACHINE_CONFIG:", text)
        self.assertIn("stacks_src_dir }}/host", text)

    def test_up_passes_the_dns_provider_of_the_instance(self):
        text = (ROLE / "tasks" / "main.yml").read_text(encoding="utf-8")
        self.assertIn('DNS_PROVIDER: "{{ border_server_dns_provider }}"', text)
        self.assertIn('DNS_MODULE_VERSION: "{{ border_server_dns_module_version }}"', text)
        self.assertIn("caddy/dns01_token", self.catalog()["caddy"]["requires"])


if __name__ == "__main__":
    unittest.main()
