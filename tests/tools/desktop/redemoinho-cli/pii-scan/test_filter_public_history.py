"""Testes do filter_public_history.py: reescrita de um repo git descartável.

Nada aqui usa dado real: o repo é criado num diretório temporário, com autor fictício, uma
imagem em `tools/photo-to-ascii/sample.jpg`, a lista de falso positivo do corretor e um caminho
pessoal fictício. O teste
roda o `git filter-repo` de verdade e confere o resultado por contagem e por git, sem imprimir
valor. Se o binário não estiver no PATH, o teste é pulado.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5] / "tools" / "desktop" / "redemoinho-cli" / "pii-scan"
SCRIPT = ROOT / "filter_public_history.py"
GENERIC = "redemoinho <redemoinho@users.noreply.github.com>"


def filter_repo() -> str | None:
    found = shutil.which("git-filter-repo")
    if found:
        return found
    local = Path.home() / ".local" / "bin" / "git-filter-repo"
    return str(local) if local.is_file() else None


@unittest.skipIf(filter_repo() is None, "git-filter-repo não está instalado")
class FilterPublicHistoryTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="filter-history-test-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Pessoa Teste")
        self.git("config", "user.email", "pessoa@example.test")
        self.git("config", "core.hooksPath", "/dev/null")
        self.git("config", "commit.gpgsign", "false")
        self.write("tools/photo-to-ascii/sample.jpg", "imagem\n")
        self.write("tools/ai-workspace/docs/image.png", "imagem\n")
        self.write("docs/personal.md", "caminho /home/pessoa\n")
        self.write(
            "dotfiles/home/.config/nvim/ltex/hiddenFalsePositives.pt-BR.txt", "frase pessoal\n"
        )
        self.write("README.md", "texto comum\n")
        self.commit("commit inicial")

    def git(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", *args], cwd=self.repo, capture_output=True, text=True, check=True
        )

    def write(self, rel: str, text: str) -> None:
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self, message: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def values(self, inside: bool = False) -> Path:
        data = {
            "authors": [{"name": "Pessoa Teste", "email": "pessoa@example.test"}],
            "replace": [{"find": "/home/pessoa", "replace": "/home/exemplo"}],
            "messages": [{"find": "Anthropic", "replace": "modelo"}],
        }
        path = (self.repo if inside else self.root) / "values.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def env(self) -> dict[str, str]:
        env = dict(os.environ)
        tool = filter_repo()
        if tool:
            env["PATH"] = f"{Path(tool).parent}{os.pathsep}{env.get('PATH', '')}"
        return env

    def run_script(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [str(SCRIPT), *args],
            cwd=self.root,
            capture_output=True,
            text=True,
            env=self.env(),
            check=False,
        )

    def test_rewrite_anonymizes_authors_removes_paths_and_replaces_text(self):
        values = self.values()
        map_out = self.root / "commit-map"
        result = self.run_script(str(self.repo), "--values", str(values), "--map-out", str(map_out))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("commits: 1 -> 1", result.stdout)
        self.assertNotIn("Pessoa Teste", result.stdout)
        self.assertTrue(map_out.is_file())

        authors = self.git("log", "--all", "--format=%an <%ae>").stdout.strip().splitlines()
        self.assertEqual(set(authors), {GENERIC})
        readme = self.git("show", "HEAD:docs/personal.md").stdout
        self.assertEqual(readme, "caminho /home/exemplo\n")
        objects = self.git("rev-list", "--objects", "--all").stdout
        self.assertNotIn("tools/photo-to-ascii/sample.jpg", objects)
        self.assertNotIn("tools/ai-workspace/docs/image.png", objects)
        self.assertNotIn("dotfiles/home/.config/nvim/ltex/hiddenFalsePositives.pt-BR.txt", objects)
        self.assertIn("README.md", objects)

    def test_message_replacement_does_not_touch_file_content(self):
        self.write("docs/anthropic.md", "Anthropic no conteúdo\n")
        self.commit("mensagem Anthropic")
        result = self.run_script(
            str(self.repo), "--values", str(self.values()),
            "--map-out", str(self.root / "map"),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("modelo", self.git("log", "-1", "--format=%B").stdout)
        self.assertNotIn("Anthropic", self.git("log", "-1", "--format=%B").stdout)
        self.assertIn("Anthropic", self.git("show", "HEAD:docs/anthropic.md").stdout)

    def test_values_inside_the_clone_is_refused(self):
        result = self.run_script(
            str(self.repo), "--values", str(self.values(inside=True)),
            "--map-out", str(self.root / "map"),
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("dentro do clone", result.stderr)

    def test_dirty_clone_is_refused(self):
        self.write("README.md", "sujo\n")
        result = self.run_script(
            str(self.repo), "--values", str(self.values()),
            "--map-out", str(self.root / "map"),
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("mudança não commitada", result.stderr)


if __name__ == "__main__":
    unittest.main()
