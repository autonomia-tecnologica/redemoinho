"""O catálogo e a leitura dele.

Estes testes não perguntam nada sobre a Pasta de Trabalho: eles fixam o catálogo
em si, que é a parte que não pode divergir. Há uma língua só, `pt_BR`, e não há
resolução de idioma: o catálogo viaja dentro do produto.
"""

from __future__ import annotations

import json
import unittest

from atchi import i18n


class TheCatalogue(unittest.TestCase):
    def test_there_is_one_language(self):
        self.assertEqual(i18n.CODE, "pt_BR")

    def test_every_block_carries_the_language(self):
        for block in i18n._block_files():
            with self.subTest(block=block.name):
                data = json.loads(block.read_text(encoding="utf-8"))
                self.assertIn("pt_BR", data)
                self.assertEqual(set(data), {"pt_BR"})


class Translation(unittest.TestCase):
    def setUp(self):
        i18n.reset()

    def tearDown(self):
        i18n.reset()

    def test_a_missing_key_answers_with_the_key(self):
        # Visible, never silent: an empty string would hide the defect.
        self.assertEqual(i18n.tr("nada.no.such.key"), "nada.no.such.key")

    def test_placeholders_are_filled_from_the_call(self):
        text = i18n.tr("install.done", word="atchi", link="/tmp/l", target="/tmp/t")
        self.assertIn("/tmp/l", text)

    def test_a_block_namespaces_the_keys_of_its_file(self):
        # `blocks/install.json` holds `done`, read as `install.done`.
        self.assertNotEqual(i18n.tr("install.done"), "install.done")

    def test_reset_reloads_the_catalogue(self):
        self.assertNotEqual(i18n.tr("install.done"), "install.done")
        i18n.reset()
        self.assertNotEqual(i18n.tr("install.done"), "install.done")


if __name__ == "__main__":
    unittest.main()
