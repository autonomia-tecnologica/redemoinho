"""`App/settings.json`: a forma, as chaves conhecidas e os padrões.

A porta da configuração tem duas metades: o arquivo e a leitura. O arquivo
preserva o que a pessoa escreveu; a leitura responde o padrão da chave quando a
pasta nunca a escolheu, sem inventar um segundo lugar para esse valor.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

from atchi import i18n
from atchi.core import boot, paths, settings
from atchi.ui.cli import main


class ConfigCase(unittest.TestCase):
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

    def write(self, body: dict) -> None:
        where = paths.settings_file()
        where.parent.mkdir(parents=True, exist_ok=True)
        where.write_text(json.dumps(body), encoding="utf-8")


class TheShape(ConfigCase):
    def test_the_shape_version_is_two(self):
        self.assertEqual(settings.SCHEMA, 2)

    def test_the_known_keys_are_the_product_s(self):
        self.assertEqual(
            settings.KNOWN,
            ("assist", "jev_endpoint", "jev_model", "search_max_bytes", "schema"),
        )

    def test_a_folder_born_now_records_the_current_shape(self):
        boot.create_working_folder()
        self.assertEqual(settings.load()["schema"], settings.SCHEMA)

    def test_a_folder_with_an_old_shape_rises_without_losing_its_keys(self):
        self.write({"schema": 1, "minha_chave": 7})
        boot.create_working_folder()
        carried = settings.load()
        self.assertEqual(carried["schema"], 2)
        self.assertEqual(carried["minha_chave"], 7)


class TheDefaults(ConfigCase):
    def test_a_key_nobody_chose_answers_its_default(self):
        self.assertIs(settings.get("assist"), True)
        self.assertEqual(settings.get("jev_model"), "jev-latest")
        self.assertEqual(
            settings.get("jev_endpoint"), "https://api.typesafe.ai/v1/systemone"
        )
        self.assertEqual(settings.get("search_max_bytes"), 1048576)

    def test_the_file_overrides_the_default(self):
        self.write({"jev_model": "outro-modelo", "assist": False})
        self.assertEqual(settings.get("jev_model"), "outro-modelo")
        self.assertIs(settings.get("assist"), False)

    def test_an_unknown_key_still_answers_the_callers_default(self):
        self.assertIsNone(settings.get("nao-existe"))
        self.assertEqual(settings.get("nao-existe", "livre"), "livre")


class ThePreservation(ConfigCase):
    def test_an_edit_keeps_every_other_key(self):
        self.write({"minha_chave": 7, "outra": "texto", "schema": 2})
        settings.put("assist", False)
        carried = settings.load()
        self.assertEqual(carried["minha_chave"], 7)
        self.assertEqual(carried["outra"], "texto")
        self.assertFalse(carried["assist"])

    def test_the_cli_edit_keeps_every_other_key(self):
        self.write({"minha_chave": 7, "schema": 2})
        output = StringIO()
        with redirect_stdout(output):
            code = main(["setting", "edit", "assist", "false"])
        self.assertEqual(code, 0)
        carried = settings.load()
        self.assertEqual(carried["minha_chave"], 7)
        self.assertFalse(carried["assist"])

    def test_schema_is_still_reserved(self):
        self.write({"schema": 2})
        with self.assertRaises(settings.Refused):
            settings.put("schema", 3)
        self.assertEqual(settings.get("schema"), 2)


if __name__ == "__main__":
    unittest.main()
