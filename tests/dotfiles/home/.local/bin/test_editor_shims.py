"""Testes dos shims vi e vim: repassam argv e exit code para o nvim.

O PATH do processo é só a pasta temporária com um `nvim` falso; o nvim real não
é necessário e nada do desktop é aberto. Rode com: python3 -m unittest discover
-s tests/dotfiles/home/.local/bin
"""

from __future__ import annotations

import os
import shlex
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parents[5] / "dotfiles/home/.local/bin"
SH = shutil.which("sh") or "/bin/sh"


class EditorShimTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.log = self.root / "args"
        self.exit_code = 7
        nvim = self.bin / "nvim"
        nvim.write_text(
            f"#!{SH}\nprintf '%s\\n' \"$@\" > {shlex.quote(str(self.log))}\n"
            f"exit {self.exit_code}\n",
            encoding="utf-8",
        )
        nvim.chmod(0o755)

    def tearDown(self):
        self._tmp.cleanup()

    def run_shim(self, name, *args):
        env = {"PATH": str(self.bin), "HOME": str(self.root)}
        return subprocess.run(
            [str(BIN / name), *args],
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_shims_are_regular_executable_files(self):
        for name in ("vi", "vim"):
            with self.subTest(name=name):
                shim = BIN / name
                self.assertTrue(shim.is_file(), shim)
                self.assertFalse(shim.is_symlink(), shim)
                mode = stat.S_IMODE(shim.stat().st_mode)
                self.assertEqual(mode & 0o111, 0o111, oct(mode))

    def test_argv_and_exit_code_are_passed_through(self):
        for name in ("vi", "vim"):
            with self.subTest(name=name):
                self.log.unlink(missing_ok=True)
                args = ["-u", "NONE", "arquivo com espaço.txt", "+12"]
                result = self.run_shim(name, *args)

                self.assertEqual(result.returncode, self.exit_code, result.stderr)
                self.assertEqual(
                    self.log.read_text(encoding="utf-8").splitlines(), args
                )


if __name__ == "__main__":
    unittest.main()
