"""Freio de nome de pessoa: o nome em lista do config da instância não aparece no público."""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import house_values  # noqa: E402


def _config(tmp_path: Path, text: str) -> Path:
    path = tmp_path / house_values.VALUES_FILE
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    return path


class HouseValues(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp_path = Path(folder.name)

    def test_inline_people_list_is_read(self):
        tmp_path = self.tmp_path
        config = _config(tmp_path, "values:\n  BORDER_SERVER_ADMIN_USERS: [alice]\n  BORDER_SERVER_GUEST_USERS: [bob, carol]\n")
        assert house_values.load_house_people(config) == {
            "BORDER_SERVER_ADMIN_USERS": ["alice"],
            "BORDER_SERVER_GUEST_USERS": ["bob", "carol"],
        }


    def test_block_people_list_is_read(self):
        tmp_path = self.tmp_path
        config = _config(tmp_path, "values:\n  BORDER_SERVER_ADMIN_USERS:\n    - alice\n")
        assert house_values.load_house_people(config) == {"BORDER_SERVER_ADMIN_USERS": ["alice"]}


    def test_name_in_public_file_is_caught(self):
        tmp_path = self.tmp_path
        _config(tmp_path, "values:\n  BORDER_SERVER_ADMIN_USERS: [alice]\n")
        (tmp_path / "public.txt").write_text("linha com alice no meio\n", encoding="utf-8")
        problems = house_values.house_value_problems(tmp_path, ["public.txt"], {})
        assert any("BORDER_SERVER_ADMIN_USERS" in problem for problem in problems)


    def test_name_inside_another_word_is_not_caught(self):
        tmp_path = self.tmp_path
        _config(tmp_path, "values:\n  BORDER_SERVER_ADMIN_USERS: [alice]\n")
        (tmp_path / "public.txt").write_text("malice\n", encoding="utf-8")
        assert house_values.house_value_problems(tmp_path, ["public.txt"], {}) == []


    def test_dns_provider_is_caught_outside_the_allowed_folders(self):
        allowed = "tools/desktop/redemoinho-cli/teach/board/anim/vendor/x.js"
        for name in (allowed, "compose.yaml"):
            path = self.tmp_path / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("id: provedorx-dns\n", encoding="utf-8")
        problems = house_values.house_value_problems(
            self.tmp_path, [allowed, "compose.yaml"], {"DNS_PROVIDER": "provedorx"})
        assert len(problems) == 1 and problems[0].startswith("compose.yaml:1")


    def test_without_instance_nothing_is_compared(self):
        tmp_path = self.tmp_path
        (tmp_path / "public.txt").write_text("alice\n", encoding="utf-8")
        assert house_values.house_value_problems(tmp_path, ["public.txt"], {}) == []


    def test_no_people_names_in_git_history(self):
        tmp_path = self.tmp_path
        """O histórico público não pode conter nome de pessoa da instância.

        As listas de nomes são lidas do config da instância e ficam num arquivo 0600; a linha de
        comando do `git grep` leva só o caminho, nunca o nome. Sem instância, o teste pula (CI).
        """
        repo = Path(__file__).resolve().parents[1]
        config = repo / house_values.VALUES_FILE
        if not config.is_file():
            self.skipTest("sem instance/redemoinho.yaml: nada a comparar")
        names = sorted({
            name
            for names in house_values.load_house_people(config).values()
            for name in names
            if len(name) >= house_values.MIN_PEOPLE_LENGTH
        })
        if not names:
            self.skipTest("a instância não declara nomes em BORDER_SERVER_ADMIN_USERS/BORDER_SERVER_GUEST_USERS")
        patterns = tmp_path / "names.txt"
        patterns.write_text("\n".join(names) + "\n", encoding="utf-8")
        patterns.chmod(0o600)
        commits = subprocess.run(
            ["git", "rev-list", "--all"], cwd=repo, capture_output=True, text=True, check=True,
        ).stdout.split()
        result = subprocess.run(
            ["git", "grep", "-w", "-f", str(patterns), *commits, "--", "."],
            cwd=repo, capture_output=True, text=True,
        )
        # 1 = nenhum achado; 0 = achou nome em algum blob do histórico.
        if result.returncode != 1:
            raise AssertionError("nome de pessoa em blob do histórico; reescreva o histórico")
        messages = subprocess.run(
            ["git", "log", "--all", "--format=%B"], cwd=repo, capture_output=True, text=True, check=True,
        ).stdout
        found = any(re.search(rf"\b{re.escape(name)}\b", messages, re.I) for name in names)
        assert not found, "nome de pessoa em mensagem de commit; reescreva o histórico"


if __name__ == "__main__":
    unittest.main()
