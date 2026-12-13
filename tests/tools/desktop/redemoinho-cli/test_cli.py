"""The single `redemoinho` CLI: built-in routing, help, completion and the removed commands."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
sys.path.insert(0, str(ROOT))

from redemoinho_cli.app import builtins as cli  # noqa: E402
from redemoinho_cli.app import completion  # noqa: E402

REDEMOINHO = ROOT / "redemoinho"
COMMANDS = json.loads((ROOT / "commands.json").read_text(encoding="utf-8"))["commands"]
BUILTINS = sorted(name for name, entry in COMMANDS.items() if entry.get("builtin"))
GONE = ("workspace", "ai-workspace", "open", "restart", "tasks", "worktree", "env", "command",
        "migrate", "update", "install-hooks", "config", "menu", "mode", "pending")


class CliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name).resolve()
        self.env = {key: value for key, value in os.environ.items()
                    if key not in ("AT_WS_CONFIG", "WS_STATE", "AT_WS_INSTALL_DIR",
                                   "AT_HARNESS_DIR", "AT_SECURITY_DIR")}
        self.env.update(HOME=str(self.home), NO_COLOR="1")

    def run_cli(self, *args, stdin=None):
        return subprocess.run([sys.executable, str(REDEMOINHO), *args], env=self.env, input=stdin,
                              capture_output=True, text=True, check=False, timeout=60)

    def test_install_links_the_cli_and_dry_run_writes_nothing(self):
        link = self.home / ".local/bin/redemoinho"
        dry = self.run_cli("install", "--dry-run")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertFalse(link.is_symlink())
        done = self.run_cli("install")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(link.resolve(), REDEMOINHO.resolve())
        self.assertEqual(self.run_cli("install", "--x").returncode, 2)

    def test_every_builtin_is_routed(self):
        self.assertEqual(sorted(cli.COMMANDS), BUILTINS)

    def test_help_lists_every_command(self):
        result = self.run_cli("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        for name in COMMANDS:
            self.assertIn(name, result.stdout)

    def test_vm_is_the_redemoinho_vm_external_command(self):
        entry = COMMANDS["vm"]
        self.assertFalse(entry.get("builtin", False))
        self.assertEqual(entry["path"], "tools/desktop/redemoinho-cli/vm/redemoinho-vm")
        self.assertIn("install", entry["subcommands"])
        self.assertNotIn("vpn", entry["subcommands"])

    def test_no_arguments_prints_help_without_side_effects(self):
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("redemoinho", result.stdout)
        self.assertFalse((self.home / ".config" / "ai-workspace").exists(),
                         "no arguments must not create or migrate anything")

    def test_version_comes_from_the_checkout(self):
        result = self.run_cli("--version")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.strip())

    def test_gone_commands_exit_two_as_unknown(self):
        for command in GONE:
            with self.subTest(command=command):
                result = self.run_cli(command, "x")
                self.assertEqual(result.returncode, 2)
                self.assertIn("comando desconhecido", result.stderr)

    def test_harness_and_hooks_reject_unknown_subcommands(self):
        for command in ("harness", "hooks"):
            for rest in ([], ["nope"]):
                with self.subTest(command=command, rest=rest):
                    result = self.run_cli(command, *rest)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("uso: redemoinho", result.stderr)

    def test_harness_config_runs_with_a_temporary_home(self):
        result = self.run_cli("harness", "config")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_backlog_runs_against_the_monorepo_backlog(self):
        if not (ROOT.parent.parent.parent / "BACKLOG.md").is_file():
            self.skipTest("checkout without the monorepo backlog")
        listing = self.run_cli("backlog", "list")
        self.assertEqual(listing.returncode, 0, listing.stderr)
        self.assertIn("P", listing.stdout)
        checked = self.run_cli("backlog", "check")
        self.assertIn(checked.returncode, (0, 1), checked.stderr)
        self.assertNotIn("Traceback", checked.stderr)

    def test_decisions_review_plain_reads_the_canonical_state(self):
        data = ROOT.parent.parent.parent / "docs" / "decisions" / "data"
        if not any(data.glob("*.jsonl")):
            self.skipTest("checkout without the canonical decisions")
        result = self.run_cli("decisions", "review", "--plain", "--all")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("arch-001", result.stdout)

    def test_claude_statusline_reads_stdin_and_prints_one_line(self):
        result = self.run_cli("claude-statusline", stdin="{}")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(result.stdout.strip().splitlines()), 1)

    def test_theme_dry_run_writes_nothing_under_home(self):
        result = self.run_cli("theme", "--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("make_theme.py", result.stdout)
        self.assertEqual([p for p in self.home.rglob("*")], [])

    def test_theme_rejects_unknown_options(self):
        result = self.run_cli("theme", "--nope")
        self.assertEqual(result.returncode, 2)


class BacklogPathTest(unittest.TestCase):
    def test_backlog_is_inside_the_monorepo_backlog_directory(self):
        root = Path("/repo/tools/desktop/redemoinho-cli")
        self.assertEqual(cli.backlog_path(root), Path("/repo/backlog/backlog.jsonl"))


class CompletionTest(unittest.TestCase):
    def setUp(self):
        self.commands = completion.load()

    def run_completion(self, shell, *extra):
        return subprocess.run([sys.executable, str(REDEMOINHO), "completion", shell, *extra],
                              capture_output=True, text=True, check=False, timeout=60)

    def test_every_command_and_subcommand_is_in_every_shell(self):
        for shell in completion.SHELLS:
            result = self.run_completion(shell)
            self.assertEqual(result.returncode, 0, result.stderr)
            for name, entry in self.commands.items():
                with self.subTest(shell=shell, name=name):
                    self.assertIn(name, result.stdout)
                    for sub in entry["subcommands"]:
                        self.assertIn(sub, result.stdout)

    def test_dynamic_candidates_come_from_the_declared_subcommand_in_every_shell(self):
        """`teach start <Tab>` runs `redemoinho teach lessons`; teach ships no shell code."""
        self.assertEqual(self.commands["teach"]["complete"], {"start": "lessons"})
        for shell in completion.SHELLS:
            with self.subTest(shell=shell):
                result = self.run_completion(shell)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("redemoinho teach lessons 2>/dev/null", result.stdout)

    def test_shims_watch_the_extension_manifests(self):
        for path, content in completion.shim_files().items():
            with self.subTest(shim=path.name):
                self.assertIn("teach/redemoinho-extension.json", content)
                self.assertIn("commands.json", content)

    def test_unknown_shell_is_a_usage_error(self):
        result = self.run_completion("powershell")
        self.assertEqual(result.returncode, 2)

    def test_bash_script_is_valid_bash(self):
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("bash not available")
        script = self.run_completion("bash").stdout
        check = subprocess.run([bash, "-n"], input=script, capture_output=True, text=True)
        self.assertEqual(check.returncode, 0, check.stderr)

    def test_zsh_script_is_valid_zsh(self):
        zsh = shutil.which("zsh")
        if not zsh:
            self.skipTest("zsh not available")
        script = self.run_completion("zsh").stdout
        check = subprocess.run([zsh, "-n"], input=script, capture_output=True, text=True)
        self.assertEqual(check.returncode, 0, check.stderr)

    def test_fish_script_is_valid_fish(self):
        fish = shutil.which("fish")
        if not fish:
            self.skipTest("fish not available")
        script = self.run_completion("fish").stdout
        check = subprocess.run([fish, "--no-execute"], input=script, capture_output=True, text=True)
        self.assertEqual(check.returncode, 0, check.stderr)

    def test_body_defines_the_generated_function_without_registering_it(self):
        for shell, registration in (("bash", "complete -F"), ("zsh", "compdef ")):
            result = self.run_completion(shell, "--body")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(completion.GENERATED, result.stdout)
            self.assertNotIn(registration, result.stdout)

    def test_body_is_valid_in_its_shell(self):
        for shell, command in (("bash", ["bash", "-n"]), ("zsh", ["zsh", "-n"])):
            tool = shutil.which(command[0])
            if not tool:
                continue
            body = self.run_completion(shell, "--body").stdout
            check = subprocess.run([tool, *command[1:]], input=body,
                                   capture_output=True, text=True)
            self.assertEqual(check.returncode, 0, check.stderr)

    def test_install_writes_the_shims_under_the_shell_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, HOME=tmp, XDG_CACHE_HOME=str(Path(tmp) / "cache"))
            result = subprocess.run([sys.executable, str(REDEMOINHO), "completion", "install"],
                                    env=env, capture_output=True, text=True, check=False, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
            zsh = Path(tmp) / ".local" / "share" / "zsh" / "site-functions" / "_redemoinho"
            bash = Path(tmp) / ".local" / "share" / "bash-completion" / "completions" / "redemoinho"
            self.assertTrue(zsh.is_file())
            self.assertTrue(bash.is_file())
            self.assertIn("completion zsh --body", zsh.read_text(encoding="utf-8"))
            self.assertIn("completion bash --body", bash.read_text(encoding="utf-8"))

    def test_installer_shims_are_valid_in_their_shells(self):
        for path, content in completion.shim_files().items():
            with self.subTest(shim=path.name):
                shell = "zsh" if path.name.startswith("_") else "bash"
                tool = shutil.which(shell)
                if not tool:
                    continue
                check = subprocess.run([tool, "-n"], input=content,
                                       capture_output=True, text=True)
                self.assertEqual(check.returncode, 0, f"{path.name}: {check.stderr}")


if __name__ == "__main__":
    unittest.main()
