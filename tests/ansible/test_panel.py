"""Role `panel`: API do painel no NAS (arch-135), desligado por padrão.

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


class PanelRole(unittest.TestCase):
    def load(self, *parts: str):
        return yaml.safe_load((ROLES / "panel").joinpath(*parts).read_text(encoding="utf-8"))

    def test_defaults_off_and_required_vars(self):
        defaults = self.load("defaults", "main.yml")
        self.assertIs(defaults["panel_enabled"], False)
        self.assertEqual(
            set(defaults["panel_required_vars"]),
            {"panel_src_dir", "panel_root", "panel_port", "panel_bind"},
        )
        self.assertTrue((ROLES / "panel" / "tasks" / "required.yml").is_file())

    def test_main_is_a_single_guarded_block(self):
        main = self.load("tasks", "main.yml")
        self.assertEqual(len(main), 1)
        self.assertEqual(main[0]["when"], "panel_enabled | bool")
        self.assertEqual(main[0]["tags"], ["panel"])

    def test_compose_is_loopback_and_hardened(self):
        text = (ROLES / "panel" / "templates" / "compose.yaml.j2").read_text(encoding="utf-8")
        self.assertIn('PAINEL_BIND: "{{ panel_bind }}"', text)
        self.assertIn('PAINEL_TRUST_PROXY: "1"', text)
        self.assertIn('PAINEL_PROXY_HEADER: "X-Painel-Client-Cert"', text)
        self.assertIn("read_only: true", text)
        self.assertIn("cap_drop: [ALL]", text)
        self.assertIn("no-new-privileges:true", text)

    def test_package_and_tls_come_from_the_prepared_package(self):
        text = (ROLES / "panel" / "tasks" / "main.yml").read_text(encoding="utf-8")
        self.assertIn("panel_src_dir", text)
        self.assertIn("panel_deploy_dir", text)
        self.assertIn("painel-ca.pem", text)
        self.assertNotIn("{src: server.pem", text)
        self.assertNotIn("{src: server.key", text)
        self.assertIn("no_log: true", text)

    def test_caddy_sync_requires_the_tls_files(self):
        script = (ANSIBLE / "files" / "desktop" / "bin" / "caddy-sync.sh").read_text(encoding="utf-8")
        self.assertIn("tls-files.txt", script)

    def test_playbook_includes_the_panel_role(self):
        plays = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))
        names = [task.get("name", "") for task in plays[1]["tasks"]]
        self.assertTrue(any("painel" in name.lower() for name in names), names)

    def test_prepare_script_is_the_nas_package(self):
        script = (ROLES / "panel" / "files" / "prepare-deploy.sh").read_text(encoding="utf-8")
        self.assertIn("instance/painel/deploy", script)
        self.assertIn("127.0.0.1:8090", script)
        self.assertIn("127.0.0.1:8093", script)


if __name__ == "__main__":
    unittest.main()
