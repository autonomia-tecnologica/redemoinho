"""The global search (B-21, /3): the engine and `at-cli search`.

No network and no model. Each test has its own Working Folder in a scratch
directory, so what one writes is never what another finds.
"""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from at import i18n
from at.core import boot, paths, search, tables
from at.ui.cli import main


class Search(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(
            os.environ,
            {"AT_ROOT": str(Path(self.scratch.name)), "AT_LANG": "pt_BR"},
        )
        self.env.start()
        i18n.reset()
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()

    def tearDown(self):
        self.env.stop()
        i18n.reset()
        self.scratch.cleanup()

    def put(self, name: str, data: bytes | str) -> Path:
        where = paths.prose_dir() / name
        where.parent.mkdir(parents=True, exist_ok=True)
        where.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        return where

    def run_words(self, *words: str) -> tuple[int, str]:
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(list(words))
        return code, output.getvalue()


class TheEngine(Search):
    def test_a_file_is_found_by_its_name(self):
        self.put("Receitas/bolo-de-cenoura.md", "outra coisa")
        hits = search.search("CENOURA")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["kind"], "file")
        self.assertEqual(hits[0]["id"], "Receitas/bolo-de-cenoura.md")
        self.assertEqual(hits[0]["field"], "name")


    def test_a_binary_is_not_read(self):
        self.put("dado.bin", b"\0\0segredo\0")
        self.assertEqual(search.search("segredo"), [])

    def test_a_file_over_the_ceiling_is_found_by_name_only(self):
        self.put("grande.txt", "agulha" + "x" * (search.MAX_CONTENT_BYTES + 1))
        hits = search.search("agulha")
        self.assertEqual(hits, [])
        self.assertEqual(len(search.search("grande")), 1)



    def test_the_limit_caps_the_hits(self):
        self.put("a.md", "x\nx\nx\nx")
        self.assertEqual(len(search.search("x", limit=2)), 2)



    def test_an_opaque_field_never_answers(self):
        for declared in __import__("at.data.schema", fromlist=["x"]).declared():
            table = str(declared["id"])
            for name in search.searchable(table):
                self.assertIsNone(tables.opaque(table, name))


class TheWord(Search):

    def test_nothing_found_is_not_a_failure(self):
        code, text = self.run_words("search", "inexistente")
        self.assertEqual(code, 0)
        self.assertIn("inexistente", text)

    def test_the_term_is_one_argument(self):
        self.assertEqual(self.run_words("search")[0], 2)
        self.assertEqual(self.run_words("search", "a", "b")[0], 2)


    def test_the_help_offers_the_word(self):
        self.assertIn("search", self.run_words("help")[1])


if __name__ == "__main__":
    unittest.main()
