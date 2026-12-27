"""`redemoinho vars/set/get/unset` (vars/redemoinho_vars): a temporary instance, nothing outside it."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5] / "tools" / "desktop" / "redemoinho-cli"
REDEMOINHO = ROOT / "redemoinho"
EXPORT = "ansible/files/local-server/etc/nas-dns-ll.env"


class ValuesCommandTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        tmp = Path(self._tmp.name).resolve()
        self.checkout = tmp / "checkout"
        (self.checkout / "instance").mkdir(parents=True)
        self.config = tmp / "config.yaml"
        self.config.write_text("manage: false\n")
        self.env = dict(os.environ, HOME=str(tmp), REDEMOINHO_ROOT=str(self.checkout),
                        AT_WS_CONFIG=str(self.config), NO_COLOR="1")
        self.instance = self.checkout / "instance"

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(REDEMOINHO), *args], env=self.env,
                              capture_output=True, text=True, check=False, timeout=60)

    def test_set_get_list_unset_roundtrip(self):
        self.assertEqual(self.run_cli("set", "DNS_LL", "fe80::1").returncode, 0)
        self.assertEqual(self.run_cli("get", "DNS_LL").stdout, "fe80::1\n")
        self.assertEqual(self.run_cli("vars", "list").stdout, "DNS_LL=fe80::1\n")
        self.assertEqual(self.run_cli("unset", "DNS_LL").returncode, 0)
        self.assertEqual(self.run_cli("get", "DNS_LL").returncode, 1)
        self.assertIn("nenhum valor", self.run_cli("vars", "list").stdout)

    def test_numeric_and_odd_values_keep_their_text(self):
        for value in ("123", "true", "a: b", "#x"):
            self.run_cli("set", "V", value)
            self.assertEqual(self.run_cli("get", "V").stdout, value + "\n")

    def test_export_writes_the_env_file_and_follows_changes(self):
        result = self.run_cli("set", "DNS_LL", "fe80::1", "--export", EXPORT)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(EXPORT, result.stdout)
        env_file = self.instance / EXPORT
        self.assertIn("DNS_LL=fe80::1\n", env_file.read_text())
        self.run_cli("set", "DNS_LL", "fe80::2")  # export is remembered
        self.assertIn("DNS_LL=fe80::2\n", env_file.read_text())
        self.run_cli("unset", "DNS_LL")
        self.assertNotIn("DNS_LL=", env_file.read_text())

    def test_set_preserves_other_config_sections(self):
        conf = self.instance / "redemoinho.yaml"
        conf.write_text("env:\n  REDEMOINHO_LT_URL: https://lt.example.test\nvalues:\n  A: 1\n", encoding="utf-8")
        result = self.run_cli("set", "B", "2")
        self.assertEqual(result.returncode, 0, result.stderr)
        text = conf.read_text()
        self.assertIn("REDEMOINHO_LT_URL", text)
        self.assertIn("https://lt.example.test", text)
        self.assertIn("A:", text)
        self.assertIn("B:", text)

    def test_set_keeps_structured_values(self):
        conf = self.instance / "redemoinho.yaml"
        conf.write_text(
            "values:\n"
            "  BORDER_SERVER_ADMIN_USERS: [alice]\n"
            "  BORDER_SERVER_SUITE_APPS:\n"
            "    - name: demo\n"
            "      groups: [admins]\n",
            encoding="utf-8",
        )
        result = self.run_cli("set", "OUTRA", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        text = conf.read_text()
        self.assertIn("- alice", text)
        self.assertIn("name: demo", text)
        self.assertIn("groups:", text)
        self.assertEqual(self.run_cli("get", "OUTRA").stdout, "1\n")
        self.assertIn('BORDER_SERVER_ADMIN_USERS=["alice"]', self.run_cli("vars", "list").stdout)

    def test_files_are_private(self):
        self.run_cli("set", "A", "1", "--export", "x.env")
        for path in (self.instance / "redemoinho.yaml", self.instance / "x.env"):
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual([p.name for p in self.instance.iterdir() if p.name.startswith(".")], [])

    def test_secret_looking_names_are_refused_and_nothing_is_written(self):
        for name in ("SENHA_WIFI", "API_TOKEN", "MY_KEY"):
            result = self.run_cli("set", name, "x")
            self.assertEqual(result.returncode, 2)
            self.assertIn("cofre", result.stderr)
        self.assertFalse((self.instance / "redemoinho.yaml").exists())

    def test_bad_name_value_and_export_are_usage_errors(self):
        self.assertEqual(self.run_cli("set", "minusculo", "x").returncode, 2)
        self.assertEqual(self.run_cli("set", "A", "x\ny").returncode, 2)
        for bad in ("../fora.env", "/etc/x.env"):
            self.assertEqual(self.run_cli("set", "A", "x", "--export", bad).returncode, 2)
        self.assertEqual(self.run_cli("set", "A").returncode, 2)
        self.assertFalse((self.instance / "redemoinho.yaml").exists())

    def test_broken_file_is_reported_and_left_alone(self):
        path = self.instance / "redemoinho.yaml"
        path.write_text("values: [\n")
        result = self.run_cli("set", "A", "1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("redemoinho.yaml", result.stderr)
        self.assertEqual(path.read_text(), "values: [\n")

    def test_vars_without_subcommand_shows_help(self):
        result = self.run_cli("vars")
        self.assertEqual(result.returncode, 0)
        self.assertIn("redemoinho set", result.stdout)
        self.assertEqual(self.run_cli("vars", "nope").returncode, 2)

    def test_completion_knows_the_new_commands(self):
        out = self.run_cli("completion", "bash").stdout
        for name in ("vars", "set", "get", "unset"):
            self.assertIn(name, out)


if __name__ == "__main__":
    unittest.main()
