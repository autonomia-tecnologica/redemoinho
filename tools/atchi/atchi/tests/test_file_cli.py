"""Os oito comandos de `Arquivos/` na CLI, de ponta a ponta."""

from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from atchi import i18n
from atchi.ui.cli import main, tree


class FileCli(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.root = Path(self.scratch.name)
        self.env = mock.patch.dict(
            os.environ, {"ATCHI_ROOT": str(self.root), "AT_LANG": "pt_BR"}
        )
        self.env.start()
        i18n.reset()

    def tearDown(self):
        self.env.stop()
        i18n.reset()
        self.scratch.cleanup()

    @property
    def library(self) -> Path:
        return self.root / "Arquivos"

    def run_words(self, *words: str, stdin: str | None = None) -> tuple[int, str]:
        output = io.StringIO()
        stack = mock.patch.object(sys, "stdin", io.StringIO(stdin)) if stdin is not None else None
        if stack is not None:
            stack.start()
        try:
            with redirect_stdout(output):
                code = main(list(words))
        finally:
            if stack is not None:
                stack.stop()
        return code, output.getvalue()

    def test_the_eight_words_are_in_the_help_and_in_the_tree(self):
        code, text = self.run_words("help")
        self.assertEqual(code, 0)
        for word in tree.FILE_ACTIONS:
            self.assertIn(word, text)
        for word in ("list", "find", "read", "write", "move", "copy", "delete", "mkdir"):
            self.assertIn(word, tree.FILE_ACTIONS)

    def test_the_whole_cycle_through_the_cli(self):
        code, text = self.run_words("write", "nota.md", "--text", "olá")
        self.assertEqual(code, 0, text)
        self.assertTrue((self.library / "nota.md").is_file())

        code, text = self.run_words("list")
        self.assertEqual(code, 0)
        self.assertIn("nota.md", text)

        code, text = self.run_words("read", "nota.md")
        self.assertEqual(code, 0)
        self.assertEqual(text, "olá\n")

        code, text = self.run_words("find", "*.md")
        self.assertEqual(code, 0)
        self.assertIn("nota.md", text)

        code, _ = self.run_words("mkdir", "sub")
        self.assertEqual(code, 0)
        code, _ = self.run_words("copy", "nota.md", "sub/copia.md")
        self.assertEqual(code, 0)
        code, _ = self.run_words("move", "sub/copia.md", "sub/movida.md")
        self.assertEqual(code, 0)
        self.assertTrue((self.library / "sub" / "movida.md").is_file())

        code, _ = self.run_words("delete", "sub", "-r", "--force")
        self.assertEqual(code, 0)
        self.assertFalse((self.library / "sub").exists())

    def test_write_without_text_reads_stdin(self):
        code, _ = self.run_words("write", "entrada.md", stdin="do stdin\n")
        self.assertEqual(code, 0)
        self.assertEqual((self.library / "entrada.md").read_text(encoding="utf-8"),
                         "do stdin\n")

    def test_a_list_and_a_find_that_find_nothing_exit_zero(self):
        code, _ = self.run_words("list")
        self.assertEqual(code, 0)
        code, _ = self.run_words("find", "*.md")
        self.assertEqual(code, 0)
        self.assertFalse((self.root / "App").exists())
        self.assertFalse(self.library.exists())

    def test_overwrite_without_force_is_a_refusal(self):
        self.assertEqual(self.run_words("write", "nota.md", "--text", "um")[0], 0)
        code, text = self.run_words("write", "nota.md", "--text", "dois")
        self.assertEqual(code, 1)
        self.assertIn("--force", text)
        self.assertEqual((self.library / "nota.md").read_text(encoding="utf-8"), "um")

    def test_a_wrong_argument_is_a_usage_error(self):
        self.assertEqual(self.run_words("read")[0], 2)
        self.assertEqual(self.run_words("write", "a", "b")[0], 2)
        self.assertEqual(self.run_words("list", "--nada")[0], 2)
        self.assertEqual(self.run_words("move", "a")[0], 2)
        self.assertEqual(self.run_words("mkdir")[0], 2)

    def test_delete_without_force_is_refused(self):
        self.assertEqual(self.run_words("write", "nota.md", "--text", "x")[0], 0)
        code, text = self.run_words("delete", "nota.md")
        self.assertEqual(code, 1)
        self.assertIn("--force", text)
        self.assertTrue((self.library / "nota.md").exists())

    def test_read_respects_max_bytes(self):
        self.assertEqual(self.run_words("write", "nota.md", "--text", "12345")[0], 0)
        self.assertEqual(self.run_words("read", "nota.md")[0], 0)
        self.assertEqual(self.run_words("read", "nota.md", "--max-bytes", "2")[0], 1)
        self.assertEqual(self.run_words("read", "nota.md", "--max-bytes=99")[0], 0)


if __name__ == "__main__":
    unittest.main()
