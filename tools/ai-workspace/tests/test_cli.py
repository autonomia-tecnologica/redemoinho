"""The headless CLI: live commands, removed commands and the no-argument help."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / "src" / "cli.py"


class CliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name).resolve()
        self.env = {key: value for key, value in os.environ.items()
                    if key not in ("AT_WS_CONFIG", "WS_STATE", "AT_WS_INSTALL_DIR",
                                   "AT_HARNESS_DIR", "AT_SECURITY_DIR")}
        self.env.update(HOME=str(self.home), NO_COLOR="1")

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(CLI), *args], env=self.env,
                              capture_output=True, text=True, check=False, timeout=60)

    def test_help_lists_only_live_commands(self):
        result = self.run_cli("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        for command in ("install", "install-hooks", "update", "doctor", "config", "worktree",
                        "backlog", "open", "tasks", "env", "command", "migrate"):
            self.assertIn(command, result.stdout)
        for removed in ("dev", "restart", "reload", "stop", "kilL"):
            self.assertNotIn(f"workspace {removed}", result.stdout.lower())

    def test_no_arguments_prints_help_without_side_effects(self):
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("workspace", result.stdout)
        control = self.home / ".config" / "ai-workspace"
        self.assertFalse(control.exists(), "no arguments must not create or migrate anything")

    def test_version_comes_from_the_checkout(self):
        result = self.run_cli("--version")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.strip())
        self.assertIn("workspace", result.stdout)

    def test_removed_commands_exit_two_with_unknown_message(self):
        for command in ("dev", "side", "left", "send", "type", "options", "menu",
                        "session-new", "session-run", "tab-show", "plugins-sync", "stop",
                        "kill", "restart", "reload", "fit", "mview", "view", "status",
                        "repo", "privileged"):
            with self.subTest(command=command):
                result = self.run_cli(command, "x")
                self.assertEqual(result.returncode, 2)
                self.assertIn("comando desconhecido", result.stderr)

    def test_env_prints_exports_and_never_runs_an_agent(self):
        result = self.run_cli("env", "claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("export WS_PYTHON=", result.stdout)
        self.assertIn("export WS_PROFILE=claude", result.stdout)

    def test_command_prints_the_launch_line(self):
        result = self.run_cli("command", "claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("claude", result.stdout)
        self.assertNotIn("Traceback", result.stderr)

    def test_config_and_backlog_run_with_a_temporary_home(self):
        config = self.run_cli("config")
        self.assertEqual(config.returncode, 0, config.stderr)
        listing = self.run_cli("backlog", "list")
        self.assertEqual(listing.returncode, 0, listing.stderr)
        self.assertIn("P", listing.stdout)

    def test_migrate_creates_the_structure(self):
        result = self.run_cli("migrate")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.home / ".config" / "ai-workspace" / "state").is_dir())


if __name__ == "__main__":
    unittest.main()
