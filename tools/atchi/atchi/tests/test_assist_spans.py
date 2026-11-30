"""O Jev escolhe os TRECHOS: a gíria da ação não vira `text`.

O Jev decide a ação e a tabela (o canônico) e aponta ONDE, na frase, elas
estão escritas (o trecho). O código gasta os trechos apontados antes de ler os
argumentos — que é o que impede `joga` de virar o `text` da tarefa. Uma LEITURA
aplica direto; uma ESCRITA sempre pergunta, e a frase canônica que o
"Confirmar" reenvia fecha em vez de re-perguntar ao Jev para sempre.
"""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest import mock

from atchi import i18n
from atchi.core import assist, boot, jev, secrets
from atchi.data import schema, store
from atchi.nlu.proposal import Proposal
from atchi.nlu.reading import Question
from atchi.tests import declared

MAIN_KEY = "uma-frase-bem-longa"
NOW = datetime(2026, 10, 3, 9, 0)


class SpanCase(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.root = Path(self.scratch.name)
        self.env = mock.patch.dict(
            os.environ, {"ATCHI_ROOT": str(self.root), "AT_LANG": "pt_BR"}
        )
        self.env.start()
        i18n.reset()
        schema.reset()
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()
        secrets.seal("jev", jev.SERVICE, "a-chave-do-jev", MAIN_KEY)
        declared.install(declared.ITEM, declared.PROJETO)

    def tearDown(self):
        self.env.stop()
        i18n.reset()
        schema.reset()
        store.reset()
        self.scratch.cleanup()

    def answer(self, action: str, table: str, action_span: str = jev.NONE,
               table_span: str = jev.NONE, confidence: float = 0.99):
        def post(url, body, headers, timeout):
            return json.dumps({"answers": {
                "action": {"choice": action, "confidence": confidence},
                "table": {"choice": table, "confidence": confidence},
                "action_span": {"choice": action_span, "confidence": confidence},
                "table_span": {"choice": table_span, "confidence": confidence},
            }}).encode("utf-8")
        return post

    def read(self, text: str, action: str, table: str,
             action_span: str = jev.NONE, table_span: str = jev.NONE):
        return assist.decide(
            text, language="pt_BR", now=NOW, main_key=MAIN_KEY,
            transport=self.answer(action, table, action_span, table_span),
        )


class TheAgreement(SpanCase):
    def test_a_readable_sentence_still_goes_through_jev(self):
        # SEM atalho: mesmo uma frase que o matcher lê passa pelo Jev. Uma LEITURA
        # aplica direto — o Jev decidiu, e isso é visível.
        found = self.read("lista os itens", "list", "item", "lista", "itens")
        self.assertIsInstance(found, Proposal)
        self.assertEqual((found.action, found.table), ("list", "item"))

    def test_the_spans_are_stored_with_the_decision(self):
        self.read("joga os itens", "list", "item", "joga", "itens")
        guess = assist._cached(assist._key("joga os itens", "pt_BR"))
        self.assertEqual((guess.action_span, guess.table_span), ("joga", "itens"))


class TheSlang(SpanCase):
    # `papel` is the product vocabulary's own word for the role table, so the
    # confirmed sentence can name it; the slang is the Jev's span, never text.

    def test_it_confirms_with_a_canonical_sentence_and_not_the_slang(self):
        # A ESCRITA sempre pergunta — e a pergunta traz a frase canônica, sem a gíria.
        found = self.read("bota uma penca", "create", "role", "bota", "penca")
        self.assertIsInstance(found, Question)
        self.assertEqual(found.key, assist.ASK_KEY)
        self.assertNotIn("bota", found.text)
        self.assertNotIn("penca", found.text)
        self.assertIn("papel", found.text)

    def test_the_confirmed_canonical_sentence_reads_without_jev(self):
        # O que o "Confirmar" reenvia é a frase canônica MARCADA (`confirmed`):
        # `propose` a lê SÓ com o matcher — não volta a perguntar ao Jev.
        from atchi.nlu import propose
        with mock.patch.object(jev, "_post", side_effect=AssertionError("no Jev")):
            found = propose("criar papel auditor sozinho", language="pt_BR",
                            confirmed=True, now=NOW)
        self.assertIsInstance(found, Proposal)
        self.assertEqual(found.table, "role")

    def test_the_slang_action_does_not_leak_into_the_text(self):
        # `bota` é a ação em gíria; ela não pode virar o nome do papel novo.
        found = self.read("bota penca comprar leite", "create", "role", "bota", "penca")
        self.assertIsInstance(found, Question)
        from atchi.nlu import propose
        proposal = propose(found.text, confirmed=True, now=NOW)
        self.assertIsInstance(proposal, Proposal)
        self.assertNotIn("bota", proposal.values.get("name", ""))
        self.assertIn("comprar leite", proposal.values.get("name", ""))


if __name__ == "__main__":
    unittest.main()
