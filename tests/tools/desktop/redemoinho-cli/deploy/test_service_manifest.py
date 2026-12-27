"""`redemoinho_deploy.service_manifest`: service.yaml compiles to what was written by hand (arch-329)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
CLI = REPO / "tools" / "desktop" / "redemoinho-cli"
sys.path[:0] = [str(CLI), str(CLI / "deploy" / "desktop")]

import service_manifest as sm  # noqa: E402
from redemoinho_cli.base import yaml_min  # noqa: E402

GOLDEN = Path(__file__).with_name("golden_entries.json")
GOOD = """\
version: 1
service: demo
description: Demo
routes:
  - host: demo
    label: Demo
    port: 9000
    exposure: admin
"""


def write(root: Path, stack: str, text: str) -> Path:
    path = root / "services" / "local-server" / stack / "service.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    return path


class GoldenTest(unittest.TestCase):
    """Golden: each compiled entry equals the entry that used to be written by hand in the catalog."""

    def test_compiled_entries_equal_the_hand_written_ones(self):
        by_hand = {e["name"]: e for e in json.loads(GOLDEN.read_text(encoding="utf-8"))}
        compiled = {e["name"]: e for e in sm.compile_all(REPO, REPO)}
        self.assertEqual(set(by_hand) - set(compiled), set())
        for name, entry in by_hand.items():
            self.assertEqual(compiled[name], entry, name)

    def test_catalog_no_longer_carries_them_by_hand(self):
        text = (REPO / "ansible/files/trusted-device/services.yaml").read_text(encoding="utf-8")
        for name in json.loads(GOLDEN.read_text(encoding="utf-8")):
            self.assertNotIn(f"- name: {name}\n", text)

    def test_pyyaml_and_the_cli_reader_agree_on_every_manifest(self):
        for path in sm.discover(REPO):
            text = path.read_text(encoding="utf-8")
            self.assertEqual(yaml_min.loads(text), sm._default_loads(text), str(path))

    def test_every_service_folder_with_a_manifest_is_discovered(self):
        found = {p.parent.name for p in sm.discover(REPO)}
        self.assertTrue({"radicale", "lute", "languagetool", "adguard", "ntfy"} <= found)


class ValidationTest(unittest.TestCase):
    def check(self, text, expected=None):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(Path(tmp), "demo", text)
            if expected is None:
                return sm.load(path)
            with self.assertRaisesRegex(sm.ServiceError, expected):
                sm.load(path)

    def test_minimal_manifest_is_valid(self):
        self.assertEqual(self.check(GOOD)["service"], "demo")

    def test_rejects_unknown_key_bad_exposure_and_bad_accounts(self):
        self.check(GOOD + "extra: 1\n", "desconhecidas")
        self.check(GOOD.replace("admin", "everyone"), "exposure")
        self.check(GOOD + "identity:\n  accounts: many\n", "accounts")

    def test_rejects_stack_that_is_not_the_folder(self):
        self.check(GOOD + "stack: other\n", "nome da pasta")

    def test_duplicate_host_between_services_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root, "demo", GOOD)
            write(root, "twin", GOOD.replace("service: demo", "service: twin"))
            with self.assertRaisesRegex(sm.ServiceError, "host 'demo'"):
                sm.compile_all(root, root)

    def test_inject_becomes_proxy_login(self):
        text = GOOD.replace("exposure: admin", "exposure: admin\n    inject:\n      type: basic")
        with tempfile.TemporaryDirectory() as tmp:
            path = write(Path(tmp), "demo", text)
            entry = sm.catalog_entries(sm.load(path), path, Path(tmp))[0]
        self.assertEqual(entry["proxy_login"], {"type": "basic"})
        self.assertEqual(entry["compose"], "services/local-server/demo/compose.yaml")


if __name__ == "__main__":
    unittest.main()
