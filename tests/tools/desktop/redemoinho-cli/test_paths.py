"""Tests for the single owner of the workspace paths (`redemoinho_cli/base/paths.py`).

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

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
sys.path.insert(0, str(ROOT))

from redemoinho_cli.base import paths  # noqa: E402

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
        config = self.home / ".config" / "forced-harness"
        install = self.home / ".local" / "share" / "forced-harness"
        with self.env():
            self.assertEqual(paths.home(), self.home)
            self.assertEqual(paths.config_dir(), config)
            self.assertEqual(paths.config_path(), config / "config.yaml")
            self.assertEqual(paths.state_dir(), config / "state")
            self.assertEqual(paths.settings_dir(), config / "state" / "settings")
            self.assertEqual(paths.install_dir(), install)
            self.assertEqual(paths.harness_dir(), install / "harness")
            self.assertEqual(paths.security_dir(), install / "security")

    def test_overrides_win_and_are_read_at_call_time(self):
        state = self.root / "state"
        install = self.root / "install"
        harness = self.root / "harness"
        security = self.root / "security"
        config = self.root / "cfg" / "config.yaml"
        with self.env():
            self.assertEqual(paths.state_dir(), self.home / ".config" / "forced-harness" / "state")
            self.assertEqual(paths.config_path(),
                             self.home / ".config" / "forced-harness" / "config.yaml")
        with self.env(WS_STATE=str(state),
                      AT_WS_INSTALL_DIR=str(install), AT_HARNESS_DIR=str(harness),
                      AT_SECURITY_DIR=str(security), AT_WS_CONFIG=str(config)):
            self.assertEqual(paths.state_dir(), state)
            self.assertEqual(paths.settings_dir(), state / "settings")
            self.assertEqual(paths.install_dir(), install)
            self.assertEqual(paths.harness_dir(), harness)
            self.assertEqual(paths.security_dir(), security)
            self.assertEqual(paths.config_dir(), config.parent)
            self.assertEqual(paths.config_path(), config)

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

    def test_security_dir_is_the_harness_sibling_when_only_the_harness_is_declared(self):
        harness = self.root / "installed" / "harness"
        with self.env(AT_HARNESS_DIR=str(harness)):
            self.assertEqual(paths.security_dir(), harness.parent / "security")
        security = self.root / "explicit-security"
        with self.env(AT_HARNESS_DIR=str(harness), AT_SECURITY_DIR=str(security)):
            self.assertEqual(paths.security_dir(), security)

    # --- layout -------------------------------------------------------------------------------
    def test_ensure_layout_creates_config_and_state(self):
        with self.env():
            self.assertIsNone(paths.ensure_layout())
        config = self.home / ".config" / "forced-harness"
        self.assertTrue(config.is_dir())
        self.assertTrue((config / "state").is_dir())
        self.assertFalse((config / "config.yaml").exists())


if __name__ == "__main__":
    unittest.main()
