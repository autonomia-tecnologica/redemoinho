"""Freio do `.zshrc` público (`dotfiles/home/.zshrc`) e do carregamento do oh-my-zsh.

O `.zshrc` é material público: tem de estar versionado (não ignorado), não pode carregar o nome
de usuário em caminho e não pode morrer calado quando o clone do oh-my-zsh falta. O oh-my-zsh em
si não é versionado: quem o instala é a role `trusted_device_dotfiles` (tag `ohmyzsh`), e o teste com o
zsh de verdade usa um `$HOME` falso, sem rede.
"""

from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[5]
ZSHRC = ROOT / "dotfiles" / "home" / ".zshrc"


def code(text: str) -> str:
    """Só as linhas de código contam; comentário pode citar caminho e nome."""
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))


def run_zsh(home: str, script: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["zsh", "-f", "-c", f'source "{ZSHRC}"; {script}'],
        env={"PATH": os.environ["PATH"], "HOME": home},
        capture_output=True,
        text=True,
        check=False,
    )


class PublicZshrc(unittest.TestCase):
    def test_exists(self):
        self.assertTrue(ZSHRC.is_file(), ZSHRC)

    def test_has_no_user_name_in_path(self):
        text = code(ZSHRC.read_text(encoding="utf-8"))
        found = [line for line in text.splitlines() if "/home/" in line]
        self.assertEqual(found, [], "caminho com nome de usuário no .zshrc público; use $HOME")

    def test_is_versioned_and_not_ignored(self):
        git = shutil.which("git")
        if git is None:
            self.skipTest("git ausente")
        ignored = subprocess.run(
            [git, "check-ignore", "-q", "dotfiles/home/.zshrc"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(ignored.returncode, 0, "dotfiles/home/.zshrc está no .gitignore")
        tracked = subprocess.run(
            [git, "ls-files", "--error-unmatch", "dotfiles/home/.zshrc"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(tracked.returncode, 0, "dotfiles/home/.zshrc não está versionado")

    def test_without_oh_my_zsh_warns_and_keeps_the_shell_usable(self):
        if shutil.which("zsh") is None:
            self.skipTest("zsh ausente")
        home = tempfile.mkdtemp(prefix="zshrc-sem-omz-")
        try:
            result = run_zsh(home, 'print -r -- "ok"')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("oh-my-zsh ausente", result.stderr)
            self.assertIn("--tags ohmyzsh", result.stderr)
            self.assertIn("ok", result.stdout)
        finally:
            shutil.rmtree(home, ignore_errors=True)

    def test_sources_the_oh_my_zsh_file_when_it_exists(self):
        if shutil.which("zsh") is None:
            self.skipTest("zsh ausente")
        home = tempfile.mkdtemp(prefix="zshrc-com-omz-")
        try:
            omz = pathlib.Path(home) / ".oh-my-zsh"
            omz.mkdir()
            (omz / "oh-my-zsh.sh").write_text("ZSH_THEME_LOADED=1\n", encoding="utf-8")
            result = run_zsh(home, 'print -r -- "theme=$ZSH_THEME_LOADED"')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("theme=1", result.stdout)
            self.assertNotIn("oh-my-zsh ausente", result.stderr)
        finally:
            shutil.rmtree(home, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
