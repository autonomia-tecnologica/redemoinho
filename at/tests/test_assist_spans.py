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

from at import i18n
from at.core import assist, boot, jev, secrets
from at.data import schema, store

MAIN_KEY = "uma-frase-bem-longa"
NOW = datetime(2026, 10, 3, 9, 0)


class SpanCase(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.root = Path(self.scratch.name)
        self.env = mock.patch.dict(
            os.environ, {"AT_ROOT": str(self.root), "AT_LANG": "pt_BR"}
        )
        self.env.start()
        i18n.reset()
        schema.reset()
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()
        secrets.seal("jev", jev.SERVICE, "a-chave-do-jev", MAIN_KEY)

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


if __name__ == "__main__":
    unittest.main()
