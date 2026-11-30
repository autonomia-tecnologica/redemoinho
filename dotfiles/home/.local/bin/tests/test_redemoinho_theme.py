"""Testes do comando redemoinho-theme. Sem tocar no desktop: só --help e --dry-run."""
from __future__ import annotations

import os
import pathlib
import subprocess
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
SCRIPT = HERE.parent / "redemoinho-theme"
ROOT = HERE.parents[4]
ENV = {**os.environ, "REDEMOINHO_ROOT": str(ROOT)}


class ThemeCommandTests(unittest.TestCase):
    def test_is_executable(self):
        self.assertTrue(os.access(SCRIPT, os.X_OK), SCRIPT)

    def test_help(self):
        result = subprocess.run([str(SCRIPT), "--help"], capture_output=True, text=True, env=ENV)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("redemoinho-theme", result.stdout)
        self.assertIn("--dry-run", result.stdout)
        self.assertIn("--firefox", result.stdout)

    def test_dry_run_lists_the_adopted_files_without_writing(self):
        before = {path: path.stat().st_mtime_ns for path in SCRIPT.parent.glob("*") if path.is_file()}
        with tempfile.TemporaryDirectory() as state:
            env = {**ENV, "XDG_STATE_HOME": state}
            result = subprocess.run([str(SCRIPT), "--dry-run"], capture_output=True, text=True, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("make_theme.py", result.stdout)
        self.assertIn("make_icons.py", result.stdout)
        self.assertIn("waybar/style.css", result.stdout)
        self.assertIn("rofi/redemoinho.rasi", result.stdout)
        self.assertIn("rofi/actions/power.svg", result.stdout)
        self.assertIn("rofi/actions/reload.svg", result.stdout)
        self.assertIn("gtk-3.0/gtk.css", result.stdout)
        self.assertIn("kde/Redemoinho.colors", result.stdout)
        self.assertIn("yazi/theme.toml", result.stdout)
        self.assertIn("opencode/redemoinho.json", result.stdout)
        self.assertIn("claude/redemoinho.json", result.stdout)
        self.assertIn("claude-statusline.py", result.stdout)
        self.assertIn(".config/opencode/themes/redemoinho.json", result.stdout)
        self.assertIn(".claude/themes/redemoinho.json", result.stdout)
        self.assertIn("redemoinho-claude-statusline", result.stdout)
        self.assertIn("/theme", result.stdout)
        self.assertIn("Theme -> redemoinho", result.stdout)
        after = {path: path.stat().st_mtime_ns for path in SCRIPT.parent.glob("*") if path.is_file()}
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
