"""Testes do ai-agent: monta a linha do Ghostty sem abrir janela.

O PATH do processo é só a pasta temporária com um `ghostty` falso; nada do
desktop é aberto. Rode com: python3 -m unittest discover -s
tests/dotfiles/home/.local/bin
"""

from __future__ import annotations

import shlex
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
SCRIPT = ROOT / "dotfiles/home/.local/bin/ai-agent"
BASH = shutil.which("bash") or "/bin/bash"


class AiAgentTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.home = self.root / "home"
        (self.home / "Repos/redemoinho").mkdir(parents=True)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.log = self.root / "args"
        ghostty = self.bin / "ghostty"
        ghostty.write_text(
            f"#!{BASH}\nprintf '%s\\n' \"$@\" > {shlex.quote(str(self.log))}\n",
            encoding="utf-8",
        )
        ghostty.chmod(0o755)

    def tearDown(self):
        self._tmp.cleanup()

    def run_agent(self, *args):
        env = {"PATH": str(self.bin), "HOME": str(self.home)}
        return subprocess.run(
            [BASH, str(SCRIPT), *args],
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
        )

    def ghostty_args(self):
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def test_herdr_abre_o_herdr_no_ghostty(self):
        result = self.run_agent("herdr")

        self.assertEqual(result.returncode, 0, result.stderr)
        args = self.ghostty_args()
        self.assertEqual(args[:3], ["-e", "zsh", "-ic"])
        self.assertIn(f"cd {self.home / 'Repos/redemoinho'}", args[3])
        self.assertIn("&& herdr; exec zsh", args[3])
        self.assertNotIn("herdr-workspace", args[3])

    def test_claude_continua(self):
        for agent in ("claude",):
            with self.subTest(agent=agent):
                self.log.unlink(missing_ok=True)
                result = self.run_agent(agent)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"&& {agent}; exec zsh", self.ghostty_args()[3])

    def test_agente_invalido_mostra_o_uso(self):
        result = self.run_agent("nope")

        self.assertEqual(result.returncode, 2)
        self.assertIn("uso: ai-agent claude|herdr", result.stderr)
