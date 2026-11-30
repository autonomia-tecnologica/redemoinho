"""O schema antigo de uma instância: lido como legado, nunca tocado.

`actor`, `role`, `audit` e `secret` foram tabelas do produto que não existem mais.
Um arquivo que as declara pode continuar na pasta da pessoa, junto com o `.jsonl`
delas — e a regra é a mesma dos dados de instância: o código é cortado, o arquivo
não. O schema não é carregado como tabela, `schema list` o marca como legado, e
nada reescreve nem apaga o conteúdo.
"""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from atchi import i18n
from atchi.core import boot, paths
from atchi.data import schema, store
from atchi.ui.cli import main

OLD_SCHEMA = {
    "id": "actor",
    "name": {"one": "table.actor.name.one", "many": "table.actor.name.many"},
    "store": "data/actors.jsonl",
    "primary": "text",
    "columns": ["text"],
    "fields": {
        "id": {"label": "table.field.id"},
        "text": {"label": "table.actor.field.text"},
    },
    "permissions": {"read": ["admin"]},
}

OLD_ROWS = '{"id": 1, "text": "Fulano Exemplo"}\n'


class LegacyCase(unittest.TestCase):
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

    def old_folder(self) -> Path:
        where = schema.directory()
        where.mkdir(parents=True, exist_ok=True)
        return where

    def legacy(self, ident: str) -> tuple[Path, Path]:
        declared = json.loads(json.dumps(OLD_SCHEMA))
        declared["id"] = ident
        declared["store"] = f"data/{ident}s.jsonl"
        where = self.old_folder() / f"{ident}.json"
        where.write_text(
            json.dumps(declared, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        rows = paths.data_dir() / f"{ident}s.jsonl"
        rows.write_text(OLD_ROWS, encoding="utf-8")
        schema.reset()
        return where, rows

    def words(self, *args: str) -> tuple[int, str]:
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(list(args))
        return code, output.getvalue()


class TheLegacySchema(LegacyCase):
    def test_a_legacy_schema_is_not_loaded_as_a_table(self):
        self.legacy("actor")
        self.assertNotIn("actor", schema.tables())
        self.assertIsNone(schema.of("actor"))
        self.assertIsNone(store.path("actor"))
        self.assertEqual(store.load("actor"), [])

    def test_schema_list_marks_the_legacy_ones(self):
        for ident in ("actor", "role", "audit", "secret"):
            self.legacy(ident)
        code, text = self.words("schema", "list")
        self.assertEqual(code, 0)
        for ident in schema.LEGACY:
            with self.subTest(ident=ident):
                self.assertIn(ident, text)
        self.assertEqual(text.count(i18n.tr("schema.legacy")), len(schema.LEGACY))

    def test_validate_ignores_the_legacy_schemas(self):
        for ident in ("actor", "role", "audit", "secret"):
            self.legacy(ident)
        code, text = self.words("schema", "validate")
        self.assertEqual(code, 0, text)
        self.assertIn(i18n.tr("schema.validate.none"), text)

    def test_an_explicit_validate_says_the_legacy_is_ignored(self):
        self.legacy("actor")
        code, text = self.words("schema", "validate", "actor")
        self.assertEqual(code, 0)
        self.assertIn(i18n.tr("schema.legacy_ignored", table="actor"), text)

    def test_a_malformed_file_with_a_legacy_name_is_still_legacy(self):
        where = self.old_folder() / "secret.json"
        where.write_text("{", encoding="utf-8")
        schema.reset()
        code, text = self.words("schema", "list")
        self.assertEqual(code, 0)
        self.assertIn("secret", text)
        self.assertIn(i18n.tr("schema.legacy"), text)

    def test_the_old_schema_and_rows_survive_every_read_and_a_new_schema(self):
        where, rows = self.legacy("actor")
        schema_before = where.read_bytes()
        rows_before = rows.read_bytes()

        self.words("schema", "list")
        self.words("schema", "validate")
        self.words("schema", "new", "tarefa")
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()

        self.assertEqual(where.read_bytes(), schema_before)
        self.assertEqual(rows.read_bytes(), rows_before)
        self.assertIsNotNone(schema.of("tarefa"))

    def test_the_old_rows_are_not_the_store_of_the_new_table(self):
        _, rows = self.legacy("actor")
        before = rows.read_bytes()
        self.words("schema", "new", "tarefa")
        self.words("tarefa", "create", "--set", "name=comprar pão")
        self.assertEqual(rows.read_bytes(), before)
        self.assertEqual(store.load("actor"), [])


if __name__ == "__main__":
    unittest.main()
