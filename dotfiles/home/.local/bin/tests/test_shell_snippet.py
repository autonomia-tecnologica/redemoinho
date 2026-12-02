"""Testes do snippet de shell do Redemoinho (dotfiles/shell/redemoinho.zsh).

O snippet é o que a pessoa importa no .zshrc dela. Estes testes seguram duas coisas: ele não
leva nada pessoal para o repo público, e roda limpo num zsh de verdade com um $HOME falso.
"""

from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[5]
SNIPPET = ROOT / "dotfiles" / "shell" / "redemoinho.zsh"

# Tokens pessoais (aliases de provedor, caminhos de disco, jogos, Wine, PATH de agente,
# oh-my-zsh e tema). Só as linhas de código contam; comentário pode citar o nome.
PERSONAL = (
    "ccds", "ccor", "ccqw", "ccstrata", "RAW_INTERACTIONS", "WINE", "blender",
    "opencode", "ZSH_THEME", "/mnt/", "/home/user", "alias ", "ANTHROPIC",
)


def code_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]


class ShellSnippetTests(unittest.TestCase):
    def test_snippet_exists(self):
        self.assertTrue(SNIPPET.is_file(), SNIPPET)

    def test_snippet_has_no_personal_tokens_in_code(self):
        code = "\n".join(code_lines(SNIPPET.read_text(encoding="utf-8")))
        found = [token for token in PERSONAL if token in code]
        self.assertEqual(found, [])

    def test_snippet_puts_local_bin_first_on_path(self):
        self.assertIn('export PATH="$HOME/.local/bin:$PATH"', SNIPPET.read_text(encoding="utf-8"))

    def test_snippet_is_sourced_by_zsh_with_a_fake_home(self):
        zsh = shutil.which("zsh")
        if zsh is None:
            self.skipTest("zsh ausente")
        home = tempfile.mkdtemp(prefix="snippet-home-")
        try:
            env = {"PATH": os.environ["PATH"], "HOME": home}
            result = subprocess.run(
                [zsh, "-f", "-c", f'source "{SNIPPET}"; print -r -- "$PATH"; print -r -- "${{fpath[1]}}"'],
                env=env, capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            path_line, fpath_line = result.stdout.splitlines()[-2:]
            self.assertTrue(path_line.startswith(f"{home}/.local/bin:"), path_line)
            self.assertEqual(fpath_line, f"{home}/.local/share/zsh/site-functions")
        finally:
            shutil.rmtree(home, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
