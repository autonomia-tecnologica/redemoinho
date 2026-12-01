"""Testes do herdr-workspace: delega a ação ao `workspace open --ensure-agent`.

O PATH do processo é só a pasta temporária com um `herdr` e um `workspace`
falsos; nada do desktop é aberto. Rode com: python3 -m unittest discover -s
dotfiles/home/.local/bin/tests
"""

from __future__ import annotations

import json
import shlex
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
        self.calls = self.root / "calls"            # log do herdr falso
        self.open_calls = self.root / "open_calls"  # log do workspace falso
        self.workspaces = self.root / "workspaces.json"
        self.workspaces.write_text(
            json.dumps(
                {"result": {"workspaces": [{"label": "redemoinho", "workspace_id": "wP"}]}}
            ),
            encoding="utf-8",
        )
        self.write_fake_herdr()
        self.write_fake_workspace()

    def tearDown(self):
        self._tmp.cleanup()

    def write_fake_herdr(self):
        herdr = self.bin / "herdr"
        herdr.write_text(
            f"""#!{BASH}
set -u
printf '%s\\n' "$*" >> {shlex.quote(str(self.calls))}
if [[ "$1 $2" == "workspace list" ]]; then
    cat {shlex.quote(str(self.workspaces))}
fi
exit 0
""",
            encoding="utf-8",
        )
        herdr.chmod(0o755)

    def write_fake_workspace(self):
        workspace = self.bin / "workspace"
        workspace.write_text(
            f"""#!{BASH}
set -u
printf '%s\\n' "$*" >> {shlex.quote(str(self.open_calls))}
exit 0
""",
            encoding="utf-8",
        )
        workspace.chmod(0o755)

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

    def open_entries(self):
        return (
            self.open_calls.read_text(encoding="utf-8").splitlines()
            if self.open_calls.exists()
            else []
        )

    def test_delega_ao_workspace_open_com_ensure_agent(self):
        result = self.run_script("redemoinho")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.open_entries(), [f"open {self.cwd} --label redemoinho --ensure-agent"]
        )

    def test_repassa_o_rotulo(self):
        result = self.run_script("projeto")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.open_entries(), [f"open {self.cwd} --label projeto --ensure-agent"]
        )

    def test_desiste_quando_o_servidor_nao_responde(self):
        (self.bin / "herdr").write_text(f"#!{BASH}\nexit 1\n", encoding="utf-8")
        (self.bin / "herdr").chmod(0o755)

        result = self.run_script("redemoinho")

        self.assertEqual(result.returncode, 1)
        self.assertFalse(
            self.open_calls.exists(), "sem servidor, o workspace não é chamado"
        )

    def test_nao_chama_o_workspace_antes_do_servidor_subir(self):
        # Primeira chamada falha, segunda responde: o probe precisa vir antes do open.
        herdr = self.bin / "herdr"
        herdr.write_text(
            f"""#!{BASH}
set -u
if [[ ! -f {shlex.quote(str(self.root / "up"))} ]]; then
    touch {shlex.quote(str(self.root / "up"))}
    exit 1
fi
printf '%s\\n' "$*" >> {shlex.quote(str(self.calls))}
if [[ "$1 $2" == "workspace list" ]]; then
    cat {shlex.quote(str(self.workspaces))}
fi
exit 0
""",
            encoding="utf-8",
        )
        herdr.chmod(0o755)

        result = self.run_script("redemoinho", tries="5", pause="0")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.open_entries(), [f"open {self.cwd} --label redemoinho --ensure-agent"]
        )

    def test_exige_um_rotulo(self):
        result = self.run_script()

        self.assertEqual(result.returncode, 1)
        self.assertIn("uso: herdr-workspace", result.stderr)


if __name__ == "__main__":
    unittest.main()
