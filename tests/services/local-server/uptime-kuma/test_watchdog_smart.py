"""Wrapper de unittest para o teste shell do SMART no vigia do Uptime Kuma.

O teste de verdade é `test_watchdog_smart.sh`; aqui ele entra no `unittest discover`
usado pelo Makefile e pela CI, sem depender de pytest. O TMPDIR do filho fica
num diretório temporário desta suíte, removido ao final.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "test_watchdog_smart.sh"


class VigiaSmartTest(unittest.TestCase):
    def test_shell_suite(self) -> None:
        with tempfile.TemporaryDirectory(prefix="vigia-smart-test.") as tmp:
            env = os.environ.copy()
            env["TMPDIR"] = tmp
            proc = subprocess.run(
                ["bash", str(SCRIPT)],
                capture_output=True,
                text=True,
                env=env,
                timeout=120,
            )
        self.assertEqual(
            proc.returncode,
            0,
            msg=(
                f"test_watchdog_smart.sh falhou (rc={proc.returncode})\n"
                f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
            ),
        )


if __name__ == "__main__":
    unittest.main()
