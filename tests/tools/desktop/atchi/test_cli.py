"""Dispatch: qual palavra chega a quê, e o que custa uma palavra desconhecida.

`atchi` sem palavra imprime a ajuda. O módulo sob teste aqui é o despacho, e
nenhum caminho dele abre servidor nem janela.
"""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from atchi import __version__, i18n
from atchi.core import boot
from atchi.ui.cli import OK, main, tree


class Dispatch(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(
            os.environ,
            {"ATCHI_ROOT": str(Path(self.scratch.name))},
        )
        self.env.start()
        i18n.reset()
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()

    def tearDown(self):
        self.env.stop()
        i18n.reset()
        self.scratch.cleanup()

    def run_words(self, *words: str) -> tuple[int, str]:
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(list(words))
        return code, output.getvalue()

    def test_help_offers_every_word_it_dispatches(self):
        code, text = self.run_words("help")
        self.assertEqual(code, 0)
        for node in tree.roots():
            self.assertIn(node.name, text)

    def test_ajuda_is_help(self):
        self.assertEqual(self.run_words("ajuda"), self.run_words("help"))
        code, _ = self.run_words("ajuda", "extra")
        self.assertEqual(code, 2)

    def test_version_answers_with_the_packaged_version(self):
        code, text = self.run_words("version")
        self.assertEqual(code, 0)
        self.assertIn(__version__, text)

    def test_no_word_at_all_prints_the_help(self):
        code, text = self.run_words()
        self.assertEqual(code, OK)
        self.assertEqual(text, self.run_words("help")[1])
        for node in tree.roots():
            self.assertIn(node.name, text)

    def test_an_unknown_word_is_a_usage_error(self):
        code, text = self.run_words("nowhere")
        self.assertEqual(code, 2)
        self.assertIn("nowhere", text)

    def test_a_word_that_takes_no_argument_says_so(self):
        code, _ = self.run_words("help", "extra")
        self.assertEqual(code, 2)

    def test_a_word_that_takes_an_argument_keeps_help_as_the_argument(self):
        code, text = self.run_words("search", "help")
        self.assertEqual(code, OK)
        self.assertNotIn("atchi search", text)

    def test_the_language_word_is_gone(self):
        code, text = self.run_words("lang")
        self.assertEqual(code, 2)
        self.assertIn("lang", text)


if __name__ == "__main__":
    unittest.main()
