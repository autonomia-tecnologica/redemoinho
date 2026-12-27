"""The conf -> Ansible extra-vars mapping (`deploy/redemoinho_deploy/house_vars.py`), without Ansible or the network."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5] / "tools" / "desktop" / "redemoinho-cli"
sys.path[:0] = [str(ROOT), str(ROOT / "deploy")]

from redemoinho_deploy import house_vars as deploy_vars  # noqa: E402

VALUES = {
    "DOMAIN": "example.test",
    "BORDER_SERVER_TAILNET_IP": "198.51.100.11",
    "VPS_PUBLIC_IP": "198.51.100.12",
    "TAILNET_IP_PC": "198.51.100.13",
    "TAILNET_IP_NAS": "198.51.100.14",
    "DNS_PROVIDER": "exemplo",
    "DNS_MODULE_VERSION": "v1.2.3",
    "DNS_TOKEN_VAULT_KEY": "chave_de_teste",
    "BORDER_SERVER_ADMIN_USERS": ["alice"],
    "BORDER_SERVER_GUEST_USERS": ["bob", "carol"],
    "BORDER_SERVER_SUITE_APPS": [
        {"name": "demo", "label": "Demo", "description": "App de teste", "groups": ["admins"]},
    ],
    "SERVICES_ENABLED": ["radicale", "lute"],
}


class MappingTest(unittest.TestCase):
    def test_conf_keys_become_the_ansible_variables(self):
        extra = deploy_vars.extra_vars(VALUES)
        self.assertEqual(extra["border_server_domain"], "example.test")
        self.assertEqual(extra["ansible_host"], "198.51.100.11")
        self.assertEqual(extra["BORDER_SERVER_TAILNET_IP"], "198.51.100.11")
        self.assertEqual(extra["vps_public_ip"], "198.51.100.12")
        self.assertEqual(extra["vps_desktop_tailnet_ip"], "198.51.100.13")
        self.assertEqual(extra["border_server_local_server_tailnet_ip"], "198.51.100.14")
        self.assertEqual(extra["border_server_dns_provider"], "exemplo")
        self.assertEqual(extra["border_server_dns_module_version"], "v1.2.3")
        self.assertEqual(extra["vps_dns_token_vault_key"], "chave_de_teste")
        self.assertEqual(extra["vps_admin_users"], ["alice"])
        self.assertEqual(extra["vps_guest_users"], ["bob", "carol"])
        self.assertEqual(extra["vps_suite_apps"][0]["name"], "demo")

    def test_json_list_text_is_accepted(self):
        values = dict(VALUES)
        values["BORDER_SERVER_ADMIN_USERS"] = '["alice", "dave"]'
        self.assertEqual(deploy_vars.extra_vars(values)["vps_admin_users"], ["alice", "dave"])

    def test_services_enabled_is_optional_and_accepts_an_empty_list(self):
        values = {k: v for k, v in VALUES.items() if k != "SERVICES_ENABLED"}
        extra = deploy_vars.extra_vars(values)
        self.assertEqual(extra["services_enabled"], [])
        self.assertEqual(extra["nas_services_enabled"], [])
        self.assertEqual(extra["vps_services_enabled"], [])
        extra = deploy_vars.extra_vars(dict(VALUES, SERVICES_ENABLED=[]))
        self.assertEqual(extra["services_enabled"], [])
        extra = deploy_vars.extra_vars(dict(VALUES))
        self.assertEqual(extra["services_enabled"], ["radicale", "lute"])
        with self.assertRaises(deploy_vars.InvalidHouseValue):
            deploy_vars.extra_vars(dict(VALUES, SERVICES_ENABLED={"x": 1}))
        with self.assertRaises(deploy_vars.InvalidHouseValue):
            deploy_vars.extra_vars(dict(VALUES, SERVICES_ENABLED=[""])) 

    def test_empty_guest_and_apps_are_valid(self):
        values = dict(VALUES, BORDER_SERVER_GUEST_USERS=[], BORDER_SERVER_SUITE_APPS=[])
        extra = deploy_vars.extra_vars(values)
        self.assertEqual(extra["vps_guest_users"], [])
        self.assertEqual(extra["vps_suite_apps"], [])

    def test_missing_key_names_only_the_key(self):
        for key in VALUES:
            if key == "SERVICES_ENABLED":
                continue  # opcional: ausente = nenhum serviço ligado
            values = {k: v for k, v in VALUES.items() if k != key}
            with self.subTest(key), self.assertRaises(deploy_vars.MissingHouseValue) as caught:
                deploy_vars.extra_vars(values)
            self.assertIn(key, caught.exception.keys)

    def test_empty_text_is_missing(self):
        values = dict(VALUES, DOMAIN="   ")
        with self.assertRaises(deploy_vars.MissingHouseValue) as caught:
            deploy_vars.extra_vars(values)
        self.assertEqual(caught.exception.keys, ("DOMAIN",))

    def test_wrong_shape_fails_without_the_value(self):
        values = dict(VALUES, BORDER_SERVER_ADMIN_USERS={"not": "a list"})
        with self.assertRaises(deploy_vars.InvalidHouseValue) as caught:
            deploy_vars.extra_vars(values)
        self.assertEqual(caught.exception.key, "BORDER_SERVER_ADMIN_USERS")
        self.assertNotIn("not", str(caught.exception))

    def test_app_without_name_is_refused(self):
        values = dict(VALUES, BORDER_SERVER_SUITE_APPS=[{"label": "x"}])
        with self.assertRaises(deploy_vars.InvalidHouseValue) as caught:
            deploy_vars.extra_vars(values)
        self.assertEqual(caught.exception.key, "BORDER_SERVER_SUITE_APPS")


class FileTest(unittest.TestCase):
    def test_extra_vars_file_is_0600_and_contains_the_mapping(self):
        mapping = deploy_vars.extra_vars(VALUES)
        path = deploy_vars.write_extra_vars(mapping)
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), mapping)


if __name__ == "__main__":
    unittest.main()
