"""Format 2 of the backlog (JSONL records) and its only writer, redemoinho_cli/features/backlog/store.py.

Every backlog is synthetic, in a temporary checkout whose `backlog/` stands in for the real one.
The parser still reads the old Markdown view (another repo's backlog), so the format checks exercise
that text directly while the writer always works on `backlog/backlog.jsonl` (arch-141).
"""
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"))

from redemoinho_cli.features.backlog import items as backlog  # noqa: E402
from redemoinho_cli.features.backlog import store  # noqa: E402
from redemoinho_cli.features.backlog import model as sessions  # noqa: E402
from redemoinho_cli.features.backlog import spaces  # noqa: E402

META = {"record": "meta", "schema": 1, "next_id": 10}
TASKS = [
    {"record": "task", "id": 3, "title": "Trava do sudo", "section": "refinadas", "fields": {
        "Descrição": "sudo sem senha sai.", "Categoria": "Segurança", "Tipo": "segurança",
        "Pilar": "segurança", "Prioridade": "P0", "Tamanho": "M", "Rótulos": "nas, sudo"}},
    {"record": "task", "id": 5, "title": "Tela nova", "section": "refinadas", "fields": {
        "Descrição": "uma tela.", "Categoria": "Arquitetura", "Tipo": "feature",
        "Pilar": "nenhum", "Prioridade": "P1", "Épico": "3"}},
]

TEXT = """# Backlog

Formato: 2

Próximo id: 10

## Refinadas

### P0

#### 3. Trava do sudo
- Descrição: sudo sem senha sai.
- Categoria: Segurança
- Tipo: segurança
- Pilar: segurança
- Prioridade: P0
- Tamanho: M
- Rótulos: nas, sudo

### P1

#### 5. Tela nova
- Descrição: uma tela.
- Categoria: Arquitetura
- Tipo: feature
- Pilar: nenhum
- Prioridade: P1
- Épico: 3

## A refinar
"""


def jsonl(rows):
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)


class Checkout(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.base = self.root / "backlog"
        self.base.mkdir(mode=sessions.FOLDER_MODE)
        os.chmod(self.base, sessions.FOLDER_MODE)
        old = sessions.BASE
        sessions.BASE = self.base
        self.addCleanup(setattr, sessions, "BASE", old)
        self.space = spaces.discover()[0]
        self.write_records([META, *TASKS])

    def write_records(self, rows):
        self.space.backlog.write_text(jsonl(rows), encoding="utf-8")

    def doc(self):
        return backlog.document(self.space.backlog)

    def item(self, n):
        return next(i for i in self.doc()["items"] if i["id"] == n)

    def md(self, text=TEXT):
        """The parser still reads a Markdown backlog (another repo's); exercise that view here."""
        path = self.root / "BACKLOG.md"
        path.write_text(text, encoding="utf-8")
        return backlog.document(path)


class FormatTwoTest(Checkout):
    def test_tracker_fields_are_parsed(self):
        doc = self.md()
        self.assertEqual(doc["format"], 2)
        sudo = next(i for i in doc["items"] if i["id"] == 3)
        self.assertEqual((sudo["type"], sudo["pillar"], sudo["size"], sudo["labels"]),
                         ("segurança", "segurança", "M", ["nas", "sudo"]))
        self.assertEqual(next(i for i in doc["items"] if i["id"] == 5)["epic"], 3)
        self.assertEqual(backlog.issues(doc), [])

    def test_format_two_requires_type(self):
        text = TEXT.replace("- Tipo: feature\n", "")
        keys = {(key, values.get("id")) for key, values in backlog.issues(self.md(text))}
        self.assertIn(("cli.backlog.issue.type", 5), keys)

    def test_more_urgent_items_than_the_limit_are_refused(self):
        item = {"id": 1, "priority": "P0"}
        doc = {"items": [dict(item, id=n) for n in range(backlog.URGENT_LIMIT + 1)]}
        self.assertEqual([key for key, _ in backlog.issues(doc)], ["cli.backlog.issue.urgent"])
        doc["items"].pop()
        self.assertEqual(backlog.issues(doc), [])

    def test_format_one_does_not_require_the_tracker_fields(self):
        text = TEXT.replace("Formato: 2\n", "").replace("- Tipo: feature\n", "")
        self.assertEqual(backlog.issues(self.md(text)), [])

    def test_pillar_orders_inside_the_same_priority(self):
        items = [{"id": 1, "deps": [], "priority": "P0", "pillar": "harness", "category": ""},
                 {"id": 2, "deps": [], "priority": "P0", "pillar": "segurança", "category": ""}]
        backlog.resolve(items, 10)
        self.assertEqual([i["id"] for i in backlog.ordered(items)], [2, 1])


class StoreTest(Checkout):
    def test_set_changes_the_title_and_refuses_an_empty_one(self):
        item = self.doc()["items"][0]
        store.change(self.space, item["id"], "título", "Nome novo", session=item["session"])
        self.assertEqual(self.item(item["id"])["title"], "Nome novo")
        with self.assertRaises(store.StoreError):
            store.change(self.space, item["id"], "Título", "", session=item["session"])

    def test_add_takes_the_next_id_and_lands_in_the_ready_section(self):
        new = store.add(self.space, "Item novo", {"Descrição": "faz algo", "Categoria": "Arquitetura",
                                                  "Tipo": "chore", "Pilar": "nenhum",
                                                  "Prioridade": "P1"})
        self.assertEqual(new, 10)
        self.assertEqual(self.doc()["next_id"], 11)
        added = self.item(10)
        self.assertEqual((added["section"], added["priority"]), ("ready", "P1"))
        self.assertEqual(backlog.issues(self.doc()), [])
        log = (self.space.sessions / store.LOG_NAME).read_text(encoding="utf-8")
        self.assertIn("add 10 Item novo", log)
        self.assertEqual(os.stat(self.space.sessions).st_mode & 0o777, 0o700)

    def test_concurrent_adds_never_share_an_id(self):
        ids, errors = [], []

        def one(n):
            try:
                ids.append(store.add(self.space, f"Item {n}", {"Descrição": "x",
                                                               "Categoria": "Arquitetura",
                                                               "Tipo": "chore", "Pilar": "nenhum"}))
            except store.StoreError as error:
                errors.append(error.key)

        threads = [threading.Thread(target=one, args=(n,)) for n in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        self.assertEqual(sorted(ids), list(range(10, 18)))
        self.assertEqual(self.doc()["next_id"], 18)

    def test_take_reserves_and_another_session_is_refused(self):
        store.take(self.space, 5, "sessao-a")
        self.assertEqual(self.item(5)["session"], "sessao-a")
        with self.assertRaises(store.StoreError) as refused:
            store.take(self.space, 5, "sessao-b")
        self.assertEqual(refused.exception.key, "backlog.store.taken")
        with self.assertRaises(store.StoreError):
            store.done(self.space, 5, "sessao-b")
        store.release(self.space, 5, "sessao-a")
        self.assertEqual(self.item(5)["session"], "")
        store.take(self.space, 5, "sessao-b")
        store.take(self.space, 5, "sessao-a", force=True)
        self.assertEqual(self.item(5)["session"], "sessao-a")

    def test_set_replaces_or_inserts_one_field_and_done_removes_the_block(self):
        store.change(self.space, 5, "tamanho", "G")
        store.change(self.space, 5, "Prioridade", "P2")
        self.assertEqual((self.item(5)["size"], self.item(5)["priority"]), ("G", "P2"))
        store.done(self.space, 3)
        doc = self.doc()
        self.assertNotIn(3, [i["id"] for i in doc["items"]])
        self.assertIn(3, doc["gone"])
        self.assertNotIn('"id":3', self.space.backlog.read_text(encoding="utf-8"))
        self.assertEqual(self.item(5)["title"], "Tela nova")

    def test_refusals(self):
        for call, key in ((lambda: store.change(self.space, 5, "Inventado", "x"), "backlog.store.field"),
                          (lambda: store.change(self.space, 5, "Tipo", "a\nb"), "backlog.store.multiline"),
                          (lambda: store.change(self.space, 99, "Tipo", "bug"), "backlog.store.unknown"),
                          (lambda: store.take(self.space, 5, "Sessão Ruim"), "backlog.store.session")):
            with self.assertRaises(store.StoreError) as refused:
                call()
            self.assertEqual(refused.exception.key, key)

    def test_a_hand_edit_during_the_write_is_not_overwritten(self):
        real = store._read

        def read_then_edit(space):
            lines, mark = real(space)
            with open(space.backlog, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"record": "nota", "text": "edição à mão"},
                                    ensure_ascii=False) + "\n")
            return lines, mark

        store._read = read_then_edit
        self.addCleanup(setattr, store, "_read", real)
        with self.assertRaises(store.StoreError) as refused:
            store.change(self.space, 5, "Tamanho", "P")
        self.assertEqual(refused.exception.key, "backlog.store.changed")
        self.assertIn("edição à mão", self.space.backlog.read_text(encoding="utf-8"))

    def test_missing_or_linked_backlog_is_never_created(self):
        self.space.backlog.unlink()
        with self.assertRaises(store.StoreError):
            store.add(self.space, "x", {})
        self.assertFalse(self.space.backlog.exists())


if __name__ == "__main__":
    unittest.main()
