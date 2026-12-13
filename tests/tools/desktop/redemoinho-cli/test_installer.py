"""Tests for the step-by-step installer (`redemoinho harness install|remove`, `redemoinho_cli/features/harness/`).

Every test uses a temporary HOME, a temporary state dir and a fake harness source, drives the
assistant with simulated stdin and never touches the real config or the real installed harness.
The install+remove test snapshots the temporary HOME before and after and compares it, which is
the item's validation: the killswitch leaves the previous state exactly as it was.
"""
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
sys.path.insert(0, str(ROOT))
from redemoinho_cli.base import i18n  # noqa: E402  (path set above)
from redemoinho_cli.features.harness import dependencies as deps  # noqa: E402
from redemoinho_cli.features.harness import hooks  # noqa: E402
from redemoinho_cli.features.harness import shim  # noqa: E402
from redemoinho_cli.base import yaml_min  # noqa: E402
from redemoinho_cli.core.config import settings  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
import launch_support  # noqa: E402

BASH = shutil.which("bash") or "/bin/bash"
REDEMOINHO = ROOT / "redemoinho"
INSTALL = [sys.executable, str(REDEMOINHO), "harness", "install"]
REMOVE = [sys.executable, str(REDEMOINHO), "harness", "remove"]
INSTALLER = (str(ROOT / "redemoinho"), "harness", "install")
SETTINGS_SCRIPT = "redemoinho_cli.app.settings_script"


def snapshot(root):
    """Every path under root: type, mode and content (or symlink target). Directories included."""
    result = {}
    for current, dirs, files in os.walk(root, followlinks=False):
        for name in dirs + files:
            path = Path(current) / name
            relative = path.relative_to(root).as_posix()
            if path.is_symlink():
                result[relative] = ("link", os.readlink(path))
            elif path.is_dir():
                result[relative] = ("dir", stat.S_IMODE(path.stat().st_mode))
            else:
                result[relative] = ("file", hashlib.sha256(path.read_bytes()).hexdigest(),
                                    stat.S_IMODE(path.stat().st_mode))
    return result


def executable(path, body="#!/bin/sh\nexit 0\n"):
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)


class InstallerTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()
        self.home = self.root / "home"
        self.state = self.root / "state"
        self.bin = self.root / "bin"
        self.source = self.root / "source"
        self.home.mkdir()
        self.state.mkdir()
        self.bin.mkdir()
        (self.source / "rules").mkdir(parents=True)
        (self.source / "HARNESS.md").write_text("# HARNESS\n\nRead the rules.\n", encoding="utf-8")
        (self.source / "CLAUDE.md").write_text("# Harness\n\nRead the rules.\n", encoding="utf-8")
        (self.source / "enforced.yaml").write_text("versao: 1\nitens: []\n", encoding="utf-8")
        (self.source / "ORIGEM.md").write_text("origin\n", encoding="utf-8")
        (self.source / "rules" / "agents.md").write_text("# Agents\n", encoding="utf-8")
        # Deterministic dependency check: required tools exist even on a machine without claude.
        for name in ("tmux", "git", "claude"):
            executable(self.bin / name)
        (self.bin / "python3").symlink_to(sys.executable)
        # A baseline HOME with files the installer must not lose.
        (self.home / ".zshrc").write_text("# my zshrc\n", encoding="utf-8")
        (self.home / ".bashrc").write_text("# my bashrc\n", encoding="utf-8")
        (self.home / ".local" / "bin").mkdir(parents=True)
        executable(self.home / ".local" / "bin" / "other")
        (self.home / ".config").mkdir()
        (self.home / ".config" / "keep.conf").write_text("keep\n", encoding="utf-8")

    def env(self, **overrides):
        env = {key: value for key, value in os.environ.items()
               if key not in ("AT_WS_CONFIG", "AT_WS_INSTALL_STATE", "AT_HARNESS_SOURCE",
                              "AT_WS_PLATFORM", "WS_STATE", "SUDO_USER",
                              "SUDO_UID", "PKEXEC_UID", "DOAS_USER")}
        env.update(HOME=str(self.home), WS_STATE=str(self.state),
                   AT_HARNESS_SOURCE=str(self.source), SHELL="/usr/bin/zsh", NO_COLOR="1",
                   PATH=str(self.bin) + os.pathsep + os.environ.get("PATH", ""))
        for key, value in overrides.items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value
        return env

    def run_script(self, argv, stdin, **overrides):
        return subprocess.run(list(argv), input=stdin, env=self.env(**overrides),
                              capture_output=True, text=True, check=False, timeout=60)

    # install, cli, completion, manage (yes), providers (only claude), default (claude), config,
    # harness x2, hooks
    def install(self, stdin="s\ns\ns\ns\ns\n1\n1\ns\ns\ns\ns\n", **overrides):
        return self.run_script(INSTALL, stdin, **overrides)

    def run_lib(self, *args, **overrides):
        return subprocess.run([sys.executable, "-m", SETTINGS_SCRIPT, *args],
                              env=self.env(**overrides), cwd=str(ROOT), capture_output=True, text=True,
                              check=False, timeout=60)

    def run_cli(self, command, name, *_extra, **overrides):
        """The launch line of a profile (the `command` subcommand is gone; the adapters remain)."""
        return launch_support.run_launch(self.env(**overrides), name)

    def config(self):
        path = self.home / ".config" / "ai-workspace" / "config.yaml"
        return yaml_min.loads(path.read_text(encoding="utf-8")), path

    def remove(self, stdin="s\n", **overrides):
        return self.run_script(REMOVE, stdin, **overrides)

    def assert_installed(self):
        link = self.home / ".local" / "bin" / "redemoinho"
        self.assertTrue(link.is_symlink(), "the CLI symlink must exist")
        self.assertEqual(Path(os.readlink(link)), ROOT / "redemoinho")
        self.assertTrue((self.home / ".config" / "ai-workspace" / "config.yaml").is_file())
        harness = self.home / ".local" / "share" / "ai-workspace" / "harness"
        for name in ("enforced.yaml", "source.json"):
            self.assertTrue((harness / name).is_file(), f"missing policy file: {name}")
        for name in ("HARNESS.md", "CLAUDE.md", "rules/agents.md"):
            self.assertFalse((harness / name).exists(),
                             f"the retired harness text must not be installed: {name}")
        for name in ("harness.py", "policy.yaml", "settings.json"):
            self.assertFalse((harness / name).exists(), f"mechanism must not live in harness/: {name}")
        security = self.home / ".local" / "share" / "ai-workspace" / "security"
        for name in ("gate.py", "settings.json", "paths.py", "yaml_min.py", "i18n/pt-BR.json"):
            self.assertTrue((security / name).is_file(), f"missing security file: {name}")
        for name in ("policy.yaml", "policy.py", "privileged.py"):
            self.assertFalse((security / name).exists(), f"removed from the repo, must not install: {name}")
        rendered = json.loads((security / "settings.json").read_text(encoding="utf-8"))
        for groups in rendered["hooks"].values():
            for group in groups:
                for hook in group["hooks"]:
                    self.assertIn("security/gate.py", hook["command"])
        zsh_completion = (self.home / ".local" / "share" / "zsh" / "site-functions" / "_redemoinho")
        bash_completion = (self.home / ".local" / "share" / "bash-completion" / "completions"
                           / "redemoinho")
        self.assertTrue(zsh_completion.is_file())
        self.assertTrue(bash_completion.is_file())
        self.assertIn("completion zsh --body", zsh_completion.read_text(encoding="utf-8"))
        self.assertIn("completion bash --body", bash_completion.read_text(encoding="utf-8"))
        self.assertFalse((self.home / ".local" / "share" / "ai-workspace" / "completions").exists())
        claude = self.home / ".claude" / "settings.json"
        self.assertTrue(claude.is_file(), "the Claude Code hooks must be registered")
        text = claude.read_text(encoding="utf-8")
        self.assertIn("gate.py", text)
        self.assertNotIn("statusLine", text)

    # 1 ---------------------------------------------------------------------------------------
    def test_install_then_remove_restores_the_temporary_home(self):
        before = snapshot(self.home)
        installed = self.install()
        self.assertEqual(installed.returncode, 0, installed.stdout + installed.stderr)
        self.assert_installed()
        # The workspace generates per-profile settings at runtime; the killswitch removes only it.
        (self.state / "settings").mkdir()
        (self.state / "settings" / "claude.json").write_text("{}\n", encoding="utf-8")
        removed = self.remove()
        self.assertEqual(removed.returncode, 0, removed.stdout + removed.stderr)
        self.assertEqual(snapshot(self.home), before)
        self.assertFalse((self.state / "installer").exists())
        self.assertFalse((self.state / "settings").exists())
        self.assertFalse((self.home / ".claude").exists())

    # 2 ---------------------------------------------------------------------------------------
    def test_install_migrates_the_legacy_cache_into_the_control_plane(self):
        legacy = self.home / ".cache" / "workspace" / "tabs"
        legacy.mkdir(parents=True)
        (legacy / "a.json").write_text("old\n", encoding="utf-8")
        installed = self.install(WS_STATE=None)
        self.assertEqual(installed.returncode, 0, installed.stdout + installed.stderr)
        state = self.home / ".config" / "ai-workspace" / "state"
        self.assertEqual((state / "tabs" / "a.json").read_text(encoding="utf-8"), "old\n")
        self.assertFalse((legacy / "a.json").exists())
        self.assertTrue((self.home / ".local" / "share" / "ai-workspace" / "harness").is_dir())

    def test_aborts_without_confirmation(self):
        before = snapshot(self.home)
        for stdin in ("", "n\n"):
            result = self.install(stdin)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(snapshot(self.home), before, "nothing may be written before confirming")

    # 3 ---------------------------------------------------------------------------------------
    def test_refuses_to_run_as_root(self):
        before = snapshot(self.home)
        unshare = shutil.which("unshare")
        if not unshare:
            self.skipTest("unshare not available to simulate uid 0")
        # Some runners (GitHub ubuntu-latest) forbid the uid_map write that `unshare -r` needs.
        probe = subprocess.run([unshare, "-r", "true"], capture_output=True, text=True,
                               check=False, timeout=30)
        if probe.returncode != 0:
            self.skipTest("unshare -r cannot map uid 0 here: " + probe.stderr.strip())
        as_root = subprocess.run(
            [unshare, "-r", *INSTALL], input="s\n", env=self.env(),
            capture_output=True, text=True, check=False, timeout=60)
        self.assertEqual(as_root.returncode, 1, as_root.stdout + as_root.stderr)
        self.assertIn("root", as_root.stderr.lower())
        self.assertEqual(snapshot(self.home), before)

    # 4 ---------------------------------------------------------------------------------------
    def test_missing_harness_source_aborts_without_cloning(self):
        missing = self.root / "missing-harness"
        before = snapshot(self.home)
        result = self.install("s\ns\ns\ns\ns\n1\n1\ns\nn\n", AT_HARNESS_SOURCE=str(missing))
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("git clone", result.stdout)
        self.assertIn(str(missing), result.stdout + result.stderr)
        self.assertFalse(missing.exists())
        # The partial work is in the manifest and the killswitch undoes it.
        removed = self.remove()
        self.assertEqual(removed.returncode, 0, removed.stdout + removed.stderr)
        self.assertEqual(snapshot(self.home), before)

    def test_dry_run_writes_nothing_and_shows_the_changes(self):
        before = snapshot(self.root)
        result = self.run_script([*INSTALL, "--dry-run"], "s\n" * 20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for name in (".local/bin/redemoinho", "enforced.yaml", ".claude/settings.json"):
            self.assertIn(name, result.stdout)
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual(self.install().returncode, 0)
        installed = snapshot(self.root)
        for command in (INSTALL, REMOVE):
            result = self.run_script([*command, "--dry-run"], "s\n" * 20)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(snapshot(self.root), installed)

    def test_unknown_arguments_fail_closed(self):
        self.assertEqual(self.install().returncode, 0)
        before = snapshot(self.root)
        for command in (INSTALL, REMOVE):
            for argument in ("--dryrun", "-n", "now", "--help=x"):
                result = self.run_script([*command, argument], "s\n" * 20)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertEqual(snapshot(self.root), before)

    # 5 ---------------------------------------------------------------------------------------
    def test_remove_asks_before_restoring(self):
        before = snapshot(self.home)
        self.assertEqual(self.install().returncode, 0)
        declined = self.remove("n\n")
        self.assertEqual(declined.returncode, 1)
        self.assertTrue((self.home / ".local" / "bin" / "redemoinho").is_symlink())
        self.assertEqual(self.remove().returncode, 0)
        self.assertEqual(snapshot(self.home), before)

    # 6 ---------------------------------------------------------------------------------------
    def test_second_install_keeps_the_original_backup(self):
        before = snapshot(self.home)
        self.assertEqual(self.install().returncode, 0)
        self.assertEqual(self.install().returncode, 0)
        self.assertEqual(self.remove().returncode, 0)
        self.assertEqual(snapshot(self.home), before)

    # 7 ---------------------------------------------------------------------------------------
    def test_config_override_is_installed_and_removed(self):
        custom = self.root / "custom" / "config.yaml"
        before = snapshot(self.home)
        result = self.install(AT_WS_CONFIG=str(custom))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(custom.is_file())
        self.assertFalse((self.home / ".config" / "ai-workspace" / "config.yaml").exists())
        removed = self.remove(AT_WS_CONFIG=str(custom))
        self.assertEqual(removed.returncode, 0, removed.stdout + removed.stderr)
        self.assertFalse(custom.exists())
        self.assertFalse((self.root / "custom").exists())
        self.assertEqual(snapshot(self.home), before)

    # 8 ---------------------------------------------------------------------------------------
    def test_missing_dependencies_show_the_command_and_require_confirmation(self):
        missing_bin = self.root / "missing-bin"
        missing_bin.mkdir()
        (missing_bin / "python3").symlink_to(sys.executable)
        (missing_bin / "dirname").symlink_to(shutil.which("dirname"))
        (missing_bin / "readlink").symlink_to(shutil.which("readlink"))
        executable(missing_bin / "pacman")
        result = self.install("s\ns\ns\ns\ns\ns\n1\n1\ns\ns\ns\ns\n", PATH=str(missing_bin))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("faltando (obrigatórias): git, claude", result.stdout)
        self.assertIn("pacman -S --needed git", result.stdout)
        self.assertIn("curl -fsSL https://claude.ai/install.sh | bash", result.stdout)
        # The assistant only shows the commands: it must not try to run the package manager.
        self.assertNotIn("password", result.stderr.lower())

    # 9 ---------------------------------------------------------------------------------------
    def test_hooks_restore_existing_settings_and_existing_backup(self):
        claude = self.home / ".claude"
        claude.mkdir()
        original = '{"env": {"KEEP": "1"}}\n'
        original_backup = '{"old": "backup"}\n'
        (claude / "settings.json").write_text(original, encoding="utf-8")
        (claude / "settings.json.bak-workspace").write_text(original_backup, encoding="utf-8")
        before = snapshot(self.home)
        installed = self.install()
        self.assertEqual(installed.returncode, 0, installed.stdout + installed.stderr)
        self.assertIn("gate.py", (claude / "settings.json").read_text(encoding="utf-8"))
        # install-hooks overwrote the old backup with the settings it found.
        self.assertEqual((claude / "settings.json.bak-workspace").read_text(encoding="utf-8"), original)
        removed = self.remove()
        self.assertEqual(removed.returncode, 0, removed.stdout + removed.stderr)
        self.assertEqual((claude / "settings.json").read_text(encoding="utf-8"), original)
        self.assertEqual((claude / "settings.json.bak-workspace").read_text(encoding="utf-8"),
                         original_backup)
        self.assertEqual(snapshot(self.home), before)

    # 10 --------------------------------------------------------------------------------------
    def test_hooks_are_deleted_when_claude_settings_did_not_exist(self):
        before = snapshot(self.home)
        installed = self.install()
        self.assertEqual(installed.returncode, 0, installed.stdout + installed.stderr)
        self.assertTrue((self.home / ".claude" / "settings.json").is_file())
        self.assertFalse((self.home / ".claude" / "settings.json.bak-workspace").exists())
        self.assertEqual(self.remove().returncode, 0)
        self.assertEqual(snapshot(self.home), before)
        self.assertFalse((self.home / ".claude").exists())

    # 11 --------------------------------------------------------------------------------------
    def test_remove_without_manifest_removes_only_the_generated_settings(self):
        before = snapshot(self.home)
        (self.state / "settings").mkdir()
        (self.state / "settings" / "claude.json").write_text("{}\n", encoding="utf-8")
        (self.state / "keep.txt").write_text("keep\n", encoding="utf-8")
        result = self.remove("s\n")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((self.state / "settings").exists())
        self.assertTrue((self.state / "keep.txt").is_file(), "the rest of the state dir is untouched")
        self.assertEqual(snapshot(self.home), before)

    # 12 --------------------------------------------------------------------------------------
    def test_remove_without_manifest_or_settings_is_not_an_error(self):
        result = self.remove("")
        self.assertEqual(result.returncode, 0)
        self.assertIn(i18n.t("installer.remove.nothing"), result.stdout)

    # 13 --------------------------------------------------------------------------------------
    def test_install_records_source_json_for_the_policy(self):
        installed = self.install()
        self.assertEqual(installed.returncode, 0, installed.stdout + installed.stderr)
        harness = self.home / ".local" / "share" / "ai-workspace" / "harness"
        record = json.loads((harness / "source.json").read_text(encoding="utf-8"))
        self.assertEqual(record["source"], str(self.source.resolve()))
        self.assertIsNone(record["commit"])
        self.assertEqual(record["source_sha256"],
                         hashlib.sha256((self.source / "enforced.yaml").read_bytes()).hexdigest())
        self.assertEqual(record["installed_sha256"],
                         hashlib.sha256((harness / "enforced.yaml").read_bytes()).hexdigest())
        self.assertFalse((harness / "HARNESS.md").exists())

    # 14 --------------------------------------------------------------------------------------
    def test_install_records_the_source_commit_when_it_is_a_git_repo(self):
        git = shutil.which("git")
        if not git:
            self.skipTest("git not available to create the canonical repository")
        subprocess.run([git, "init", "-q", str(self.source)], check=True)
        subprocess.run([git, "-C", str(self.source), "add", "."], check=True)
        subprocess.run([git, "-C", str(self.source), "-c", "user.name=Test", "-c",
                        "user.email=test@example.com", "commit", "--no-verify", "-qm", "source"],
                       check=True)
        head = subprocess.run([git, "-C", str(self.source), "rev-parse", "HEAD"],
                              capture_output=True, text=True, check=True).stdout.strip()
        # The fixture PATH starts with a fake git for the dependency check; the real one comes
        # first here so the installer can read the commit.
        path = str(Path(git).parent) + os.pathsep + self.env()["PATH"]
        installed = self.install(PATH=path)
        self.assertEqual(installed.returncode, 0, installed.stdout + installed.stderr)
        harness = self.home / ".local" / "share" / "ai-workspace" / "harness"
        record = json.loads((harness / "source.json").read_text(encoding="utf-8"))
        self.assertEqual(record["commit"], head)

    # 15 --------------------------------------------------------------------------------------
    def test_every_literal_i18n_key_exists(self):
        source = (ROOT / "redemoinho_cli" / "features" / "harness" / "assistant.py").read_text(encoding="utf-8")
        strings = json.loads((ROOT / "i18n" / "pt-BR.json").read_text(encoding="utf-8"))
        keys = set(re.findall(
            r'(?:t|confirm|yes_no|providers|default_profile)\(\s*"(installer[^"]*)"\s*[,)]',
            source))
        keys.update(f"installer.remove.kind.{kind}" for kind in
                    ("file", "dir", "symlink", "absent", "absent_tree", "clone", "settings"))
        keys.update(f"installer.remove.reason.{reason}" for reason in
                    ("outside", "not_empty", "clone_dirty", "clone_url"))
        self.assertTrue(keys)
        self.assertEqual(sorted(key for key in keys if key not in strings), [])

    # 17 (item 93) ----------------------------------------------------------------------------
    def test_install_without_management_writes_pure_claude_and_no_settings_or_hooks(self):
        before = snapshot(self.home)
        # install, cli, completion, manage (no), harness_managed (yes), providers (only claude),
        # default, config, harness x2
        installed = self.install("s\ns\ns\nn\ns\n1\n1\ns\ns\ns\n")
        self.assertEqual(installed.returncode, 0, installed.stdout + installed.stderr)
        cfg, path = self.config()
        self.assertIs(cfg["manage"], False)
        self.assertIs(cfg["harness_managed"], True)
        self.assertEqual(cfg["profiles"], {"claude": "claude"})
        self.assertEqual(cfg["agent"], "claude")
        harness = self.home / ".local" / "share" / "ai-workspace" / "harness"
        self.assertTrue((harness / "enforced.yaml").is_file())
        self.assertFalse((harness / "HARNESS.md").exists())
        claude_md = self.home / ".claude" / "CLAUDE.md"
        self.assertFalse(claude_md.exists(),
                         "the retired shim is not written; there is no harness text to import")
        self.assertFalse((self.home / ".claude" / "settings.json").exists(),
                         "manage: false must not register hooks")
        self.assertFalse((self.state / "settings").exists(),
                         "manage: false must not generate settings")
        self.assertIn(i18n.t("installer.hooks.skipped"), installed.stdout)

        launched = self.run_cli("command", "claude")
        self.assertEqual(launched.returncode, 0, launched.stderr)
        self.assertEqual(launched.stdout.strip(), "claude")
        for flag in ("--settings", "--permission-mode", "ENABLE_TOOL_SEARCH"):
            self.assertNotIn(flag, launched.stdout)

        ensured = self.run_lib("ensure-settings", "claude")
        self.assertEqual(ensured.returncode, 0, ensured.stderr)
        self.assertEqual(ensured.stdout.strip(), "")
        self.assertFalse((self.state / "settings").exists(),
                         "ensure-settings must not write anything with manage: false")

        removed = self.remove()
        self.assertEqual(removed.returncode, 0, removed.stdout + removed.stderr)
        self.assertEqual(snapshot(self.home), before)

    # 20 (item 129) ---------------------------------------------------------------------------
    def test_install_with_the_claude_provider_writes_one_profile_without_bypass(self):
        # install, cli, completion, manage (yes), provider (claude), default (claude), config,
        # harness x2, hooks
        installed = self.install("s\ns\ns\ns\ns\n1\n1\ns\ns\ns\ns\n")
        self.assertEqual(installed.returncode, 0, installed.stdout + installed.stderr)
        cfg, path = self.config()
        self.assertIs(cfg["manage"], True)
        self.assertEqual(cfg["agent"], "claude")
        self.assertEqual(cfg["profiles"], {"claude": "claude"})
        text = path.read_text(encoding="utf-8")
        self.assertNotIn("bypass", text.lower(), "no profile may carry a bypass")
        example = (ROOT / "config" / "config.example.yaml").read_text(encoding="utf-8")
        self.assertNotIn("opencode", example)

        generated = self.run_lib("ensure-settings", "claude")
        self.assertEqual(generated.returncode, 0, generated.stderr)
        settings = json.loads((self.state / "settings" / "claude.json").read_text())
        self.assertNotIn("bypassPermissions", json.dumps(settings))

    # 21 (item 129) ---------------------------------------------------------------------------
    def test_default_profile_is_claude_when_the_answer_is_empty(self):
        # install, cli, completion, manage, provider (claude), default (empty), config,
        # harness x2, hooks
        installed = self.install("s\ns\ns\ns\ns\n1\n\ns\ns\ns\ns\n")
        self.assertEqual(installed.returncode, 0, installed.stdout + installed.stderr)
        cfg, _path = self.config()
        self.assertEqual(cfg["agent"], "claude")
        self.assertEqual(set(cfg["profiles"]), {"claude"})

    # 26 (item 129) ---------------------------------------------------------------------------
    def test_existing_config_drops_opencode_profiles_and_moves_agent_to_claude(self):
        path = self.home / ".config" / "ai-workspace" / "config.yaml"
        path.parent.mkdir(parents=True)
        original = {
            "manage": True,
            "agent": "opencode-deepseek",
            "main": "~/Repos/main-repo",
            "groups": {"IA": ["~/Repos/a", {"path": "~/Repos/b", "siblings": ["~/Repos/a"]}]},
            "editor": {"code": [{"name": "nvim", "command": "nvim", "fullscreen": False}]},
            "prompts": ["p1", "p2"],
            "profiles": {
                "opencode-deepseek": {"harness": "opencode", "command": "opencode",
                                      "config": "~/legacy/opencode-deepseek.json",
                                      "model": "deepseek/deepseek-flash"},
                "opencode-free": {"harness": "opencode", "command": "opencode",
                                  "config": "~/legacy/opencode-free.json"},
                "deepseek": {
                    "command": "claude",
                    "settings": {
                        "env": {"ANTHROPIC_BASE_URL": "https://api.deepseek.com/anthropic",
                                "ANTHROPIC_MODEL": "deepseek-flash"},
                        "apiKeyHelper": "pass show deepseek/api-key",
                    },
                },
                "opencode-claude": "claude --settings ~/.claude/opencode-claude.json",
            },
        }
        path.write_text(yaml_min.dumps(original), encoding="utf-8")
        # install, cli, completion, manage (no), harness_managed (yes), provider (none), config,
        # harness x2
        installed = self.install("s\ns\ns\nn\ns\n\ns\ns\ns\n")
        self.assertEqual(installed.returncode, 0, installed.stdout + installed.stderr)
        cfg, _path = self.config()
        self.assertEqual(set(cfg["profiles"]), {"deepseek", "opencode-claude"})
        self.assertEqual(cfg["profiles"]["deepseek"], original["profiles"]["deepseek"])
        self.assertEqual(cfg["profiles"]["opencode-claude"],
                         original["profiles"]["opencode-claude"])
        self.assertEqual(cfg["agent"], "claude",
                         "agent moves back to Claude when it pointed to a removed profile")
        for key in ("main", "groups", "editor", "prompts"):
            self.assertEqual(cfg[key], original[key], f"{key} must be preserved")

        # Running again is a no-op: the removed profiles stay out and the rest is untouched.
        again = self.install("s\ns\ns\nn\ns\n\ns\ns\ns\n")
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
        migrated, _path = self.config()
        self.assertEqual(migrated["profiles"], cfg["profiles"])
        self.assertEqual(migrated["agent"], "claude")

    # 30 (macOS) -------------------------------------------------------------------------------
    def test_installer_warns_about_old_python_and_repeats_it_at_the_end(self):
        fake = self.root / "old-tools-bin"
        fake.mkdir()
        # Real interpreter for everything except the version probe, so the install still works.
        executable(fake / "python3", f"""#!/bin/sh
case "${{1:-}}" in
  -c) case "${{2:-}}" in
        *version_info*) printf '3.8.0\\n'; exit 0 ;;
      esac ;;
esac
exec {shlex.quote(sys.executable)} "$@"
""")
        executable(fake / "git")
        executable(fake / "claude")
        path = str(fake) + os.pathsep + os.environ.get("PATH", "")
        # The unmet versions add the dependency confirmation: install, deps, cli, completion, ...
        installed = self.install("s\ns\ns\ns\ns\ns\n1\n1\ns\ns\ns\ns\n", PATH=path)
        self.assertEqual(installed.returncode, 0, installed.stdout + installed.stderr)
        self.assertIn("python3 3.8 < 3.9", installed.stdout)
        # The install completes, but finish() repeats the unmet requirements: never a silent success.
        self.assertEqual(installed.stdout.count("python3 3.8 < 3.9"), 2)
        # tmux belongs to the UI, not to the installer's required tools any more.
        self.assertNotIn("tmux 3.3 < 3.4", installed.stdout)

    # 31 (macOS) -------------------------------------------------------------------------------
    def test_darwin_without_a_package_manager_shows_homebrew_and_never_sudo(self):
        fake = self.root / "darwin-bin"
        fake.mkdir()
        (fake / "python3").symlink_to(sys.executable)
        (fake / "dirname").symlink_to(shutil.which("dirname"))
        (fake / "readlink").symlink_to(shutil.which("readlink"))
        result = self.install("s\ns\ns\ns\ns\ns\n1\n1\ns\ns\ns\ns\n", PATH=str(fake),
                              AT_WS_PLATFORM="darwin")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("https://raw.githubusercontent.com/Homebrew/install", result.stdout)
        self.assertIn("brew install bash python", result.stdout)
        # The text may mention sudo (it says the installer never runs it); no line may start with it.
        self.assertFalse(any(line.strip().startswith("sudo") for line in result.stdout.splitlines()))

    # 32 (macOS) -------------------------------------------------------------------------------
    def test_bash_is_searched_in_path_before_bin_bash(self):
        fake = self.root / "bash-bin"
        fake.mkdir()
        executable(fake / "bash", "#!/bin/sh\n[ \"${1:-}\" = \"--version\" ] && "
                                  "{ printf 'GNU bash, version 5.2.15(1)-release\\n'; exit 0; }\n"
                                  "exit 0\n")
        code = ("import sys; sys.path.insert(0, '.'); "
                "from redemoinho_cli.features.harness import dependencies; print(dependencies.BASH)")
        result = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT),
                                env=self.env(PATH=str(fake)), capture_output=True, text=True,
                                check=False, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(Path(result.stdout.strip()), fake / "bash")

    def test_install_is_plain_text_even_on_a_capable_terminal(self):
        # --text is accepted for compatibility, and a capable TERM no longer opens a full-screen UI.
        for args in (["--text"], []):
            with self.subTest(args=args):
                result = subprocess.run([sys.executable, *INSTALLER, *args], input="n\n",
                                        env=self.env(TERM="xterm-256color"),
                                        capture_output=True, text=True, check=False, timeout=60)
                self.assertEqual(result.returncode, 1)
                self.assertIn(i18n.t("installer.install.confirm"), result.stdout)
                self.assertNotIn("\x1b[?1049h", result.stdout)
        self.assertFalse((ROOT / "redemoinho_cli" / "features" / "harness" / "installer_tui.py").exists())

    def test_installer_does_not_require_a_terminal_multiplexer(self):
        self.assertNotIn("tmux", deps.REQUIRED)


class ShimMergeTest(unittest.TestCase):
    """Unit tests of the Claude shim merge: the block is created, replaced in place, and never
    touches the person's text outside the markers."""

    IMPORT = "@~/.local/share/ai-workspace/harness/HARNESS.md"

    def setUp(self):
        self.block = shim.shim_block(self.IMPORT)

    def test_empty_file_gets_only_the_block(self):
        self.assertEqual(shim.merge_shim("", self.block), self.block + "\n")

    def test_person_text_is_kept_and_block_appended_once(self):
        user = "# Minhas notas\n\nUma regra minha.\n"
        once = shim.merge_shim(user, self.block)
        self.assertEqual(once, user + self.block + "\n")
        self.assertEqual(shim.merge_shim(once, self.block), once)

    def test_missing_final_newline_is_handled_before_appending(self):
        once = shim.merge_shim("sem fim de linha", self.block)
        self.assertEqual(once, "sem fim de linha\n" + self.block + "\n")

    def test_outdated_block_is_replaced_in_place_and_surroundings_are_kept(self):
        old = ("antes\n" + shim.SHIM_START + "\n@~/velho.md\n" +
               shim.SHIM_END + "\ndepois\n")
        merged = shim.merge_shim(old, self.block)
        self.assertEqual(merged, "antes\n" + self.block + "\ndepois\n")
        self.assertEqual(shim.merge_shim(merged, self.block), merged)

    def test_block_without_trailing_newline_is_replaced_without_losing_text(self):
        old = "a\n" + shim.SHIM_START + "\n@x\n" + shim.SHIM_END
        self.assertEqual(shim.merge_shim(old, self.block), "a\n" + self.block)

    def test_repeated_or_unpaired_markers_refuse_to_merge(self):
        start, end = shim.SHIM_START, shim.SHIM_END
        for damaged in (start + "\n@x\n", "@x\n" + end + "\n", self.block + "\n" + self.block):
            with self.subTest(damaged=damaged), self.assertRaises(shim.ShimError):
                shim.merge_shim(damaged, self.block)


class ShimRefreshTest(unittest.TestCase):
    """`reload` runs `settings_script shim-refresh`: it removes a leftover harness import block.

    Runs in a throwaway HOME; the person's CLAUDE.md is never used."""

    BLOCK = (">>> ai-workspace harness >>>\n"
             "@~/.local/share/ai-workspace/harness/HARNESS.md\n"
             "<<< ai-workspace harness <<<")

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name).resolve()
        self.state = self.home / "state"
        self.cfg = self.home / "config.yaml"
        self.claude = self.home / ".claude" / "CLAUDE.md"

    def refresh(self, manage):
        self.cfg.write_text(f"manage: {'true' if manage else 'false'}\nagent: claude\n", encoding="utf-8")
        env = {key: value for key, value in os.environ.items()
               if key not in ("AT_WS_INSTALL_DIR", "AT_HARNESS_DIR", "AT_WS_INSTALL_STATE")}
        env.update(HOME=str(self.home), WS_STATE=str(self.state), AT_WS_CONFIG=str(self.cfg),
                   NO_COLOR="1")
        return subprocess.run([sys.executable, "-m", SETTINGS_SCRIPT, "shim-refresh"],
                              env=env, cwd=str(ROOT), capture_output=True, text=True, check=False, timeout=60)

    def test_reload_removes_the_block_and_a_second_reload_is_a_no_op(self):
        self.claude.parent.mkdir(parents=True)
        self.claude.write_text(self.BLOCK + "\n", encoding="utf-8")
        self.assertEqual(self.refresh(manage=False).returncode, 0)
        self.assertEqual(self.claude.read_text(encoding="utf-8"), "")
        self.assertEqual(self.refresh(manage=False).returncode, 0)
        self.assertEqual(self.claude.read_text(encoding="utf-8"), "")

    def test_reload_keeps_the_persons_text_around_the_block(self):
        self.claude.parent.mkdir(parents=True)
        self.claude.write_text("# Minhas regras\n\n" + self.BLOCK + "\nUma regra minha.\n",
                               encoding="utf-8")
        self.assertEqual(self.refresh(manage=False).returncode, 0)
        self.assertEqual(self.claude.read_text(encoding="utf-8"),
                         "# Minhas regras\n\nUma regra minha.\n")
        # The legacy markers are recognized too.
        old = ">>> ai-tmux-workspace harness >>>\n@~/velho.md\n<<< ai-tmux-workspace harness <<<"
        self.claude.write_text("antes\n" + old + "\ndepois\n", encoding="utf-8")
        self.assertEqual(self.refresh(manage=False).returncode, 0)
        self.assertEqual(self.claude.read_text(encoding="utf-8"), "antes\ndepois\n")

    def test_reload_leaves_a_broken_block_untouched(self):
        damaged = "minha nota\n>>> ai-tmux-workspace harness >>>\n@x\n"
        self.claude.parent.mkdir(parents=True)
        self.claude.write_text(damaged, encoding="utf-8")
        result = self.refresh(manage=False)
        self.assertEqual(result.returncode, 0, "reload never fails on the shim")
        self.assertEqual(self.claude.read_text(encoding="utf-8"), damaged)

    def test_reload_leaves_the_shim_alone_when_the_workspace_manages_the_harness(self):
        self.assertEqual(self.refresh(manage=True).returncode, 0)
        self.assertFalse(self.claude.exists())


# --- Claude Code hooks cleanup (item 180) ------------------------------------------------------

class ClaudeHooksCleanupTest(unittest.TestCase):
    """`install_claude_hooks` removes stale hooks/statusLine before registering the gate.

    The old layout pointed at `ai-tmux-workspace/src/hook.py` and `src/statusline.py`; those files
    are gone, so a leftover entry would fail on every Claude Code event. Valid third-party entries
    are the person's and stay untouched."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name).resolve()
        self.settings = self.home / ".claude" / "settings.json"
        self.valid = self.home / "hooks" / "valid.py"
        self.valid.parent.mkdir(parents=True)
        self.valid.write_text("# valid hook\n", encoding="utf-8")
        self.gate_command = f'"${{WS_PYTHON:-python3}}" "{self.valid}"'
        self.gate = {"hooks": {"PreToolUse": [
            {"hooks": [{"type": "command", "command": self.gate_command}]}]}}
        patcher = mock.patch.object(settings, "security_base_settings", return_value=self.gate)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, data):
        self.settings.parent.mkdir(parents=True, exist_ok=True)
        self.settings.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def read(self):
        return json.loads(self.settings.read_text(encoding="utf-8"))

    def install(self):
        return hooks.install_claude_hooks(self.settings)

    def test_hook_into_the_old_tree_is_removed(self):
        old = str(self.home / "Repos" / "ai-tmux-workspace" / "src" / "hook.py")
        self.write({"hooks": {"PreToolUse": [
            {"hooks": [{"type": "command", "command": f"python3 {old}"}]}]}})
        result = self.install()
        self.assertIn("PreToolUse", result["changed"])
        data = self.read()
        self.assertNotIn(old, json.dumps(data))
        self.assertEqual(data["hooks"]["PreToolUse"][0]["hooks"][0]["command"], self.gate_command)

    def test_hook_into_a_missing_script_is_removed_but_a_valid_hook_is_kept(self):
        missing = self.home / "gone" / "hook.py"
        valid_group = {"hooks": [{"type": "command", "command": f"python3 {self.valid}"}]}
        self.write({"hooks": {
            "PreToolUse": [{"hooks": [{"type": "command", "command": f"python3 {missing}"}]}],
            "PostToolUse": [valid_group],
        }})
        self.install()
        data = self.read()
        self.assertNotIn(str(missing), json.dumps(data))
        self.assertEqual(data["hooks"]["PostToolUse"], [valid_group])
        self.assertEqual(data["hooks"]["PreToolUse"][0]["hooks"][0]["command"], self.gate_command)

    def test_status_line_into_the_old_tree_is_removed(self):
        old = str(self.home / "Repos" / "ai-tmux-workspace" / "src" / "statusline.py")
        self.write({"statusLine": {"type": "command", "command": f"python3 {old}", "padding": 0}})
        self.install()
        self.assertNotIn("statusLine", self.read())

    def test_valid_status_line_is_preserved(self):
        status = {"type": "command", "command": f"python3 {self.valid}", "padding": 0}
        self.write({"statusLine": status})
        self.install()
        self.assertEqual(self.read()["statusLine"], status)

    def test_second_run_changes_nothing(self):
        old = str(self.home / "Repos" / "ai-tmux-workspace" / "src" / "hook.py")
        self.write({
            "hooks": {
                "PreToolUse": [{"hooks": [{"type": "command", "command": f"python3 {old}"}]}],
                "PostToolUse": [{"hooks": [{"type": "command", "command": f"python3 {self.valid}"}]}],
            },
            "statusLine": {"type": "command", "command": f"python3 {old}"},
        })
        first = self.install()
        self.assertTrue(first["changed"])
        after_first = self.settings.read_bytes()
        second = self.install()
        self.assertEqual(second["changed"], [])
        self.assertIsNone(second["backup"])
        self.assertEqual(self.settings.read_bytes(), after_first)


if __name__ == "__main__":
    unittest.main()
