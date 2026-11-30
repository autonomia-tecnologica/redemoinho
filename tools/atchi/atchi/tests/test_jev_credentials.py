"""A credencial do Jev: uma porta só, e a chave nunca aparece na resposta.

`ATCHI_JEV_API_KEY` tem precedência e não toca a pasta; sem ela, `App/jev.key`
nasce sozinho numa linha e modo `0600`. `status` responde a origem e um
fingerprint; o valor não sai.

Nenhum teste depende de terminal: o stdin é injetado quando o comando o lê.
"""

from __future__ import annotations

import io
import json
import os
import stat
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from atchi import i18n
from atchi.core import credentials
from atchi.ui.cli import main

SECRET = "a-chave-secreta-do-jev"


class CredentialCase(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.root = Path(self.scratch.name)
        self.env = mock.patch.dict(
            os.environ, {"ATCHI_ROOT": str(self.root), "AT_LANG": "pt_BR"}
        )
        self.env.start()
        os.environ.pop(credentials.ENV, None)
        i18n.reset()

    def tearDown(self):
        self.env.stop()
        i18n.reset()
        self.scratch.cleanup()

    def words(self, *args: str) -> tuple[int, str]:
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(list(args))
        return code, output.getvalue()


class TheSource(CredentialCase):
    def test_without_an_environment_or_a_file_there_is_none(self):
        self.assertIsNone(credentials.api_key())
        self.assertEqual(credentials.source(), "none")
        self.assertIsNone(credentials.fingerprint())

    def test_the_file_is_the_fallback(self):
        credentials.store(SECRET)
        self.assertEqual(credentials.api_key(), SECRET)
        self.assertEqual(credentials.source(), "file")

    def test_the_environment_wins_and_writes_nothing(self):
        credentials.store(SECRET)
        os.environ[credentials.ENV] = "a-chave-do-ambiente"
        self.assertEqual(credentials.api_key(), "a-chave-do-ambiente")
        self.assertEqual(credentials.source(), "env")


class TheFile(CredentialCase):
    def test_the_key_file_is_born_0600_with_one_line(self):
        credentials.store(SECRET)
        where = credentials.key_file()
        self.assertEqual(where, self.root / "App" / "jev.key")
        self.assertEqual(where.read_text(encoding="utf-8"), SECRET + "\n")
        self.assertEqual(stat.S_IMODE(where.stat().st_mode), 0o600)

    def test_a_stored_key_creates_the_working_folder(self):
        credentials.store(SECRET)
        self.assertTrue((self.root / "App" / "settings.json").is_file())
        self.assertTrue((self.root / "Arquivos").is_dir())

    def test_an_empty_value_is_refused(self):
        for value in ("", "   ", "\n"):
            with self.subTest(value=value):
                with self.assertRaises(credentials.Invalid):
                    credentials.store(value)
        self.assertFalse((self.root / "App").exists())

    def test_a_value_with_two_lines_is_refused(self):
        with self.assertRaises(credentials.Invalid):
            credentials.store("uma\noutra")

    def test_clear_removes_the_file(self):
        credentials.store(SECRET)
        self.assertTrue(credentials.clear())
        self.assertFalse(credentials.key_file().exists())
        self.assertEqual(credentials.source(), "none")
        self.assertFalse(credentials.clear())


class TheStatus(CredentialCase):
    def test_the_status_names_the_source_and_never_the_value(self):
        credentials.store(SECRET)
        found = credentials.status()
        self.assertEqual(found["source"], "file")
        self.assertIsNotNone(found["fingerprint"])
        self.assertNotIn(SECRET, repr(found))
        self.assertNotIn(SECRET, found["fingerprint"])


class TheWord(CredentialCase):
    def test_status_says_the_source_and_never_the_key(self):
        os.environ[credentials.ENV] = SECRET
        code, text = self.words("jev", "status")
        self.assertEqual(code, 0)
        self.assertIn(i18n.tr("jev.status.env"), text)
        self.assertNotIn(SECRET, text)

    def test_key_reads_stdin_without_a_terminal_and_stores_it(self):
        with mock.patch("sys.stdin", io.StringIO(SECRET + "\n")):
            code, text = self.words("jev", "key")
        self.assertEqual(code, 0)
        self.assertEqual(credentials.api_key(), SECRET)
        self.assertIn(i18n.tr("jev.key.stored"), text)
        self.assertNotIn(SECRET, text)
        self.assertEqual(stat.S_IMODE(credentials.key_file().stat().st_mode), 0o600)

    def test_an_empty_stdin_refuses_and_creates_nothing(self):
        with mock.patch("sys.stdin", io.StringIO("")):
            code, text = self.words("jev", "key")
        self.assertEqual(code, 1)
        self.assertIn(i18n.tr("jev.key.nothing"), text)
        self.assertFalse((self.root / "App").exists())

    def test_clear_removes_the_file_and_status_follows(self):
        credentials.store(SECRET)
        code, text = self.words("jev", "key", "--clear")
        self.assertEqual(code, 0)
        self.assertIn(i18n.tr("jev.key.cleared"), text)
        self.assertFalse(credentials.key_file().exists())

    def test_json_carries_the_source_and_the_fingerprint(self):
        os.environ[credentials.ENV] = SECRET
        code, text = self.words("--json", "jev", "status")
        self.assertEqual(code, 0)
        body = json.loads(text)
        self.assertEqual(body["source"], "env")
        self.assertIsNotNone(body["fingerprint"])
        self.assertNotIn(SECRET, text)

    def test_a_wrong_subword_is_a_usage_error(self):
        code, _ = self.words("jev", "nada")
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
