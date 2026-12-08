"""Tests for bin/pkg-snapshot.sh using a fake pacman on PATH. No real pacman runs."""
from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[4]
DOTFILES = ROOT / "dotfiles"
SCRIPT = DOTFILES / "bin" / "pkg-snapshot.sh"

NATIVE = ["zsh", "glibc", "sway", "glibc"]
FOREIGN = ["zoom", "yay", "zoom"]

FAKE_PACMAN = """#!/usr/bin/env bash
set -eu
printf '%s\\n' "$*" >> "{log}"
case "$*" in
    -Qqen) cat "{native}" ;;
    -Qqem) cat "{foreign}" ;;
    *) echo "fake pacman: unsupported arguments: $*" >&2; exit 2 ;;
esac
"""


def cache_root() -> pathlib.Path:
    root = pathlib.Path(os.environ.get("XDG_CACHE_HOME") or (pathlib.Path.home() / ".cache"))
    root.mkdir(parents=True, exist_ok=True)
    return root


class PkgSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="pkg-snapshot-test-", dir=cache_root())
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        self.bin_dir = self.base / "bin"
        self.bin_dir.mkdir()
        self.out_dir = self.base / "out"
        self.log = self.base / "pacman.log"
        self.native_file = self.base / "native.txt"
        self.foreign_file = self.base / "foreign.txt"
        self.native_file.write_text("\n".join(NATIVE) + "\n")
        self.foreign_file.write_text("\n".join(FOREIGN) + "\n")

        fake = self.bin_dir / "pacman"
        fake.write_text(
            FAKE_PACMAN.format(
                log=self.log, native=self.native_file, foreign=self.foreign_file
            )
        )
        fake.chmod(0o755)

    def run_script(self, *args):
        env = {**os.environ, "PATH": f"{self.bin_dir}:{os.environ['PATH']}"}
        return subprocess.run(
            [str(SCRIPT), *args], capture_output=True, text=True, env=env, cwd=self.base
        )

    def snapshot(self, name: str) -> str:
        return (self.out_dir / name).read_text()

    def test_script_parses_with_bash(self):
        result = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_script_is_executable(self):
        self.assertTrue(os.access(SCRIPT, os.X_OK), SCRIPT)

    def test_help(self):
        result = self.run_script("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("pkg-snapshot.sh", result.stdout)
        self.assertIn("--check", result.stdout)
        self.assertIn("arch-base.txt", result.stdout)

    def test_writes_sorted_deduplicated_snapshots(self):
        result = self.run_script("--output-dir", str(self.out_dir))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.snapshot("pkglist.txt"), "glibc\nsway\nzsh\n")
        self.assertEqual(self.snapshot("pkglist-aur.txt"), "yay\nzoom\n")
        self.assertIn("wrote      pkglist.txt (3 packages)", result.stdout)
        self.assertIn("wrote      pkglist-aur.txt (2 packages)", result.stdout)
        # Only the two expected queries reach pacman, and never the real one.
        self.assertEqual(self.log.read_text().splitlines(), ["-Qqen", "-Qqem"])

    def test_second_run_is_unchanged(self):
        first = self.run_script("--output-dir", str(self.out_dir))
        self.assertEqual(first.returncode, 0, first.stderr)
        before = (self.out_dir / "pkglist.txt").stat().st_mtime_ns

        second = self.run_script("--output-dir", str(self.out_dir))
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn("unchanged  pkglist.txt", second.stdout)
        self.assertEqual((self.out_dir / "pkglist.txt").stat().st_mtime_ns, before)

    def test_dry_run_writes_nothing(self):
        result = self.run_script("--dry-run", "--output-dir", str(self.out_dir))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("would write pkglist.txt", result.stdout)
        self.assertFalse(self.out_dir.exists() and any(self.out_dir.iterdir()))

    def test_check_passes_on_matching_snapshot_and_fails_when_stale(self):
        self.assertEqual(self.run_script("--output-dir", str(self.out_dir)).returncode, 0)
        self.assertEqual(self.run_script("--check", "--output-dir", str(self.out_dir)).returncode, 0)

        (self.out_dir / "pkglist.txt").write_text("glibc\nsway\n")
        stale = self.run_script("--check", "--output-dir", str(self.out_dir))
        self.assertEqual(stale.returncode, 1)
        self.assertIn("stale      pkglist.txt", stale.stderr)
        # --check never writes.
        self.assertEqual(self.snapshot("pkglist.txt"), "glibc\nsway\n")

    def test_arch_base_is_never_touched(self):
        self.out_dir.mkdir()
        target = self.out_dir / "arch-base.txt"
        target.write_text("sway\n")
        result = self.run_script("--output-dir", str(self.out_dir))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(target.read_text(), "sway\n")
        self.assertNotIn("arch-base", self.log.read_text())

    def test_missing_pacman_fails_cleanly(self):
        result = self.run_script("--output-dir", str(self.out_dir), "--pacman", "pacman-missing")
        self.assertEqual(result.returncode, 1)
        self.assertIn("pacman not found", result.stderr)

    def test_unknown_argument_is_usage_error(self):
        result = self.run_script("--nope")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unknown argument", result.stderr)

    def checkout_with_script(self, name: str) -> pathlib.Path:
        """Checkout falso com o script copiado: o destino padrão é relativo a ele, nunca o repo."""
        checkout = self.base / name
        script = checkout / "dotfiles" / "bin" / "pkg-snapshot.sh"
        script.parent.mkdir(parents=True)
        shutil.copy2(SCRIPT, script)
        return checkout

    def run_checkout_script(self, checkout: pathlib.Path):
        env = {**os.environ, "PATH": f"{self.bin_dir}:{os.environ['PATH']}"}
        return subprocess.run(
            [str(checkout / "dotfiles" / "bin" / "pkg-snapshot.sh")],
            capture_output=True, text=True, env=env, cwd=self.base,
        )

    def test_default_target_is_the_checkout_dotfiles_pkg(self):
        checkout = self.checkout_with_script("checkout")
        pkg = checkout / "dotfiles" / "pkg"
        pkg.mkdir()
        result = self.run_checkout_script(checkout)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((pkg / "pkglist.txt").read_text(), "glibc\nsway\nzsh\n")
        self.assertEqual((pkg / "pkglist-aur.txt").read_text(), "yay\nzoom\n")
        self.assertEqual(sorted(p.name for p in pkg.iterdir()), ["pkglist-aur.txt", "pkglist.txt"])

    def test_missing_pkg_folder_fails_clearly_and_creates_nothing(self):
        checkout = self.checkout_with_script("checkout-sem-pkg")
        result = self.run_checkout_script(checkout)
        self.assertEqual(result.returncode, 1)
        self.assertIn("pasta de saída não encontrada", result.stderr)
        self.assertIn(str(checkout / "dotfiles" / "pkg"), result.stderr)
        self.assertFalse((checkout / "dotfiles" / "pkg").exists())
        self.assertEqual(self.log.exists(), False)


if __name__ == "__main__":
    unittest.main()
