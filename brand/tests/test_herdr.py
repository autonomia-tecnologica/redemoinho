"""Testes do install_herdr.py: merge do fragmento no config.toml do Herdr.

Rodar: python3 -m unittest brand.tests.test_herdr
"""
from __future__ import annotations

import pathlib
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))

import install_herdr  # noqa: E402

SCRIPT = ROOT / "brand/install_herdr.py"

FRAGMENT = """# Gerado por brand/make_theme.py.
# Aplicado por brand/install_herdr.py.

[theme]
name = "catppuccin"

[theme.custom]
accent = "#8fd0f0"

[theme.custom.dark]
accent = "#8fd0f0"

[theme.custom.light]
accent = "#1d5f8a"
"""

CURRENT = """# config local do Herdr
theme.accent = "#111111"

[keys]
prefix = "C-a"
bind = ["g", "t"]

[ui]
font = "mono"

[theme]
name = "old"

[theme.custom]
accent = "#000000"

[theme.other]
x = 1

[general]
shell = "bash"
"""


class MergeTests(unittest.TestCase):
    def setUp(self):
        self.merged = install_herdr.merge(FRAGMENT, CURRENT)

    def test_preserves_other_tables_and_comments(self):
        for chunk in ("# config local do Herdr", "[keys]", 'prefix = "C-a"',
                      'bind = ["g", "t"]', "[ui]", 'font = "mono"', "[general]",
                      'shell = "bash"'):
            with self.subTest(chunk=chunk):
                self.assertIn(chunk, self.merged)

    def test_replaces_old_theme_tables_and_keys(self):
        self.assertNotIn('name = "old"', self.merged)
        self.assertNotIn("#000000", self.merged)
        self.assertNotIn("#111111", self.merged)
        self.assertNotIn("[theme.other]", self.merged)
        self.assertNotIn("theme.accent", self.merged)
        self.assertIn("[theme.custom.light]", self.merged)
        self.assertEqual(self.merged.count("[theme]"), 1)
        self.assertIn(install_herdr.START, self.merged)
        self.assertIn(install_herdr.END, self.merged)

    def test_is_idempotent(self):
        self.assertEqual(install_herdr.merge(FRAGMENT, self.merged), self.merged)

    def test_empty_current_keeps_only_the_fragment(self):
        merged = install_herdr.merge(FRAGMENT, "")
        self.assertTrue(merged.startswith(install_herdr.START + "\n"))
        self.assertTrue(merged.endswith(install_herdr.END + "\n"))


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        self.fragment = self.dir / "fragment.toml"
        self.fragment.write_text(FRAGMENT, encoding="utf-8")
        self.target = self.dir / "herdr" / "config.toml"

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--fragment", str(self.fragment),
             "--target", str(self.target), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_check_fails_when_missing_or_different(self):
        missing = self.run_cli("--check")
        self.assertEqual(missing.returncode, 1)
        self.assertIn("falta", missing.stderr)
        self.assertFalse(self.target.exists())

        self.target.parent.mkdir(parents=True)
        self.target.write_text(CURRENT, encoding="utf-8")
        different = self.run_cli("--check")
        self.assertEqual(different.returncode, 1)
        self.assertIn("difere", different.stderr)

    def test_apply_writes_backup_and_becomes_idempotent(self):
        self.target.parent.mkdir(parents=True)
        self.target.write_text(CURRENT, encoding="utf-8")
        expected = install_herdr.merge(FRAGMENT, CURRENT)

        first = self.run_cli()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(self.target.read_text(encoding="utf-8"), expected)
        backup = self.target.with_name(self.target.name + install_herdr.BACKUP_SUFFIX)
        self.assertEqual(backup.read_text(encoding="utf-8"), CURRENT)
        self.assertEqual(self.run_cli("--check").returncode, 0)

        second = self.run_cli()
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn("já está atualizado", second.stdout)
        self.assertEqual(self.target.read_text(encoding="utf-8"), expected)
        self.assertEqual(backup.read_text(encoding="utf-8"), CURRENT)

    def test_dry_run_prints_and_does_not_write(self):
        dry = self.run_cli("--dry-run")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertEqual(dry.stdout, install_herdr.merge(FRAGMENT, ""))
        self.assertFalse(self.target.exists())


if __name__ == "__main__":
    unittest.main()
