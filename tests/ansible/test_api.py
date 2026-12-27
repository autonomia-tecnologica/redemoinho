"""Role `api`: API do Redemoinho no NAS (arch-135), desligado por padrão.

Sem docker nem NAS: confere a forma do role, o compose endurecido, o mount do
pacote e a ligação com o playbook. A aplicação no NAS é da pessoa.
"""

from __future__ import annotations

import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
ANSIBLE = ROOT / "ansible"
ROLES = ANSIBLE / "roles"
PLAYBOOK = ANSIBLE / "playbooks" / "nas.yml"


class ApiRole(unittest.TestCase):
    def load(self, *parts: str):
        return yaml.safe_load((ROLES / "api").joinpath(*parts).read_text(encoding="utf-8"))

    def test_defaults_off_and_required_vars(self):
        defaults = self.load("defaults", "main.yml")
        self.assertIs(defaults["api_enabled"], False)
        self.assertEqual(
            set(defaults["api_required_vars"]),
            {"api_src_dir", "api_root", "api_port", "api_bind"},
        )
        self.assertTrue((ROLES / "api" / "tasks" / "required.yml").is_file())

    def test_main_is_a_single_guarded_block(self):
        main = self.load("tasks", "main.yml")
        self.assertEqual(len(main), 1)
        self.assertEqual(main[0]["when"], "api_enabled | bool")
        self.assertEqual(main[0]["tags"], ["api"])

    def test_compose_is_loopback_and_hardened(self):
        text = (ROLES / "api" / "templates" / "compose.yaml.j2").read_text(encoding="utf-8")
        self.assertIn('REDEMOINHO_API_BIND: "{{ api_bind }}"', text)
        self.assertIn('REDEMOINHO_API_TRUST_PROXY: "1"', text)
        self.assertIn('REDEMOINHO_API_PROXY_HEADER: "X-Redemoinho-Client-Cert"', text)
        self.assertIn("read_only: true", text)
        self.assertIn("cap_drop: [ALL]", text)
        self.assertIn("no-new-privileges:true", text)

    def test_package_and_tls_come_from_the_prepared_package(self):
        text = (ROLES / "api" / "tasks" / "main.yml").read_text(encoding="utf-8")
        self.assertIn("api_src_dir", text)
        self.assertIn("api_ca_dir", text)
        self.assertIn("redemoinho-ca.pem", text)
        self.assertNotIn("{src: server.pem", text)
        self.assertNotIn("{src: server.key", text)
        self.assertIn("no_log: true", text)

    def test_caddy_sync_requires_the_tls_files(self):
        script = (ANSIBLE / "files" / "trusted-device" / "bin" / "caddy-sync.sh").read_text(encoding="utf-8")
        self.assertIn("tls-files.txt", script)

    def test_playbook_includes_the_api_role(self):
        plays = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))
        names = [task.get("name", "") for task in plays[1]["tasks"]]
        self.assertTrue(any("api" in name.lower() for name in names), names)

    def test_deploy_builds_the_package_itself(self):
        env = (ROLES / "api" / "templates" / "upstream.env.j2").read_text(encoding="utf-8")
        self.assertIn("127.0.0.1:8090", env)
        self.assertIn("127.0.0.1:8093", env)
        tasks = (ROLES / "api" / "tasks" / "main.yml").read_text(encoding="utf-8")
        self.assertIn("api_netmap_build", tasks)
        self.assertNotIn("ca.key", tasks)
        self.assertNotIn("prepare-deploy", tasks)


if __name__ == "__main__":
    unittest.main()
