"""The matcher, the proposal and the door (§9): the sentence becomes one action.

Three things are ruled here, and they are the slice's three halves. The MATCHER:
what a sentence becomes — the action, the table, the values, the residue — and
the refusal when the sentence is outside the catalogue. The DOOR: `ask`, with
`pedir` answering to it, running the proposal through the ENGINE and answering
with the words the engine would have used, never with a second sentence this
layer invented for the same thing. And the SWITCH: turning the interpreter off
takes the word out of the tree and the function out of the core API, and takes
nothing else.

The clock is injected into the matcher, as it is in `test_nlu`, so the same
sentence read twice is the same proposal. The `cli`'s door reads the machine's
clock — that is the clock of whoever is typing — and the tests that go through it
say `hoje`, the one day a test can know without owning the calendar.

Nothing here needs a network or a model.
"""

from __future__ import annotations

import io
import json
import os
import re
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest import mock

from at import i18n, nlu
from at.core import boot, paths, settings, tables
from at.data import schema, store
from at.ui.cli import main, tree

# The clock every sentence hangs from: a Tuesday at ten in the morning, in the
# zone the ruler pins — the same one `test_nlu` reads in.
NOW = datetime(2026, 9, 22, 10, 0)
ZONE = "BRT3"

DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class MatcherCase(unittest.TestCase):
    """A Working Folder of the instance's own, in the language the test speaks."""

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.root = Path(self.scratch.name)
        self.env = mock.patch.dict(
            os.environ,
            {"AT_ROOT": str(self.root), "AT_LANG": "pt_BR", "TZ": ZONE},
        )
        self.env.start()
        time.tzset()
        i18n.reset()
        schema.reset()
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()

    def tearDown(self):
        self.env.stop()
        time.tzset()
        i18n.reset()
        schema.reset()
        store.reset()
        self.scratch.cleanup()

    def propose(self, sentence: str, language: str = "pt_BR"):
        """What the sentence proposes, read at the ruler's own clock."""
        with mock.patch.dict(os.environ, {"AT_LANG": language}):
            i18n.reset()
            return nlu.propose(sentence, language=language, now=NOW)

    def declares(self, table: str, fields: dict) -> None:
        """A table of the instance's own, written where the declarations live."""
        where = paths.data_dir() / schema.SCHEMA_DIR / f"{table}.json"
        where.write_text(
            json.dumps(
                {
                    "id": table,
                    "order": 90,
                    "name": {"one": "table.task.name.one", "many": "table.task.name.many"},
                    "store": f"data/{table}s.jsonl",
                    "primary": "text",
                    "columns": ["text"],
                    "fields": fields,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        schema.reset()



































class TheRefusal(MatcherCase):
    """A sentence the catalogue does not reach is refused by name."""

    def test_a_sentence_with_no_action_is_refused_by_name(self):
        with self.assertRaises(nlu.Refused) as refused:
            self.propose("banana")
        self.assertEqual(refused.exception.key, "nlu.error.no_action")
        self.assertIn("banana", str(refused.exception))


    def test_a_sentence_naming_an_unknown_object_points_at_the_word(self):
        with self.assertRaises(nlu.Refused) as refused:
            self.propose("lista teste")
        self.assertEqual(refused.exception.key, "nlu.error.no_such_table")
        self.assertIn("teste", str(refused.exception))





    def test_every_new_key_is_in_the_catalogue_of_both_languages(self):
        # A key with no text is a raw key on the screen, which is exactly what a
        # refusal must never be.
        for key in (
            "nlu.error.no_action",
            "nlu.error.no_table",
            "nlu.error.two_actions",
            "nlu.error.two_tables",
            "nlu.ask.no_row",
            "nlu.error.interpreter_off",
            "nlu.ask.which_field",
            "nlu.ask.what",
            "nlu.proposal",
        ):
            for language in i18n.SUPPORTED:
                with self.subTest(key=key, language=language):
                    self.assertNotEqual(i18n.text(key, language), key)








class TheCreateFamily(MatcherCase):
    """`criar tarefa ... em projeto X` e `escrever nota ...`: a família de
    verbos de criar vale para qualquer objeto, e o projeto se acha pelo nome."""

    def setUp(self):
        super().setUp()
        tables.create("project", {"name": "TR4"})
        tables.create("project", {"name": "TR4 antigo"})
        tables.create("project", {"name": "Casa"})














class TheDoor(MatcherCase):
    """`at-cli ask` and `at-cli pedir`: the proposal, then the engine's own answer."""

    def run_words(self, *words: str) -> tuple[int, str]:
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(list(words))
        return code, output.getvalue()






    def test_a_sentence_outside_the_catalogue_is_refused_by_name(self):
        code, text = self.run_words("ask", "banana")
        self.assertEqual(code, 1)
        self.assertIn("banana", text)











class TheSwitch(MatcherCase):
    """Turning the interpreter off: the word leaves the tree, and nothing else."""

    def turn(self, on: bool) -> None:
        settings.save({**settings.load(), nlu.SWITCH: on})

    def offered(self) -> set[str]:
        """Every word the help offers, read off the help itself.

        A line carries the word, what it is, and — after the `·` — the other
        spellings that reach the same door, which are words too.
        """
        found: set[str] = set()
        for line in tree.as_text().splitlines():
            if not line.startswith("  ") or not line.strip():
                continue
            head, _, tail = line.partition("·")
            found.add(head.split()[0])
            found |= set(tail.replace(",", " ").split())
        return found

    def run_words(self, *words: str) -> tuple[int, str]:
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(list(words))
        return code, output.getvalue()

    def test_the_switch_is_born_on(self):
        self.assertTrue(nlu.enabled())
        self.assertIn("ask", {node.name for node in tree.roots()})
        self.assertIn("ask", self.offered())
        self.assertIn("pedir", self.offered())

    def test_turning_it_off_takes_the_word_out_of_the_tree(self):
        self.turn(False)
        self.assertNotIn("ask", {node.name for node in tree.roots()})
        self.assertNotIn("ask", self.offered())
        self.assertNotIn("pedir", tree.as_text())




    def test_turning_it_back_on_gives_the_word_back(self):
        self.turn(False)
        self.turn(True)
        self.assertTrue(nlu.enabled())
        self.assertIn("ask", self.offered())


class TheTitleOfEditAndCancel(MatcherCase):
    """B-17: `edit` e `cancel` nomeiam a linha pelo título, e o valor ou o motivo
    é o que vem depois de `pra`/`para`/`por` (ou da palavra de motivo)."""

    def setUp(self):
        super().setUp()
        tables.create("task", {"text": "comprar pão"})
        tables.create("task", {"text": "comprar leite"})
        tables.create("task", {"text": "ligar pro banco"})


















if __name__ == "__main__":
    unittest.main()
