"""`--json` dos comandos de arquivo: UM objeto por execução, com os campos do ato."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from atchi import i18n
from atchi.ui.cli import main


class FileJson(unittest.TestCase):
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

    def say(self, *words: str, stdin: str | None = None) -> tuple[int, dict]:
        if "--json" not in words:
            words = ("--json", *words)
        out = io.StringIO()
        stack = mock.patch.object(sys, "stdin", io.StringIO(stdin)) if stdin is not None else None
        if stack is not None:
            stack.start()
        try:
            with redirect_stdout(out):
                code = main(list(words))
        finally:
            if stack is not None:
                stack.stop()
        text = out.getvalue()
        self.assertEqual(len(text.strip().splitlines()), 1, text)
        body = json.loads(text)
        self.assertEqual(body["code"], code)
        self.assertEqual(body["ok"], code == 0)
        self.assertIn("message", body)
        return code, body

    def test_write_carries_path_and_bytes(self):
        code, body = self.say("write", "nota.md", "--text", "olá", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(body["path"], "nota.md")
        self.assertEqual(body["bytes"], 4)
        self.assertFalse(body["append"])

    def test_write_from_stdin_carries_the_same_fields(self):
        code, body = self.say("--json", "write", "nota.md", stdin="x\n")
        self.assertEqual(code, 0)
        self.assertEqual(body["path"], "nota.md")
        self.assertEqual(body["bytes"], 2)

    def test_list_carries_the_entries_and_the_path(self):
        self.say("write", "nota.md", "--text", "x")
        code, body = self.say("--json", "list")
        self.assertEqual(code, 0)
        self.assertIn("nota.md", body["entries"])
        self.assertEqual(body["path"], "")

    def test_find_carries_matches_and_pattern(self):
        self.say("write", "a/nota.md", "--text", "x", "--parents")
        code, body = self.say("--json", "find", "*.md")
        self.assertEqual(code, 0)
        self.assertEqual(body["matches"], ["Bem-vindo.md", "a/nota.md"])
        self.assertEqual(body["pattern"], "*.md")

    def test_read_carries_text_and_bytes(self):
        self.say("write", "nota.md", "--text", "linha\n")
        code, body = self.say("--json", "read", "nota.md")
        self.assertEqual(code, 0)
        self.assertEqual(body["text"], "linha\n")
        self.assertEqual(body["bytes"], 6)
        self.assertIn("linha", body["message"])

    def test_move_carries_the_two_paths(self):
        self.say("write", "um.md", "--text", "x")
        code, body = self.say("--json", "move", "um.md", "dois.md")
        self.assertEqual(code, 0)
        self.assertEqual((body["source"], body["destination"]), ("um.md", "dois.md"))

    def test_copy_carries_the_two_paths_and_recursive(self):
        self.say("write", "um.md", "--text", "x")
        code, body = self.say("--json", "copy", "um.md", "dois.md")
        self.assertEqual(code, 0)
        self.assertEqual((body["source"], body["destination"]), ("um.md", "dois.md"))
        self.assertFalse(body["recursive"])

    def test_delete_carries_the_path(self):
        self.say("write", "um.md", "--text", "x")
        code, body = self.say("--json", "delete", "um.md", "--force")
        self.assertEqual(code, 0)
        self.assertEqual(body["path"], "um.md")
        self.assertFalse((self.library / "um.md").exists())

    def test_mkdir_carries_the_path(self):
        code, body = self.say("--json", "mkdir", "sub")
        self.assertEqual(code, 0)
        self.assertEqual(body["path"], "sub")

    def test_a_refusal_is_ok_false_and_code_one(self):
        self.say("write", "nota.md", "--text", "x")
        code, body = self.say("--json", "write", "nota.md", "--text", "y")
        self.assertEqual(code, 1)
        self.assertFalse(body["ok"])
        self.assertIn("--force", body["message"])

    def test_a_usage_error_is_code_two(self):
        code, body = self.say("--json", "read")
        self.assertEqual(code, 2)
        self.assertFalse(body["ok"])
        self.assertTrue(body["message"])

    def test_an_empty_listing_is_one_ok_object_with_no_entries(self):
        code, body = self.say("--json", "list")
        self.assertEqual(code, 0)
        self.assertEqual(body["entries"], [])
        self.assertFalse((self.root / "App").exists())


if __name__ == "__main__":
    unittest.main()
