"""Tests for the single owner of the workspace paths (`src/paths.py`).

Every test points HOME, WS_STATE, WS_CONFERENCE, AT_WS_CONFIG and the install overrides at a
temporary folder, so the real ~/.config, ~/.cache and ~/.local/share are never read or written.
The functions read the environment at call time, which is what lets one process test both layouts.
"""
import contextlib
import errno
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import paths  # noqa: E402

ENV_KEYS = (
    "HOME", "WS_STATE", "WS_CONFERENCE", "AT_WS_CONFIG", "AT_HARNESS_DIR", "AT_SECURITY_DIR",
    "AT_WS_INSTALL_DIR",
)


@contextlib.contextmanager
def patched_env(**values):
    saved = {name: os.environ.get(name) for name in ENV_KEYS}
    for name in ENV_KEYS:
        os.environ.pop(name, None)
    for name, value in values.items():
        if value is not None:
            os.environ[name] = str(value)
    try:
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


class PathsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()
        self.home = self.root / "home"
        self.home.mkdir()

    def env(self, **overrides):
        values = {"HOME": self.home}
        values.update(overrides)
        return patched_env(**values)

    def write(self, path, text):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    # --- defaults and overrides ----------------------------------------------------------------
    def test_defaults_use_the_control_plane_and_the_installed_copy(self):
        config = self.home / ".config" / "ai-workspace"
        install = self.home / ".local" / "share" / "ai-workspace"
        with self.env():
            self.assertEqual(paths.home(), self.home)
            self.assertEqual(paths.config_dir(), config)
            self.assertEqual(paths.config_path(), config / "config.yaml")
            self.assertEqual(paths.legacy_config_path(), config / "settings.json")
            self.assertEqual(paths.state_dir(), config / "state")
            self.assertEqual(paths.settings_dir(), config / "state" / "settings")
            self.assertEqual(paths.conference_dir(), config / "conference")
            self.assertEqual(paths.install_dir(), install)
            self.assertEqual(paths.harness_dir(), install / "harness")
            self.assertEqual(paths.security_dir(), install / "security")
            self.assertEqual(paths.legacy_state_dir(), self.home / ".cache" / "workspace")
            self.assertEqual(paths.legacy_config_dir(),
                             self.home / ".config" / "ai-tmux-workspace")
            self.assertEqual(paths.legacy_install_dir(),
                             self.home / ".local" / "share" / "ai-tmux-workspace")

    def test_overrides_win_and_are_read_at_call_time(self):
        state = self.root / "state"
        conference = self.root / "conference"
        install = self.root / "install"
        harness = self.root / "harness"
        security = self.root / "security"
        config = self.root / "cfg" / "config.yaml"
        with self.env():
            self.assertEqual(paths.state_dir(), self.home / ".config" / "ai-workspace" / "state")
            self.assertEqual(paths.config_path(),
                             self.home / ".config" / "ai-workspace" / "config.yaml")
        with self.env(WS_STATE=str(state), WS_CONFERENCE=str(conference),
                      AT_WS_INSTALL_DIR=str(install), AT_HARNESS_DIR=str(harness),
                      AT_SECURITY_DIR=str(security), AT_WS_CONFIG=str(config)):
            self.assertEqual(paths.state_dir(), state)
            self.assertEqual(paths.settings_dir(), state / "settings")
            self.assertEqual(paths.conference_dir(), conference)
            self.assertEqual(paths.install_dir(), install)
            self.assertEqual(paths.harness_dir(), harness)
            self.assertEqual(paths.security_dir(), security)
            self.assertEqual(paths.config_dir(), config.parent)
            self.assertEqual(paths.config_path(), config)
            self.assertEqual(paths.legacy_config_path(), config.with_suffix(".json"))

    def test_install_dir_pointing_at_the_clone_resolves_to_the_layout_root(self):
        root = self.root / "layout"
        clone = root / "app"
        for override in (root, clone):
            with self.env(AT_WS_INSTALL_DIR=str(override)):
                self.assertEqual(paths.layout_root(), root, override)
                self.assertEqual(paths.install_dir(), root, override)
                self.assertEqual(paths.harness_dir(), root / "harness", override)
                self.assertEqual(paths.security_dir(), root / "security", override)
        with self.env(AT_WS_INSTALL_DIR=str(self.root / "elsewhere" / "copy")):
            self.assertEqual(paths.layout_root(), self.root / "elsewhere" / "copy")

    def test_config_dir_is_the_parent_of_at_ws_config(self):
        config = self.root / "custom" / "config.yaml"
        with self.env(AT_WS_CONFIG=str(config)):
            self.assertEqual(paths.config_dir(), config.parent)
            self.assertEqual(paths.state_dir(), config.parent / "state")
            self.assertEqual(paths.conference_dir(), config.parent / "conference")
            self.assertEqual(paths.legacy_config_path(), config.with_suffix(".json"))

    def test_security_dir_is_the_harness_sibling_when_only_the_harness_is_declared(self):
        harness = self.root / "installed" / "harness"
        with self.env(AT_HARNESS_DIR=str(harness)):
            self.assertEqual(paths.security_dir(), harness.parent / "security")
        security = self.root / "explicit-security"
        with self.env(AT_HARNESS_DIR=str(harness), AT_SECURITY_DIR=str(security)):
            self.assertEqual(paths.security_dir(), security)

    # --- legacy cache migration ---------------------------------------------------------------
    def create_legacy(self, **files):
        legacy = self.home / ".cache" / "workspace"
        for name, text in files.items():
            self.write(legacy / name, text)
        return legacy

    def test_migrate_moves_each_child_without_overwriting(self):
        legacy = self.create_legacy(**{"tabs/a.json": "old", "policy.jsonl": "old"})
        destination = self.home / ".config" / "ai-workspace" / "state"
        destination.mkdir(parents=True)
        (destination / "tabs").mkdir()
        (destination / "tabs" / "a.json").write_text("new", encoding="utf-8")

        with self.env():
            moved = paths.migrate_state()

        self.assertEqual(moved, ["policy.jsonl"])
        self.assertEqual((destination / "tabs" / "a.json").read_text(encoding="utf-8"), "new")
        self.assertEqual((legacy / "tabs" / "a.json").read_text(encoding="utf-8"), "old")
        self.assertFalse((legacy / "policy.jsonl").exists())
        self.assertEqual((destination / "policy.jsonl").read_text(encoding="utf-8"), "old")

    def test_migrate_is_idempotent_and_keeps_the_legacy_folder(self):
        legacy = self.create_legacy(**{"sessions/s.json": "x", "tabs/b.json": "y"})
        with self.env():
            self.assertEqual(paths.migrate_state(), ["sessions", "tabs"])
            self.assertEqual(paths.migrate_state(), [])
        self.assertTrue(legacy.is_dir())
        state = self.home / ".config" / "ai-workspace" / "state"
        self.assertEqual((state / "sessions" / "s.json").read_text(encoding="utf-8"), "x")
        self.assertEqual((state / "tabs" / "b.json").read_text(encoding="utf-8"), "y")

    def test_migrate_does_nothing_when_ws_state_is_declared(self):
        legacy = self.create_legacy(**{"tabs/a.json": "x"})
        declared = self.root / "declared-state"
        with self.env(WS_STATE=str(declared)):
            self.assertEqual(paths.migrate_state(), [])
        self.assertTrue((legacy / "tabs" / "a.json").is_file())
        self.assertFalse((declared / "tabs").exists())

    def test_migrate_never_moves_the_legacy_into_itself(self):
        legacy = self.create_legacy(**{"tabs/a.json": "x"})
        with self.env(WS_STATE=str(legacy)):
            self.assertEqual(paths.migrate_state(), [])
        self.assertTrue((legacy / "tabs" / "a.json").is_file())
        with self.env(WS_STATE=str(legacy / "nested")):
            self.assertEqual(paths.migrate_state(), [])
        self.assertFalse((legacy / "nested").exists())

    def test_migrate_reports_an_oserror(self):
        self.create_legacy(**{"tabs/a.json": "x"})
        with self.env(), mock.patch("paths.shutil.move", side_effect=OSError("disk full")):
            with self.assertRaises(OSError) as raised:
                paths.migrate_state()
        self.assertIn("disk full", str(raised.exception))

    # --- layout migration --------------------------------------------------------------------
    def create_legacy_layout(self, config_text="agent: claude\n", state_text="x", app=True):
        legacy_config = self.home / ".config" / "ai-tmux-workspace"
        self.write(legacy_config / "config.yaml", config_text)
        self.write(legacy_config / "state" / "tabs" / "a.json", state_text)
        self.write(legacy_config / "conference" / "log.jsonl", "{}\n")
        legacy_install = self.home / ".local" / "share" / "ai-tmux-workspace"
        self.write(legacy_install / "harness" / "HARNESS.md", "# HARNESS\n")
        self.write(legacy_install / "security" / "gate.py", "# gate\n")
        self.write(legacy_install / "worktrees" / "repo" / "README.md", "worktree\n")
        self.write(legacy_install / "completions" / "workspace.zsh", "# completion\n")
        if app:
            self.write(legacy_install / "app" / "README.md", "old clone\n")
        return legacy_config, legacy_install

    def test_layout_migrates_config_and_install_siblings_but_not_app(self):
        legacy_config, legacy_install = self.create_legacy_layout(state_text="old\n")
        with self.env():
            moved = paths.migrate_layout()

        self.assertEqual(moved, ["config.yaml", "state", "conference",
                                 "harness", "security", "worktrees", "completions"])
        config = self.home / ".config" / "ai-workspace"
        self.assertEqual((config / "config.yaml").read_text(encoding="utf-8"), "agent: claude\n")
        self.assertEqual((config / "state" / "tabs" / "a.json").read_text(encoding="utf-8"), "old\n")
        self.assertTrue((config / "conference" / "log.jsonl").is_file())
        install = self.home / ".local" / "share" / "ai-workspace"
        self.assertTrue((install / "harness" / "HARNESS.md").is_file())
        self.assertTrue((install / "security" / "gate.py").is_file())
        self.assertTrue((install / "worktrees" / "repo" / "README.md").is_file())
        self.assertTrue((install / "completions" / "workspace.zsh").is_file())
        self.assertFalse((install / "app").exists(), "the old clone is never moved")
        self.assertTrue((legacy_install / "app" / "README.md").is_file())
        self.assertFalse((legacy_config / "config.yaml").exists())

    def test_layout_migration_is_idempotent(self):
        self.create_legacy_layout()
        with self.env():
            self.assertTrue(paths.migrate_layout())
            self.assertEqual(paths.migrate_layout(), [])

    def test_layout_never_overwrites_an_existing_destination(self):
        self.create_legacy_layout(config_text="old\n", state_text="old\n")
        config = self.home / ".config" / "ai-workspace"
        self.write(config / "config.yaml", "new\n")
        self.write(config / "state" / "tabs" / "a.json", "new\n")
        install = self.home / ".local" / "share" / "ai-workspace"
        self.write(install / "harness" / "HARNESS.md", "# NEW\n")

        with self.env():
            moved = paths.migrate_layout()

        self.assertEqual(moved, ["conference", "security", "worktrees", "completions"])
        self.assertEqual((config / "config.yaml").read_text(encoding="utf-8"), "new\n")
        self.assertEqual((config / "state" / "tabs" / "a.json").read_text(encoding="utf-8"), "new\n")
        self.assertEqual((install / "harness" / "HARNESS.md").read_text(encoding="utf-8"), "# NEW\n")
        self.assertTrue((self.home / ".config" / "ai-tmux-workspace" / "config.yaml").is_file())

    def test_layout_moves_only_the_missing_entries_into_an_existing_destination(self):
        self.create_legacy_layout()
        (self.home / ".config" / "ai-workspace").mkdir(parents=True)
        with self.env():
            moved = paths.migrate_layout()
        self.assertEqual(moved, ["config.yaml", "state", "conference",
                                 "harness", "security", "worktrees", "completions"])

    def test_layout_migration_is_disabled_by_an_explicit_config(self):
        legacy_config, _legacy_install = self.create_legacy_layout()
        custom = self.root / "custom" / "config.yaml"
        with self.env(AT_WS_CONFIG=str(custom), AT_WS_INSTALL_DIR=str(self.root / "other")):
            self.assertEqual(paths.migrate_layout(), [])
        self.assertTrue((legacy_config / "config.yaml").is_file())
        self.assertTrue((legacy_config / "state" / "tabs" / "a.json").is_file())
        self.assertTrue((legacy_config / "conference" / "log.jsonl").is_file())

    def test_layout_migration_respects_ws_state_and_ws_conference(self):
        legacy_config, _legacy_install = self.create_legacy_layout()
        with self.env(WS_STATE=str(self.root / "state"),
                      WS_CONFERENCE=str(self.root / "conference")):
            moved = paths.migrate_layout()
        self.assertEqual(moved, ["config.yaml", "harness", "security", "worktrees", "completions"])
        self.assertTrue((legacy_config / "state" / "tabs" / "a.json").is_file())
        self.assertTrue((legacy_config / "conference" / "log.jsonl").is_file())

    def test_layout_migration_respects_the_install_override(self):
        _legacy_config, legacy_install = self.create_legacy_layout()
        with self.env(AT_WS_INSTALL_DIR=str(self.root / "install")):
            moved = paths.migrate_layout()
        self.assertEqual(moved, ["config.yaml", "state", "conference"])
        self.assertTrue((legacy_install / "harness" / "HARNESS.md").is_file())

    def test_layout_migration_copies_on_cross_device_and_keeps_the_legacy(self):
        legacy_config, _legacy_install = self.create_legacy_layout()
        with self.env(), mock.patch("paths.os.rename",
                                    side_effect=OSError(errno.EXDEV, "cross-device")):
            moved = paths.migrate_layout()
        self.assertIn("config.yaml", moved)
        self.assertTrue((legacy_config / "config.yaml").is_file())
        self.assertTrue((self.home / ".config" / "ai-workspace" / "config.yaml").is_file())
        self.assertTrue((self.home / ".config" / "ai-workspace" / "state" / "tabs" / "a.json").is_file())

    # --- the decisions file follows the config ------------------------------------------------
    def decisions_layout(self, config_text):
        """Legacy layout with a config that names the decisions file, plus a bare destination."""
        legacy_config, _legacy_install = self.create_legacy_layout(config_text=config_text)
        self.write(legacy_config / "decisions.md", "- one\n")
        return legacy_config

    def test_layout_migrates_decisions_and_rewrites_the_config_line(self):
        legacy_config = self.decisions_layout(
            "agent: claude\ndecisions: ~/.config/ai-tmux-workspace/decisions.md\n")
        with self.env():
            moved = paths.migrate_layout()

        self.assertIn("decisions.md", moved)
        config = self.home / ".config" / "ai-workspace"
        self.assertEqual((config / "decisions.md").read_text(encoding="utf-8"), "- one\n")
        self.assertEqual(
            (config / "config.yaml").read_text(encoding="utf-8"),
            "agent: claude\ndecisions: ~/.config/ai-workspace/decisions.md\n")
        self.assertFalse((legacy_config / "decisions.md").exists())
        self.assertFalse((legacy_config / "config.yaml").exists())

    def test_layout_moves_decisions_when_the_config_was_already_migrated(self):
        legacy_config = self.decisions_layout("agent: claude\n")
        config = self.home / ".config" / "ai-workspace"
        self.write(config / "config.yaml",
                   "agent: claude\ndecisions: ~/.config/ai-tmux-workspace/decisions.md\n")
        with self.env(WS_STATE=str(self.root / "state"), WS_CONFERENCE=str(self.root / "conference"),
                      AT_WS_INSTALL_DIR=str(self.root / "install")):
            moved = paths.migrate_layout()

        self.assertEqual(moved, ["decisions.md"])
        self.assertEqual((config / "decisions.md").read_text(encoding="utf-8"), "- one\n")
        self.assertEqual(
            (config / "config.yaml").read_text(encoding="utf-8"),
            "agent: claude\ndecisions: ~/.config/ai-workspace/decisions.md\n")
        self.assertFalse((legacy_config / "decisions.md").exists())

    def test_layout_keeps_a_decisions_path_outside_the_legacy_folder(self):
        text = "decisions: ~/notas/decisoes.md\n"
        legacy_config, _legacy_install = self.create_legacy_layout(config_text=text)
        with self.env():
            paths.migrate_layout()

        config = self.home / ".config" / "ai-workspace"
        self.assertEqual((config / "config.yaml").read_text(encoding="utf-8"), text)
        self.assertFalse((legacy_config / "config.yaml").exists())

    def test_layout_decisions_migration_is_idempotent(self):
        self.decisions_layout("decisions: ~/.config/ai-tmux-workspace/decisions.md\n")
        config = self.home / ".config" / "ai-workspace"
        with self.env():
            self.assertTrue(paths.migrate_layout())
            migrated = (config / "config.yaml").read_text(encoding="utf-8")
            self.assertEqual(paths.migrate_layout(), [])
        self.assertEqual((config / "config.yaml").read_text(encoding="utf-8"), migrated)

    def test_layout_never_overwrites_an_existing_decisions_file(self):
        legacy_config = self.decisions_layout("decisions: ~/.config/ai-tmux-workspace/decisions.md\n")
        config = self.home / ".config" / "ai-workspace"
        self.write(config / "config.yaml",
                   "decisions: ~/.config/ai-tmux-workspace/decisions.md\n")
        self.write(config / "decisions.md", "- new\n")
        with self.env(WS_STATE=str(self.root / "state"), WS_CONFERENCE=str(self.root / "conference"),
                      AT_WS_INSTALL_DIR=str(self.root / "install")):
            moved = paths.migrate_layout()

        self.assertEqual(moved, [])
        self.assertEqual((config / "decisions.md").read_text(encoding="utf-8"), "- new\n")
        self.assertEqual((legacy_config / "decisions.md").read_text(encoding="utf-8"), "- one\n")
        self.assertEqual(
            (config / "config.yaml").read_text(encoding="utf-8"),
            "decisions: ~/.config/ai-workspace/decisions.md\n")

    # --- layout and CLI -----------------------------------------------------------------------
    def test_ensure_layout_creates_config_state_and_conference_and_migrates(self):
        legacy = self.create_legacy(**{"cache-tabs/a.json": "x"})
        self.create_legacy_layout(app=False)
        install = self.home / ".local" / "share" / "ai-workspace"
        with self.env():
            moved = paths.ensure_layout()
        config = self.home / ".config" / "ai-workspace"
        self.assertEqual(moved, ["cache-tabs"])
        self.assertTrue(config.is_dir())
        self.assertTrue((config / "state").is_dir())
        self.assertTrue((config / "conference").is_dir())
        self.assertTrue((config / "state" / "tabs" / "a.json").is_file())
        self.assertTrue((config / "state" / "cache-tabs" / "a.json").is_file())
        self.assertTrue((config / "config.yaml").is_file())
        self.assertFalse((legacy / "cache-tabs").exists())
        self.assertTrue((install / "harness").is_dir(), "layout migration runs before the installer")
        self.assertFalse((install / "app").exists(), "the installer owns the installed copy")

    def test_ensure_layout_skips_the_cache_migration_when_asked(self):
        self.create_legacy(**{"tabs/a.json": "x"})
        self.create_legacy_layout(app=False)
        with self.env():
            self.assertEqual(paths.ensure_layout(migrate=False), [])
        self.assertTrue((self.home / ".config" / "ai-workspace" / "state").is_dir())
        self.assertTrue((self.home / ".config" / "ai-workspace" / "config.yaml").is_file())
        self.assertTrue((self.home / ".cache" / "workspace" / "tabs" / "a.json").is_file())

    def test_main_migrate_returns_zero_and_reports_oserror(self):
        self.create_legacy(**{"tabs/a.json": "x"})
        self.create_legacy_layout(app=False)
        with self.env():
            self.assertEqual(paths.main(["migrate"]), 0)
        self.assertTrue((self.home / ".config" / "ai-workspace" / "state"
                         / "tabs" / "a.json").is_file())
        self.assertTrue((self.home / ".config" / "ai-workspace" / "config.yaml").is_file())

        self.create_legacy(**{"tabs/b.json": "y"})
        with self.env(), mock.patch("paths.ensure_layout", side_effect=OSError("boom")), \
                mock.patch("sys.stderr") as stderr:
            self.assertEqual(paths.main(["migrate"]), 1)
            self.assertIn("boom", "".join(str(call) for call in stderr.write.call_args_list))
        with mock.patch("sys.stderr"):
            self.assertEqual(paths.main([]), 2)


if __name__ == "__main__":
    unittest.main()
