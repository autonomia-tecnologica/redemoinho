"""`atchi ask`: a leitura aplica, e TODA escrita confirma antes de gravar.

A regra é uma só, e vale para as quatro escritas: `create`, `edit`, `cancel`
e `delete`. O `--yes` é o único jeito de aplicar: não há prompt, não há
segunda pergunta escondida, e uma invocação é uma frase. Uma `edit` mostra o
diff campo a campo; as outras mostram a proposta que vão executar.

A porta é `atchi.ui.ask`, e o `cli` é exercitado de verdade, porque é ele que
traduz o `--yes` em `confirmed=True`.
"""

from __future__ import annotations

import io
import os
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest import mock

from atchi import i18n
from atchi.core import boot
from atchi.data import schema, store
from atchi.tests import declared
from atchi.ui import ask as door
from atchi.ui.cli import main

NOW = datetime(2026, 9, 22, 10, 0)
ZONE = "BRT3"


class ConfirmCase(unittest.TestCase):
    """Uma Pasta de Trabalho própria, com as tabelas que o teste declara."""

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.root = Path(self.scratch.name)
        self.env = mock.patch.dict(
            os.environ,
            {"ATCHI_ROOT": str(self.root), "TZ": ZONE},
        )
        self.env.start()
        time.tzset()
        i18n.reset()
        schema.reset()
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()
        declared.install(declared.ITEM, declared.PROJETO)

    def tearDown(self):
        self.env.stop()
        time.tzset()
        i18n.reset()
        schema.reset()
        store.reset()
        self.scratch.cleanup()

    def ask(self, sentence: str, **kw):
        with declared.wording():
            return door.ask(sentence, now=NOW, **kw)

    def words(self, *args: str) -> tuple[int, str]:
        output = io.StringIO()
        with declared.wording(), redirect_stdout(output):
            code = main(list(args))
        return code, output.getvalue()

    def seed(self) -> None:
        self.ask("cria item comprar pão", confirmed=True)


class TheReadsApply(ConfirmCase):
    """`list` e `view` não mudam nada, então não pedem confirmação."""

    def test_list_runs_without_confirmation(self):
        self.seed()
        result = self.ask("lista item")
        self.assertEqual(result.kind, "answer")
        self.assertIn("comprar pão", result.text)

    def test_view_runs_without_confirmation(self):
        self.seed()
        result = self.ask("ver item 1")
        self.assertEqual(result.kind, "answer")
        self.assertIn("ITEM-1", result.text)


class TheWritesAsk(ConfirmCase):
    """As quatro escritas perguntam, e nada muda antes do `--yes`."""

    def test_create_asks_and_writes_nothing(self):
        result = self.ask("cria item comprar pão")
        self.assertEqual(result.kind, "question")
        self.assertEqual(result.confirm, "cria item comprar pão")
        self.assertIn("Confirma?", result.text)
        self.assertEqual(store.load("item"), [])

    def test_create_applies_when_confirmed(self):
        result = self.ask("cria item comprar pão", confirmed=True)
        self.assertEqual(result.kind, "answer")
        self.assertEqual(store.load("item")[0]["name"], "comprar pão")

    def test_edit_asks_with_the_field_diff(self):
        self.seed()
        result = self.ask("edita item 1 valor 5")
        self.assertEqual(result.kind, "question")
        self.assertIn("valor", result.text)
        self.assertIsNone(store.load("item")[0].get("value"))

    def test_edit_applies_when_confirmed(self):
        self.seed()
        result = self.ask("edita item 1 valor 5", confirmed=True)
        self.assertEqual(result.kind, "answer")
        self.assertEqual(store.load("item")[0]["value"], 5)

    def test_cancel_asks_and_keeps_the_row_open(self):
        self.seed()
        result = self.ask("cancela item 1 motivo sumiu")
        self.assertEqual(result.kind, "question")
        self.assertNotEqual(store.load("item")[0].get("status"), "cancelled")

    def test_cancel_applies_when_confirmed(self):
        self.seed()
        self.ask("cancela item 1 motivo sumiu", confirmed=True)
        row = store.load("item")[0]
        self.assertEqual(row["status"], "cancelled")
        self.assertIn("sumiu", row.get("desc", ""))

    def test_delete_asks_and_keeps_the_row(self):
        self.seed()
        result = self.ask("apaga item 1")
        self.assertEqual(result.kind, "question")
        self.assertEqual(len(store.load("item")), 1)

    def test_delete_applies_when_confirmed(self):
        self.seed()
        result = self.ask("apaga item 1", confirmed=True)
        self.assertEqual(result.kind, "answer")
        self.assertEqual(store.load("item"), [])

    def test_an_edit_of_a_row_that_does_not_exist_is_refused_not_asked(self):
        result = self.ask("edita item 56 valor 4")
        self.assertNotEqual(result.kind, "question")
        self.assertIn("56", result.text)
        self.assertEqual(store.load("item"), [])


class TheWordTakesYes(ConfirmCase):
    """`atchi ask ...` só aplica com `--yes`, e diz como repetir sem ele."""

    def test_a_write_without_yes_exits_one_and_says_how(self):
        code, text = self.words("ask", "cria item comprar pão")
        self.assertEqual(code, 1)
        self.assertIn("--yes", text)
        self.assertEqual(store.load("item"), [])

    def test_a_write_with_yes_applies(self):
        code, text = self.words("ask", "--yes", "cria item comprar pão")
        self.assertEqual(code, 0)
        self.assertIn("ITEM-1", text)
        self.assertEqual(store.load("item")[0]["name"], "comprar pão")

    def test_a_delete_with_yes_applies(self):
        self.words("ask", "--yes", "cria item comprar pão")
        code, _ = self.words("ask", "--yes", "apaga item 1")
        self.assertEqual(code, 0)
        self.assertEqual(store.load("item"), [])

    def test_a_read_without_yes_still_applies(self):
        self.words("ask", "--yes", "cria item comprar pão")
        code, text = self.words("ask", "lista item")
        self.assertEqual(code, 0)
        self.assertIn("comprar pão", text)


if __name__ == "__main__":
    unittest.main()
