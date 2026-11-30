"""A primeira escrita: o que uma pasta ganha, e o que uma leitura não cria.

O boot é preguiçoso e não pergunta nada. Uma leitura — `help`, `setting list` —
não cria `App/`; a primeira escrita é que nasce a Pasta de Trabalho, com `App/` e
`Arquivos/` e sem `Tabelas/`.

Cada teste aponta o Atchi para uma pasta descartável com `ATCHI_ROOT`, então
nenhum toca a Pasta de Trabalho do checkout.
"""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from atchi import i18n
from atchi.core import boot, paths, settings
from atchi.data import schema, store
from atchi.ui.cli import main


class FirstRun(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.root = Path(self.scratch.name)
        self.env = mock.patch.dict(
            os.environ, {"ATCHI_ROOT": str(self.root), "AT_LANG": "pt_BR"}
        )
        self.env.start()
        i18n.reset()
        schema.reset()
        store.reset()

    def tearDown(self):
        self.env.stop()
        i18n.reset()
        schema.reset()
        store.reset()
        self.scratch.cleanup()

    def words(self, *args: str) -> tuple[int, str]:
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(list(args))
        return code, output.getvalue()

    def test_an_empty_folder_is_not_configured(self):
        self.assertFalse(boot.is_configured())

    def test_a_read_word_creates_nothing(self):
        code, _ = self.words("setting", "list")
        self.assertEqual(code, 0)
        self.assertFalse((self.root / "App").exists())
        self.assertFalse((self.root / "Arquivos").exists())

    def test_the_help_creates_nothing(self):
        code, _ = self.words("help")
        self.assertEqual(code, 0)
        self.assertFalse((self.root / "App").exists())

    def test_the_first_write_creates_the_app_and_the_files_folder(self):
        code, _ = self.words("setting", "edit", "assist", "false")
        self.assertEqual(code, 0)
        self.assertTrue((self.root / "App" / "settings.json").is_file())
        self.assertTrue((self.root / "Arquivos").is_dir())
        self.assertFalse((self.root / "Tabelas").exists())
        self.assertEqual(settings.load()["schema"], settings.SCHEMA)

    def test_a_new_folder_is_born_with_zero_tables(self):
        boot.create_working_folder()
        self.assertFalse((self.root / "Tabelas").exists())

    def test_the_folder_is_born_without_shared_or_harness_folders(self):
        boot.create_working_folder()
        self.assertFalse((self.root / "Compartilhado").exists())
        self.assertFalse((self.root / "Harness").exists())
        self.assertFalse((self.root / "Cofre").exists())

    def test_the_chosen_language_is_recorded_in_the_folder(self):
        boot.create_working_folder()
        recorded = (self.root / "App" / "i18n" / "active").read_text(encoding="utf-8")
        self.assertEqual(recorded.strip(), "pt_BR")

    def test_the_folder_decides_once_the_environment_is_silent(self):
        boot.create_working_folder()
        without_override = {
            name: value for name, value in os.environ.items() if name != i18n.LANG_ENV
        }
        with mock.patch.dict(os.environ, without_override, clear=True):
            i18n.reset()
            self.assertEqual(i18n.active_code(), "pt_BR")
            self.assertEqual(i18n.active_origin(), "folder")

    def test_the_folder_is_born_with_a_welcome_note_in_the_active_language(self):
        boot.create_working_folder()
        welcome = self.root / "Arquivos" / i18n.tr("files.welcome.filename")
        self.assertTrue(welcome.is_file())
        self.assertEqual(welcome.read_text(encoding="utf-8"), i18n.tr("files.welcome.body"))

    def test_a_configured_folder_is_never_reconfigured(self):
        boot.create_working_folder()
        settings.save({**settings.load(), "minha_chave": 7})
        boot.ensure_working_folder()
        self.assertEqual(settings.get("minha_chave"), 7)

    def test_an_existing_data_folder_is_not_a_conflict(self):
        # Running Atchi from a checkout is the normal case, not an exception.
        (self.root / "Tabelas").mkdir()
        boot.create_working_folder()
        self.assertTrue((self.root / "Tabelas").is_dir())

    def test_the_root_alias_is_still_read(self):
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        with mock.patch.dict(os.environ, {"AT_ROOT": other.name}, clear=True):
            self.assertEqual(paths.working_folder(), Path(other.name).resolve())


if __name__ == "__main__":
    unittest.main()
