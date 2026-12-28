"""`secrets-derive.py`: secrets born once on the NAS, derived files follow, no value in the output."""
import base64
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "ansible" / "roles" / "local_server" / "files" / "secrets-derive.py"
spec_ = importlib.util.spec_from_file_location("secrets_derive", SCRIPT)
sd = importlib.util.module_from_spec(spec_)
spec_.loader.exec_module(sd)

OLD = "ab" * 16


class SecretsDeriveTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.home = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.spec = {
            "secrets_dir": str(self.home / ".config/redemoinho/secrets"),
            "legacy_dir": str(self.home / ".config/app-credentials"),
            "home": str(self.home), "uid": os.getuid(), "gid": os.getgid(),
            "caddy_dir": str(self.home / ".config/caddy/site/creds"), "caddy_gid": os.getgid(),
            "check": False,
            "credentials": [
                {"name": "demo-admin", "svc": "demo", "cred": "admin", "bytes": 16, "user": "admin",
                 "caddy_file": "demo-basic", "caddy_format": "basic",
                 "app_dest": ".config/demo/demo-admin.password", "app_owner": os.getuid()},
            ],
        }

    def secret(self) -> Path:
        return self.home / ".config/redemoinho/secrets/demo/admin"

    def test_creates_once_and_derives(self):
        out = sd.run(self.spec)
        self.assertEqual(out["generated"], ["demo-admin"])
        value = self.secret().read_text()
        self.assertRegex(value, r"^[0-9a-f]{32}$")
        self.assertEqual(self.secret().stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.secret().parent.stat().st_mode & 0o777, 0o700)
        basic = (self.home / ".config/caddy/site/creds/demo-basic").read_text()
        self.assertEqual(base64.b64decode(basic[6:]).decode(), f"admin:{value}")
        app = self.home / ".config/demo/demo-admin.password"
        self.assertEqual((app.read_text(), app.stat().st_mode & 0o777), (value, 0o400))
        again = sd.run(self.spec)
        self.assertEqual(again, {"generated": [], "moved": [], "changed": [], "missing": []})
        self.assertEqual(self.secret().read_text(), value)
        self.assertNotIn(value, json.dumps(out))

    def test_legacy_secret_is_moved_without_regenerating(self):
        legacy = self.home / ".config/app-credentials"
        legacy.mkdir(parents=True)
        (legacy / "demo-admin").write_text(OLD + "\n")
        out = sd.run(self.spec)
        self.assertEqual((out["moved"], out["generated"]), (["demo-admin"], []))
        self.assertEqual(self.secret().read_text().strip(), OLD)
        self.assertFalse(legacy.exists(), "pasta antiga vazia some")
        self.assertIn(OLD, (self.home / ".config/demo/demo-admin.password").read_text())

    def test_check_mode_writes_nothing(self):
        self.spec["check"] = True
        out = sd.run(self.spec)
        self.assertEqual(out["missing"], ["demo-admin"])
        self.assertFalse((self.home / ".config").exists())

    def test_broken_secret_fails_without_showing_it(self):
        sd.run(self.spec)
        self.secret().write_text("senha-solta\n")
        with self.assertRaises(sd.SecretError) as ctx:
            sd.run(self.spec)
        self.assertNotIn("senha-solta", str(ctx.exception))

    def test_refuses_bad_names_and_paths(self):
        self.spec["credentials"][0]["svc"] = "../x"
        with self.assertRaises(sd.SecretError):
            sd.run(self.spec)
        self.spec["credentials"][0]["svc"] = "demo"
        self.spec["credentials"][0]["app_dest"] = "../fora"
        with self.assertRaises(sd.SecretError):
            sd.run(self.spec)


if __name__ == "__main__":
    unittest.main()
