"""Testes do link-configs.sh: home/ público + instance/dotfiles/home/ privado.

Cada teste monta um checkout falso num diretório temporário (dotfiles/bin/link-configs.sh,
dotfiles/home/, instance/dotfiles/home/) e um $HOME falso. Nada toca o $HOME real.

Rodar da raiz do repo:
    python3 -m unittest discover -s dotfiles/bin/tests -v
"""

from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "dotfiles" / "bin" / "link-configs.sh"


class LinkConfigsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="link-configs-"))
        self.checkout = self.tmp / "checkout"
        self.home = self.tmp / "home"
        (self.checkout / "dotfiles" / "bin").mkdir(parents=True)
        (self.checkout / "dotfiles" / "home").mkdir()  # o home público sempre existe no repo
        self.home.mkdir()
        shutil.copy2(SCRIPT, self.checkout / "dotfiles" / "bin" / "link-configs.sh")
        self.script = self.checkout / "dotfiles" / "bin" / "link-configs.sh"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, rel: str, text: str, base: str = "dotfiles/home") -> pathlib.Path:
        path = self.checkout / base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def run_script(self, *args: str) -> subprocess.CompletedProcess:
        env = {"PATH": os.environ["PATH"], "HOME": str(self.home)}
        return subprocess.run(
            ["bash", str(self.script), *args],
            env=env, capture_output=True, text=True, check=False,
        )

    def test_public_file_is_linked(self):
        self.write(".zprofile", "public\n")
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        link = self.home / ".zprofile"
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.read_text(), "public\n")
        self.assertIn("-> home/.zprofile", result.stdout)

    def test_instance_only_file_is_linked_from_instance(self):
        self.write(".zshrc", "privado\n", base="instance/dotfiles/home")
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        link = self.home / ".zshrc"
        self.assertTrue(link.is_symlink())
        self.assertEqual(
            pathlib.Path(os.readlink(link)).resolve(),
            (self.checkout / "instance" / "dotfiles" / "home" / ".zshrc").resolve(),
        )
        self.assertIn("-> instance/dotfiles/home/.zshrc", result.stdout)

    def test_instance_overrides_public_at_the_same_path(self):
        self.write(".config/app/conf", "publico\n")
        self.write(".config/app/conf", "privado\n", base="instance/dotfiles/home")
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        link = self.home / ".config" / "app" / "conf"
        self.assertEqual(link.read_text(), "privado\n")
        self.assertIn("instance/dotfiles/home/.config/app/conf", result.stdout)

    def test_rerun_after_instance_appears_repoints_public_link(self):
        self.write(".config/app/conf", "publico\n")
        self.assertEqual(self.run_script().returncode, 0)
        self.write(".config/app/conf", "privado\n", base="instance/dotfiles/home")
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.home / ".config" / "app" / "conf").read_text(), "privado\n")

    def test_missing_instance_tree_is_ignored(self):
        self.write(".zprofile", "public\n")
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("instance", result.stdout + result.stderr)

    def test_dry_run_shows_both_trees_and_changes_nothing(self):
        self.write(".zprofile", "public\n")
        self.write(".zshrc", "privado\n", base="instance/dotfiles/home")
        result = self.run_script("--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("would link: ~/.zprofile -> home/.zprofile", result.stdout)
        self.assertIn("would link: ~/.zshrc -> instance/dotfiles/home/.zshrc", result.stdout)
        self.assertIn("dry-run: nada foi alterado", result.stdout)
        self.assertEqual(sorted(p.name for p in self.home.iterdir()), [])

    def test_second_run_is_idempotent(self):
        self.write(".zprofile", "public\n")
        self.assertEqual(self.run_script().returncode, 0)
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ok:     ~/.zprofile already points to home/.zprofile", result.stdout)

    def test_foreign_file_is_kept_without_force(self):
        self.write(".zprofile", "public\n")
        (self.home / ".zprofile").write_text("mine\n")
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertEqual((self.home / ".zprofile").read_text(), "mine\n")
        self.assertIn("--force", result.stderr)

    def test_force_backs_up_foreign_file(self):
        self.write(".zprofile", "public\n")
        (self.home / ".zprofile").write_text("mine\n")
        result = self.run_script("--force")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.home / ".zprofile").is_symlink())
        backups = list(self.home.glob(".zprofile.bak.*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(), "mine\n")

    def test_unknown_argument_is_usage_error(self):
        self.write(".zprofile", "public\n")
        result = self.run_script("--nope")
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage", result.stderr)

    def test_pycache_is_not_linked(self):
        self.write(".local/bin/tests/__pycache__/x.cpython-314.pyc", "bytes")
        self.write(".local/bin/tool", "#!/bin/sh\n")
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.home / ".local" / "bin" / "tests").exists())
        self.assertTrue((self.home / ".local" / "bin" / "tool").is_symlink())


if __name__ == "__main__":
    unittest.main()
