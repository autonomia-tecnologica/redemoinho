"""Wrapper de unittest para o teste shell do hardlink ().

O teste de verdade é `test_hardlink.sh`; aqui ele entra no `unittest discover`
usado pelo Makefile e pela CI, sem depender de pytest. O teste shell usa
`$HOME/.cache` e remove a própria pasta ao final.
"""
from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "test_hardlink.sh"


class HardlinkCheckTest(unittest.TestCase):
    def test_shell_suite(self) -> None:
        proc = subprocess.run(
            ["bash", str(SCRIPT)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(
            proc.returncode,
            0,
            msg=(
                f"test_hardlink.sh falhou (rc={proc.returncode})\n"
                f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
            ),
        )


if __name__ == "__main__":
    unittest.main()
