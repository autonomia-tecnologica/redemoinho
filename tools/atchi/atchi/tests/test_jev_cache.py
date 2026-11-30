"""O cache das leituras do Jev: a frase repetida não volta à rede.

O Jev é um serviço de FORA, e cada leitura é uma chamada. O cache guarda o que
ele respondeu, por frase normalizada + idioma, e a repetida responde sem rede e
sem chave — a decisão já está na pasta. O que estes testes prendem: o que o Jev
respondeu fica guardado, a segunda vez não toca o transporte, a chave do cache
ignora caixa/acento/pontuação, e uma entrada que o motor não reconhece mais é
um miss (o cache não serve lixo).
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
from atchi.core import assist, boot, jev, paths
from atchi.core import io as core_io
from atchi.data import schema, store
from atchi.tests import declared

NOW = datetime(2026, 10, 3, 9, 0)


def answer(action: str, table: str, confidence: float) -> bytes:
    return json.dumps(
        {
            "answers": {
                "action": {"type": "choice", "choice": action,
                           "probabilities": {}, "confidence": confidence},
                "table": {"type": "choice", "choice": table,
                          "probabilities": {}, "confidence": confidence},
            },
        }
    ).encode("utf-8")


class CacheCase(unittest.TestCase):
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
        declared.install(declared.ITEM, declared.PROJETO)

    def tearDown(self):
        self.env.stop()
        i18n.reset()
        schema.reset()
        store.reset()
        self.scratch.cleanup()

    def credential(self) -> None:
        os.environ["ATCHI_JEV_API_KEY"] = "a-chave-do-jev"

    def transport(self, action: str = "list", table: str = "item",
                  confidence: float = 0.99, calls: list | None = None):
        def post(url, body, headers, timeout):
            if calls is not None:
                calls.append(1)
            return answer(action, table, confidence)
        return post


class TheStore(CacheCase):
    """What Jev answered is kept, once, in the service's own file."""

    def test_what_jev_answered_is_kept(self):
        self.credential()
        assist.decide("joga os itens", language="pt_BR", now=NOW,
                      transport=self.transport("list", "item"))
        entry = core_io.read_json(assist.cache_file(), default={})[
            assist._key("joga os itens", "pt_BR")]
        self.assertEqual((entry["action"], entry["table"]), ("list", "item"))
        self.assertTrue(assist.cache_file().is_relative_to(paths.service_dir("jev")))

    def test_two_sentences_are_two_entries(self):
        self.credential()
        assist.decide("joga os itens", language="pt_BR", now=NOW,
                      transport=self.transport("list", "item"))
        assist.decide("bota o item", language="pt_BR", now=NOW,
                      transport=self.transport("create", "item"))
        self.assertEqual(len(core_io.read_json(assist.cache_file(), default={})), 2)


class TheKey(CacheCase):
    """The key is the sentence as a person means it: case, accent and punctuation
    do not make a new entry, and the language does."""

    def test_case_accent_and_punctuation_do_not_matter(self):
        self.assertEqual(assist._key("Joga, os ITENS!", "pt_BR"),
                         assist._key("joga os itens", "pt_BR"))
        self.assertEqual(assist._key("jóga os itens", "pt_BR"),
                         assist._key("joga os itens", "pt_BR"))

    def test_the_language_is_part_of_the_key(self):
        self.assertNotEqual(assist._key("list items", "pt_BR"),
                            assist._key("list items", "en_US"))

    def test_the_key_is_a_sha256_hash_and_not_the_phrase(self):
        key = assist._key("joga os itens", "pt_BR")
        self.assertEqual(len(key), 64)
        self.assertTrue(all(character in "0123456789abcdef" for character in key))
        self.assertNotIn("joga", key)
        self.assertNotIn("pt_BR", key)


class TheHit(CacheCase):
    def test_a_repeated_sentence_needs_no_key_and_no_network(self):
        self.credential()
        first = assist.decide("joga os itens", language="pt_BR", now=NOW,
                              transport=self.transport("list", "item"))
        os.environ.pop("ATCHI_JEV_API_KEY", None)
        calls: list = []

        def network(url, body, headers, timeout):
            calls.append(1)
            raise jev.JevError("sem rede")

        again = assist.decide("joga os itens", language="pt_BR", now=NOW,
                              transport=network)
        self.assertEqual(calls, [])
        self.assertEqual((again.action, again.table), (first.action, first.table))


    def test_the_switch_off_is_a_miss_even_with_a_cache(self):
        self.credential()
        assist.decide("joga os itens", language="pt_BR", now=NOW,
                      transport=self.transport())
        from atchi.core import settings
        settings.save({**settings.load(), assist.SWITCH: False})
        self.assertIsNone(
            assist.decide("joga os itens", language="pt_BR", now=NOW,
                          transport=self.transport())
        )


class TheStaleEntry(CacheCase):
    def test_an_entry_under_the_old_raw_key_is_not_read_and_the_file_remains(self):
        # A versão anterior gravava `idioma:frase`; a chave agora é um hash. A
        # entrada antiga é um miss — e o arquivo não é apagado: o que outra
        # versão escreveu não é desta para destruir.
        old_key = f"pt_BR:{assist._normalize('joga os itens')}"
        entry = {
            "action": "list", "action_confidence": 0.99,
            "table": "item", "table_confidence": 0.99,
            "intent": jev.NONE,
        }
        core_io.atomic_write_text(
            assist.cache_file(),
            json.dumps({old_key: entry}, ensure_ascii=False) + "\n",
        )
        self.assertIsNone(assist._cached(assist._key("joga os itens", "pt_BR")))
        self.assertIn(old_key, core_io.read_json(assist.cache_file(), default={}))

    def test_a_table_the_folder_no_longer_declares_is_a_miss(self):
        self.credential()
        key = assist._key("joga os itens", "pt_BR")
        assist._remember(key, jev.Decision("list", 0.99, "item", 0.99))
        self.assertIsNotNone(assist._cached(key))
        (paths.data_dir() / schema.SCHEMA_DIR / "item.json").unlink()
        schema.reset()
        self.assertIsNone(assist._cached(key), "uma tabela já sem declaração foi servida")

    def test_an_entry_the_engine_does_not_know_is_a_miss(self):
        key = assist._key("frase velha", "pt_BR")
        assist._remember(
            key, jev.Decision("nao-existe", 0.99, "nope", 0.99)
        )
        self.assertIsNone(assist._cached(key), "uma ação morta foi servida do cache")
        # E o `decide` a trata como miss: sem chave, não há credencial, e a
        # frase volta ao matcher (None).
        self.assertIsNone(
            assist.decide("frase velha", language="pt_BR", now=NOW)
        )


if __name__ == "__main__":
    unittest.main()
