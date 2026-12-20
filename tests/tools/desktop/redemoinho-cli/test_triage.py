"""`redemoinho triagem` (har-209): evidence per source, the candidate outcome and the autonomy level."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

CLI = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
sys.path.insert(0, str(CLI))
sys.path.insert(0, str(CLI / "triagem"))

from redemoinho_triagem import command  # noqa: E402


def make_repo(tmp):
    cli = tmp / "tools" / "desktop" / "redemoinho-cli"
    (cli / "ext").mkdir(parents=True)
    (cli / "commands.json").write_text(json.dumps({
        "schema": 2, "extensions": ["tools/desktop/redemoinho-cli/ext"],
        "commands": {"backlog": {"description": "tarefas e fila da sessão", "builtin": True, "autonomy": "log"},
                     "doctor": {"description": "confere a instalação", "builtin": True}}}), encoding="utf-8")
    (cli / "ext" / "redemoinho-extension.json").write_text(json.dumps({
        "commands": {"teach": {"description": "grava aula ao vivo no OBS", "subcommands": {"polish": "edita a gravação"}}}}),
        encoding="utf-8")
    (tmp / "decisions" / "data").mkdir(parents=True)
    (tmp / "decisions" / "data" / "x.jsonl").write_text(
        json.dumps({"id": "sec-200", "topic": "credential", "text": "A IA usa a credencial só por uma ferramenta"}) + "\n",
        encoding="utf-8")
    (tmp / "backlog").mkdir()
    (tmp / "backlog" / "backlog.jsonl").write_text(
        json.dumps({"record": "task", "id": 7, "title": "Publicar vídeo no YouTube", "fields": {}}) + "\n", encoding="utf-8")
    (tmp / "extras").mkdir()
    return cli


class TriageTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.cli = make_repo(Path(self._tmp.name))

    def run_triage(self, text):
        return command.triage(text, root=self.cli)

    def test_existing_command_with_declared_level(self):
        result = self.run_triage("ver a fila de tarefas da sessão")
        self.assertEqual(result["outcome"], "exists")
        self.assertEqual(result["found"]["commands"][0][0], "backlog")
        self.assertEqual((result["level"], result["declared"]), ("log", True))

    def test_extension_command_is_found(self):
        self.assertEqual(self.run_triage("gravar aula ao vivo no OBS")["found"]["commands"][0][0], "teach")

    def test_partial_when_only_backlog_matches(self):
        result = self.run_triage("subir o vídeo no youtube")
        self.assertEqual(result["outcome"], "incomplete")
        self.assertEqual(result["found"]["backlog"][0][0], "#7")

    def test_missing_proposes_and_defaults_to_propose_level(self):
        result = self.run_triage("rotacionar a chave do cofre")
        self.assertEqual((result["outcome"], result["level"], result["declared"]), ("missing", "propose", False))

    def test_synonym_and_plural_reach_the_same_word(self):
        self.assertEqual(command.words("postar vídeos"), command.words("publicar vídeo"))

    def test_main_prints_the_autonomy_line_and_rejects_empty(self):
        said, errors = [], []
        strings = json.loads((CLI / "triagem" / "i18n" / "pt-BR.json").read_text(encoding="utf-8"))
        ctx = SimpleNamespace(
            t=lambda key, **kw: strings.get(key, key).format(**kw),
            out=SimpleNamespace(say=said.append, err=errors.append),
            paths=SimpleNamespace(repo=self.cli.parents[2]))
        self.assertEqual(command.main(ctx, ["gravar", "aula", "ao", "vivo"]), 0)
        self.assertIn("Autonomia da IA", "\n".join(said))
        self.assertEqual(command.main(ctx, []), 2)


if __name__ == "__main__":
    unittest.main()
