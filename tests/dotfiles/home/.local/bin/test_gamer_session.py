"""Testes do gamer-session, sem abrir janela.

O `--dry-run` não executa nada: os stubs de gamescope, Steam e systemctl servem
só para o `--check`, e qualquer execução real deixaria marca nos arquivos de log.
Rode com: python3 -m unittest discover -s tests/dotfiles/home/.local/bin
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
SCRIPT = ROOT / "dotfiles/home/.local/bin/gamer-session"
BASH = shutil.which("bash") or "/bin/bash"


class GamerSessionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.runtime = self.root / "run"
        self.runtime.mkdir()
        self.executed = self.root / "executed"
        self.systemctl_log = self.root / "systemctl.log"

        self._stub(
            "gamescope",
            f'printf "%s\\n" "$@" >> "{self.executed}"\nexit 0\n',
        )
        self._stub("steam", f'printf "%s\\n" "$@" >> "{self.executed}"\nexit 0\n')
        self._stub(
            "systemctl",
            f'printf "%s\\n" "$*" >> "{self.systemctl_log}"\nexit 0\n',
        )

    def tearDown(self):
        self._tmp.cleanup()

    def _stub(self, name: str, body: str) -> Path:
        path = self.bin / name
        path.write_text("#!/usr/bin/env bash\n" + body, encoding="utf-8")
        path.chmod(0o755)
        return path

    def run_session(self, *args: str, **extra_env: str):
        env = {
            "PATH": str(self.bin),
            "HOME": str(self.root / "home"),
            "XDG_RUNTIME_DIR": str(self.runtime),
        }
        env.update(extra_env)
        return subprocess.run(
            [BASH, str(SCRIPT), *args],
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

    def test_is_executable(self):
        self.assertTrue(SCRIPT.is_file())
        self.assertTrue(SCRIPT.stat().st_mode & stat.S_IXUSR)

    def test_help_is_in_portuguese(self):
        result = self.run_session("--help")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--dry-run", result.stdout)
        self.assertIn("sessão", result.stdout)

    def test_dry_run_prints_gamescope_with_drm_steam_and_output(self):
        result = self.run_session("--dry-run", GAMER_OUTPUT="DP-2")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(
            "gamescope --backend drm --steam -O DP-2 -- steam -gamepadui",
            result.stdout,
        )
        self.assertIn("systemctl --user start sunshine.service", result.stdout)

    def test_dry_run_without_output_uses_the_primary(self):
        result = self.run_session("--dry-run")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("-O ", result.stdout)

    def test_resolution_and_refresh_flags(self):
        result = self.run_session(
            "--dry-run",
            GAMER_WIDTH="1920",
            GAMER_HEIGHT="1080",
            GAMER_REFRESH="60",
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        for token in ("-W 1920", "-w 1920", "-H 1080", "-h 1080", "-r 60"):
            self.assertIn(token, result.stdout)

    def test_steam_args_can_be_overridden(self):
        result = self.run_session("--dry-run", GAMER_STEAM_ARGS="-gamepadui -silent")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("-- steam -gamepadui -silent", result.stdout)

    def test_dry_run_opens_nothing_and_does_not_start_sunshine(self):
        self.run_session("--dry-run")

        self.assertFalse(self.executed.exists())
        self.assertFalse(self.systemctl_log.exists())

    def test_real_run_refuses_another_user(self):
        self._stub("id", "echo desktop\n")

        result = self.run_session(GAMER_USER="gamer")

        self.assertEqual(result.returncode, 1)
        self.assertIn("rode como gamer", result.stderr)
        self.assertFalse(self.executed.exists())

    def test_check_passes_with_the_tools(self):
        result = self.run_session("--check")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")

    def test_check_fails_without_gamescope(self):
        (self.bin / "gamescope").unlink()

        result = self.run_session("--check")

        self.assertEqual(result.returncode, 1)
        self.assertIn("falta: gamescope no PATH", result.stderr)

    def test_check_fails_without_runtime_dir(self):
        result = self.run_session("--check", XDG_RUNTIME_DIR=str(self.root / "does-not-exist"))

        self.assertEqual(result.returncode, 1)
        self.assertIn("falta: XDG_RUNTIME_DIR", result.stderr)

    def test_script_does_not_elevate_or_hardcode_the_desktop_home(self):
        text = SCRIPT.read_text(encoding="utf-8").lower()

        self.assertNotIn("sudo", text)
        self.assertNotIn(str(Path.home()).lower(), text)
        self.assertNotIn("password", text)
        self.assertNotIn("token", text)


if __name__ == "__main__":
    unittest.main()
