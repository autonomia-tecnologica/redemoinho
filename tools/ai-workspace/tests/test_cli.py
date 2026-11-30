"""The headless CLI: live commands, removed commands and the no-argument help."""
import io
import os
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

import cli  # noqa: E402

CLI = SRC / "cli.py"


class CliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name).resolve()
        self.env = {key: value for key, value in os.environ.items()
                    if key not in ("AT_WS_CONFIG", "WS_STATE", "AT_WS_INSTALL_DIR",
                                   "AT_HARNESS_DIR", "AT_SECURITY_DIR")}
        self.env.update(HOME=str(self.home), NO_COLOR="1")

    def run_cli(self, *args, cwd=None, env=None):
        return subprocess.run([sys.executable, str(CLI), *args], env=env or self.env, cwd=cwd,
                              capture_output=True, text=True, check=False, timeout=60)

    def test_help_lists_only_live_commands(self):
        result = self.run_cli("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        for command in ("install", "install-hooks", "update", "doctor", "config", "worktree",
                        "backlog", "open", "restart", "tasks", "env", "command", "migrate"):
            self.assertIn(command, result.stdout)
        for removed in ("dev", "reload", "stop", "kilL"):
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
                        "kill", "reload", "fit", "mview", "view", "status",
                        "repo", "privileged"):
            with self.subTest(command=command):
                result = self.run_cli(command, "x")
                self.assertEqual(result.returncode, 2)
                self.assertIn("comando desconhecido", result.stderr)

    def test_restart_help_documents_both_modes(self):
        result = self.run_cli("restart", "--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--server", result.stdout)
        self.assertIn("fecha o espaço", result.stdout)
        self.assertNotIn("Traceback", result.stderr)

    def test_restart_without_herdr_exits_one_without_effect(self):
        env = dict(self.env)
        env.pop("HERDR_BIN_PATH", None)
        env["PATH"] = str(self.home / "empty-bin")
        repo = self.home / "repo"
        repo.mkdir()
        for args in ([str(repo)], ["--server"]):
            with self.subTest(args=args):
                result = self.run_cli("restart", *args, env=env)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("herdr.dev", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
        log = self.home / ".config" / "ai-workspace" / "state" / "restart.log"
        self.assertFalse(log.exists(), "no helper and no log without Herdr")

    def test_restart_without_workspace_exits_one_without_scheduling(self):
        repo = self.home / "repo"
        repo.mkdir()
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.herdr, "available", return_value=True), \
                mock.patch.object(cli.herdr, "find_workspace", return_value=""), \
                mock.patch.object(cli, "_herdr_workspace_id", return_value=""), \
                mock.patch.object(cli.subprocess, "Popen") as popen, \
                redirect_stdout(out), redirect_stderr(err):
            code = cli.restart_command([str(repo)])
        self.assertEqual(code, 1)
        self.assertIn("nenhum workspace", err.getvalue())
        self.assertNotIn("Traceback", err.getvalue())
        popen.assert_not_called()

    def test_restart_dispatches_the_detached_helper_and_returns_at_once(self):
        repo = self.home / "repo"
        repo.mkdir()
        out = io.StringIO()
        with mock.patch.object(cli.herdr, "available", return_value=True), \
                mock.patch.object(cli.herdr, "find_workspace", return_value="w4"), \
                mock.patch.object(cli, "_herdr_workspace_id", return_value=""), \
                mock.patch.object(cli, "_restart_log_path",
                                  return_value=self.home / "restart.log"), \
                mock.patch.object(cli.subprocess, "Popen") as popen, \
                redirect_stdout(out):
            code = cli.restart_command([str(repo), "--session", "work"])
        self.assertEqual(code, 0, out.getvalue())
        argv = popen.call_args.args[0]
        self.assertEqual(argv, [sys.executable, str(CLI), "restart", "--detach",
                                "--session", "work", str(repo)])
        kwargs = popen.call_args.kwargs
        self.assertTrue(kwargs["start_new_session"])
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        self.assertIn("reinício agendado", out.getvalue())

    def test_restart_now_keeps_the_current_agent_harness(self):
        repo = self.home / "repo"
        repo.mkdir()
        target = cli.herdr.Target(session="work")
        calls = []

        def record(name, value=None):
            calls.append(name)
            return value

        with mock.patch.object(cli.worktrees, "resolve_repo", return_value=str(repo)), \
                mock.patch.object(cli, "_herdr_workspace_id", return_value=""), \
                mock.patch.object(cli.herdr, "find_workspace", return_value="w4"), \
                mock.patch.object(cli.herdr, "agent_kind",
                                  side_effect=lambda *a, **k: record("kind", "opencode")) as kind, \
                mock.patch.object(cli.herdr, "close_workspace",
                                  side_effect=lambda *a, **k: record("close")) as close, \
                mock.patch.object(cli.lib, "default_profile", return_value="claude"), \
                mock.patch.object(cli, "_create_workspace",
                                  side_effect=lambda *a, **k: record("create")) as create, \
                mock.patch.object(cli.time, "sleep"):
            code = cli._restart_now(str(repo), False, target)
        self.assertEqual(code, 0)
        self.assertEqual(calls, ["kind", "close", "create"],
                         "the current harness is read before the close and reused on recreate")
        kind.assert_called_once_with("w4", target=target)
        close.assert_called_once_with("w4", target=target)
        create.assert_called_once_with(str(repo), "repo", "claude", agent="opencode",
                                       target=target)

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

    def test_tasks_lists_the_monorepo_backlog_from_the_root(self):
        repo = ROOT.parent.parent
        backlog = repo / "a lista de pendencias"
        if not backlog.is_file():
            self.skipTest("standalone checkout without the monorepo backlog")
        result = self.run_cli("tasks", cwd=repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        first = re.search(r"^#{3,4}\s+(\d+)\.", backlog.read_text(encoding="utf-8"), re.M)
        if first:
            self.assertIn(first.group(1), result.stdout)

    def test_migrate_creates_the_structure(self):
        result = self.run_cli("migrate")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.home / ".config" / "ai-workspace" / "state").is_dir())


class BacklogPathTest(unittest.TestCase):
    """The CLI backlog: local file in dev, monorepo root file in a clean clone."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name).resolve()

    def monorepo_root(self):
        root = self.tmp / "repo" / "tools" / "ai-workspace"
        root.mkdir(parents=True)
        return root

    def test_local_backlog_wins_when_it_exists(self):
        root = self.monorepo_root()
        local = root / "a lista de pendencias"
        local.write_text("## Refinadas\n", encoding="utf-8")
        (root.parent.parent / "a lista de pendencias").write_text("## Refinadas\n", encoding="utf-8")
        self.assertEqual(cli.backlog_path(root), local)

    def test_clean_clone_falls_back_to_the_monorepo_root(self):
        root = self.monorepo_root()
        monorepo = root.parent.parent / "a lista de pendencias"
        monorepo.write_text("## Refinadas\n", encoding="utf-8")
        self.assertEqual(cli.backlog_path(root), monorepo)

    def test_standalone_does_not_pick_an_unrelated_parent_file(self):
        root = self.tmp / "app"
        root.mkdir()
        (self.tmp / "a lista de pendencias").write_text("## Refinadas\n", encoding="utf-8")
        self.assertEqual(cli.backlog_path(root), root / "a lista de pendencias")


if __name__ == "__main__":
    unittest.main()
