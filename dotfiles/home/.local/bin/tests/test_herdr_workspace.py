"""Testes do herdr-workspace: foca ou cria o espaço sem abrir a TUI.

O PATH do processo é só a pasta temporária com um `herdr` falso; nada do
desktop é aberto. Rode com: python3 -m unittest discover -s
dotfiles/home/.local/bin/tests
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "herdr-workspace"
BASH = shutil.which("bash") or "/bin/bash"


class HerdrWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.cwd = self.root / "redemoinho"
        self.cwd.mkdir()
        self.log = self.root / "calls"
        self.workspaces = self.root / "workspaces.json"
        self.workspaces.write_text(
            json.dumps({"result": {"workspaces": []}}), encoding="utf-8"
        )
        self.write_fake_herdr()

    def tearDown(self):
        self._tmp.cleanup()

    def write_fake_herdr(self):
        herdr = self.bin / "herdr"
        herdr.write_text(
            f"""#!{BASH}
set -u
printf '%s\\n' "$*" >> {self.log}
if [[ "$1 $2" == "workspace list" ]]; then
    cat {self.workspaces}
fi
exit 0
""",
            encoding="utf-8",
        )
        herdr.chmod(0o755)

    def run_script(self, *args, tries="1", pause="0"):
        env = {
            "PATH": f"{self.bin}:/usr/bin:/bin",
            "HERDR_WORKSPACE_TRIES": tries,
            "HERDR_WORKSPACE_PAUSE": pause,
        }
        return subprocess.run(
            [BASH, str(SCRIPT), *args],
            cwd=self.cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )

    def calls(self):
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def test_foca_o_workspace_existente(self):
        self.workspaces.write_text(
            json.dumps(
                {"result": {"workspaces": [{"label": "redemoinho", "workspace_id": "wP"}]}}
            ),
            encoding="utf-8",
        )

        result = self.run_script("redemoinho")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("workspace list", self.calls())
        self.assertIn("workspace focus wP", self.calls())

    def test_cria_o_workspace_quando_falta(self):
        result = self.run_script("redemoinho")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(
            f"workspace create --cwd {self.cwd} --label redemoinho --focus",
            self.calls(),
        )

    def test_desiste_quando_o_servidor_nao_responde(self):
        (self.bin / "herdr").write_text(f"#!{BASH}\nexit 1\n", encoding="utf-8")
        (self.bin / "herdr").chmod(0o755)

        result = self.run_script("redemoinho")

        self.assertEqual(result.returncode, 1)

    def test_exige_um_rotulo(self):
        result = self.run_script()

        self.assertEqual(result.returncode, 1)
        self.assertIn("uso: herdr-workspace", result.stderr)


if __name__ == "__main__":
    unittest.main()
