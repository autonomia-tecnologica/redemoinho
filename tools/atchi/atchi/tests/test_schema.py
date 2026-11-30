"""O schema enxuto: zero tabela, validação e `schema new`.

O produto não traz tabela nenhuma: a pasta nasce vazia, e uma tabela existe
porque a pessoa declarou. O schema é lido do disco, o `store` não pode sair de
`Tabelas/`, e o `new` escreve um template mínimo que já funciona de ponta a
ponta. Um schema inválido é recusado antes de qualquer escrita.

Cada teste aponta o Atchi para uma pasta descartável com `ATCHI_ROOT`, então
nenhum toca a Pasta de Trabalho do checkout.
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

# Uma tabela escrita à mão, com rótulos literais — não chaves de catálogo. É o
# que a pessoa declara no próprio arquivo, e é o que o `schema new` grava.
TAREFA = {
    "id": "tarefa",
    "name": "tarefa",
    "store": "data/tarefas.jsonl",
    "primary": "name",
    "columns": ["status", "name"],
    "fields": {
        "id": {"label": "id"},
        "name": {"label": "nome", "required": True},
        "status": {
            "label": "situação",
            "enum": {
                "todo": "a fazer",
                "done": "feita",
                "cancelled": "cancelada",
            },
            "default": "todo",
        },
        "history": {
            "label": "histórico",
            "type": "list",
            "tracks": "status",
            "append": {"text": "status", "stamp": "at", "type": "instant"},
            "default": [],
        },
    },
    "lifecycle": {
        "cancel": {
            "status": "cancelled",
            "reason": {"into": "history"},
            "reason_required": False,
        }
    },
}


class SchemaCase(unittest.TestCase):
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

    def declare(self, table: dict, name: str | None = None) -> Path:
        where = schema.directory() / (name or f"{table['id']}{schema.SUFFIX}")
        where.parent.mkdir(parents=True, exist_ok=True)
        where.write_text(
            json.dumps(table, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        schema.reset()
        return where

    def words(self, *args: str) -> tuple[int, str]:
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(list(args))
        return code, output.getvalue()

    def schema_file(self, table: str) -> Path:
        return schema.directory() / f"{table}{schema.SUFFIX}"


class TheZeroTable(SchemaCase):
    def test_a_new_folder_carries_no_table_at_all(self):
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()
        self.assertEqual(schema.inventory(), [])
        self.assertEqual(schema.tables(), {})
        self.assertFalse((self.root / "Tabelas").exists())

    def test_schema_list_says_there_is_nothing(self):
        code, text = self.words("schema", "list")
        self.assertEqual(code, 0)
        self.assertIn(i18n.tr("schema.list.empty"), text)
        self.assertFalse((self.root / "App").exists())
        self.assertFalse((self.root / "Tabelas").exists())


class TheHandWrittenSchema(SchemaCase):
    def test_it_works_from_end_to_end(self):
        self.declare(TAREFA)

        code, text = self.words("tarefa", "create", "--set", "name=comprar pão")
        self.assertEqual(code, 0)
        self.assertIn("TAREFA-1", text)
        self.assertEqual(store.find("tarefa", 1)["name"], "comprar pão")

        code, text = self.words("tarefa", "list")
        self.assertEqual(code, 0)
        self.assertIn("comprar pão", text)

        code, text = self.words("tarefa", "view", "1")
        self.assertEqual(code, 0)
        self.assertIn("TAREFA-1", text)
        self.assertIn("comprar pão", text)

        code, _ = self.words("tarefa", "edit", "1", "--set", "name=comprar leite")
        self.assertEqual(code, 0)
        self.assertEqual(store.find("tarefa", 1)["name"], "comprar leite")

        code, _ = self.words("tarefa", "cancel", "1", "--set", "reason=acabou")
        self.assertEqual(code, 0)
        closed = store.find("tarefa", 1)
        self.assertEqual(closed["status"], "cancelled")
        self.assertIn("acabou", closed["history"][-1])

        code, _ = self.words("tarefa", "delete", "1")
        self.assertEqual(code, 0)
        self.assertEqual(store.load("tarefa"), [])

    def test_the_store_is_resolved_inside_the_tables_folder(self):
        self.declare(TAREFA)
        self.assertEqual(
            schema.store_path("tarefa"),
            paths.data_dir().resolve() / "tarefas.jsonl",
        )

    def test_show_prints_the_declaration(self):
        self.declare(TAREFA)
        code, text = self.words("schema", "show", "tarefa")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(text)["id"], "tarefa")


class TheNewWord(SchemaCase):
    def test_new_creates_the_minimal_schema(self):
        code, _ = self.words("schema", "new", "tarefa")
        self.assertEqual(code, 0)
        where = self.schema_file("tarefa")
        self.assertTrue(where.is_file())
        declared = json.loads(where.read_text(encoding="utf-8"))
        self.assertEqual(declared["id"], "tarefa")
        self.assertEqual(declared["store"], "data/tarefa.jsonl")
        self.assertEqual(declared["primary"], "name")
        self.assertEqual(
            set(declared["fields"]), {"id", "name"}
        )
        code, _ = self.words("schema", "validate")
        self.assertEqual(code, 0)
        self.assertFalse((paths.data_dir() / "tarefa.jsonl").exists())

    def test_a_table_created_by_new_is_usable_at_once(self):
        self.words("schema", "new", "tarefa")
        code, text = self.words("tarefa", "create", "--set", "name=comprar pão")
        self.assertEqual(code, 0)
        self.assertIn("TAREFA-1", text)
        self.assertEqual(store.find("tarefa", 1)["name"], "comprar pão")

    def test_new_takes_the_store_from_the_word(self):
        code, _ = self.words(
            "schema", "new", "tarefa", "--store", "data/outra.jsonl"
        )
        self.assertEqual(code, 0)
        self.assertEqual(
            schema.store_path("tarefa"),
            paths.data_dir().resolve() / "outra.jsonl",
        )

    def test_an_invalid_id_is_refused_and_nothing_is_written(self):
        for table in ("Maiuscula", "1tarefa", "com espaço", "a/b", "", "list"):
            with self.subTest(table=table):
                schema.reset()
                code, text = self.words("schema", "new", table)
                self.assertEqual(code, 1, text)
                self.assertFalse(self.schema_file(table).exists())

    def test_an_invalid_store_is_refused_and_nothing_is_written(self):
        for location in (
            "/tmp/x.jsonl",
            "data/../x.jsonl",
            "data\\x.jsonl",
            "data/x.json",
            "Arquivos/x.jsonl",
            "x.jsonl",
            "",
        ):
            with self.subTest(store=location):
                schema.reset()
                code, text = self.words("schema", "new", "tarefa", "--store", location)
                self.assertEqual(code, 1, text)
                self.assertFalse(self.schema_file("tarefa").exists())

    def test_new_does_not_overwrite_without_force(self):
        self.declare(TAREFA)
        before = self.schema_file("tarefa").read_text(encoding="utf-8")
        code, text = self.words("schema", "new", "tarefa")
        self.assertEqual(code, 1)
        self.assertIn("--force", text)
        self.assertEqual(
            self.schema_file("tarefa").read_text(encoding="utf-8"), before
        )

    def test_force_overwrites_the_schema_and_never_the_store(self):
        self.declare(TAREFA)
        rows = paths.data_dir() / "tarefas.jsonl"
        rows.write_text('{"id": 1, "name": "antiga"}\n', encoding="utf-8")
        code, _ = self.words("schema", "new", "tarefa", "--force")
        self.assertEqual(code, 0)
        declared = json.loads(self.schema_file("tarefa").read_text(encoding="utf-8"))
        self.assertEqual(declared["store"], "data/tarefa.jsonl")
        self.assertEqual(
            rows.read_text(encoding="utf-8"), '{"id": 1, "name": "antiga"}\n'
        )

    def test_usage_errors_exit_two(self):
        cases = (
            ("schema", "show"),
            ("schema", "validate", "um", "dois"),
            ("schema", "new"),
            ("schema", "list", "extra"),
            ("schema", "nowhere"),
        )
        for words in cases:
            with self.subTest(words=words):
                code, text = self.words(*words)
                self.assertEqual(code, 2, text)


class TheValidation(SchemaCase):
    def test_validate_reports_the_problems_of_a_bad_declaration(self):
        broken = json.loads(json.dumps(TAREFA))
        broken["id"] = "quebrada"
        broken["store"] = "/tmp/fora.jsonl"
        broken["primary"] = "nada"
        broken["columns"] = ["nada"]
        broken["fields"]["name"]["type"] = "coisa"
        broken["fields"]["alvo"] = {"ref": ["sumiu"]}
        broken["lifecycle"]["cancel"]["status"] = "fechada"
        self.declare(broken)
        before = self.schema_file("quebrada").read_text(encoding="utf-8")

        code, text = self.words("schema", "validate", "quebrada")
        self.assertEqual(code, 1)
        self.assertIn("store", text)
        self.assertIn("primary", text)
        self.assertIn("nada", text)
        self.assertIn("coisa", text)
        self.assertIn("sumiu", text)
        self.assertIn("fechada", text)
        self.assertEqual(
            self.schema_file("quebrada").read_text(encoding="utf-8"), before
        )

    def test_validate_with_no_table_checks_every_loaded_schema(self):
        self.declare(TAREFA)
        broken = json.loads(json.dumps(TAREFA))
        broken["id"] = "quebrada"
        broken["primary"] = "nada"
        self.declare(broken)
        code, text = self.words("schema", "validate")
        self.assertEqual(code, 1)
        self.assertIn("quebrada", text)

    def test_a_file_name_that_disagrees_with_the_id_is_a_problem(self):
        self.declare(TAREFA, name="outro.json")
        code, text = self.words("schema", "validate", "tarefa")
        self.assertEqual(code, 1)
        self.assertIn("tarefa.json", text)

    def test_an_unreadable_file_is_reported(self):
        where = self.schema_file("quebrada")
        where.parent.mkdir(parents=True, exist_ok=True)
        where.write_text("{", encoding="utf-8")
        schema.reset()
        code, text = self.words("schema", "validate", "quebrada")
        self.assertEqual(code, 1)
        self.assertIn("JSON", text)


class TheStorePath(SchemaCase):
    def test_only_the_internal_alias_is_a_store(self):
        for location, expected in (
            ("data/tarefas.jsonl", True),
            ("data/sub/tarefas.jsonl", True),
            ("Tabelas/tarefas.jsonl", False),
            ("Arquivos/tarefas.jsonl", False),
            ("data/tarefas.json", False),
            ("data/tarefas.txt", False),
            ("data/../tarefas.jsonl", False),
            ("/tmp/tarefas.jsonl", False),
            ("data\\tarefas.jsonl", False),
            ("data/tarefas\x00.jsonl", False),
        ):
            with self.subTest(store=location):
                declared = json.loads(json.dumps(TAREFA))
                declared["store"] = location
                self.declare(declared)
                where = schema.store_path("tarefa")
                self.assertEqual(where is not None, expected)


if __name__ == "__main__":
    unittest.main()
