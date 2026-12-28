"""A migração da instância para os nomes por papel (access/migrate_instance.py)."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from access.migrate_instance import migrate  # noqa: E402


class Migration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        (self.repo / "vars.yml").write_text("desktop_checkout: /x  # ssh nas\nf: services/nas/a\n", encoding="utf-8")
        (self.repo / "secrets.enc.yaml").write_text("desktop_checkout: cifrado\n", encoding="utf-8")
        (self.repo / "features.yml").write_text("redemoinho_features:\n  - nas\n  - api\n", encoding="utf-8")
        for args in (["init", "-q"], ["add", "."]):
            subprocess.run(["git", "-C", tmp.name, *args], check=True)

    def read(self, name):
        return (self.repo / name).read_text(encoding="utf-8")

    def test_dry_run_writes_nothing(self):
        before = self.read("vars.yml")
        self.assertEqual([("features.yml", 1), ("vars.yml", 2)], migrate(self.repo, apply=False))
        self.assertEqual(before, self.read("vars.yml"))

    def test_apply_keeps_machine_names_and_vault_and_is_idempotent(self):
        migrate(self.repo, apply=True)
        self.assertEqual("trusted_device_checkout: /x  # ssh nas\nf: services/local-server/a\n", self.read("vars.yml"))
        self.assertIn("  - local_server\n", self.read("features.yml"))
        self.assertEqual("desktop_checkout: cifrado\n", self.read("secrets.enc.yaml"))
        self.assertEqual([], migrate(self.repo, apply=True))


if __name__ == "__main__":
    unittest.main()
