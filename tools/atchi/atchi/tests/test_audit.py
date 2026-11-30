"""The `audit`: one line per act, and never one for a read (§3, ).

§3 registers the table and §4 fixes what a declaration may say about its rows, and
this is the slice that makes both true: `data/schema/audit.json` ships, the engine
writes one line per act that enters the core, the declaration says no row of its
own is erased and the door obeys it, and only the admin role — carrying
`audit:read` — reads it.

Five things are measured, and each is a sentence held to the code:

- **the line is born where the actor and the via are known.** The engine does not
  know either, so the door the surfaces reach it by (`atchi.ui.ask.run`) writes it —
  and WHO is the first admin for an act typed at the terminal, the proved actor
  for one that came through a session, and the ENGINE's own row when nobody was
  proved at all.
- **one line, and never one for a read.** Every write act leaves exactly one —
  and so does a refusal, carrying the reason's `i18n` KEY and no value. `list` and
  `view` leave nothing at all.
- **the instant is injected.** The line is a point in time, so the module reads
  the clock in ONE function and a test freezes it; nothing here compares two
  readings of the machine's clock.
- **the declaration says it, and the door obeys it.** No row of `audit` is
  erased, the refusal names the table, and the number is never handed back.
- **only the admin reads it.** `audit` answers `read` and nothing else, the
  administrator's role carries `audit:read`, and no machine reaches it.

Every test aims Atchi at a throwaway folder with `ATCHI_ROOT`, so the checkout's own
Working Folder is never touched; none of them needs a network or a model.
"""

from __future__ import annotations

import os
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

from atchi import i18n
from atchi.core import (
    actors,
    audit,
    boot,
    paths,
    permissions,
    tables,
)
from atchi.data import schema, store
from atchi.ui import ask as door
from atchi.ui.cli import main, tree

# What §4 fixes for a point in time, and the shape the line has to wear.
INSTANT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")

# The fields §3 lists, and the whole of what a line may carry: the 5W2H, the
# outcome, the reason's key and the bar the demand ran under — and no cost, and
# no value of the act's.
FIELDS = {
    "id", "what", "table", "when", "actor", "via", "status", "reason",
    "threshold",
}

# A fixed point in time, so the suite never reads the clock twice and disagrees
# with itself. `moment` is the module's single clock read, and this is it frozen.
FROZEN = "2026-09-22T13:04:07.123Z"


class AuditCase(unittest.TestCase):
    """A Working Folder of its own, born by this release."""

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.root = Path(self.scratch.name)
        self.env = mock.patch.dict(
            os.environ, {"ATCHI_ROOT": str(self.root), "AT_LANG": "pt_BR"}
        )
        self.env.start()
        i18n.reset()
        schema.reset()
        with redirect_stdout(StringIO()):
            boot.create_working_folder()

    def tearDown(self):
        self.env.stop()
        i18n.reset()
        schema.reset()
        store.reset()
        self.scratch.cleanup()

    def lines(self) -> list[dict]:
        return store.load("audit")

    def words(self, *args: str) -> tuple[int, str]:
        """One word through the real `cli`, so the actor and the via are the
        ones that surface resolves and not the ones a test hands in."""
        output = StringIO()
        with redirect_stdout(output):
            code = main(list(args))
        return code, output.getvalue()


class TheDeclaration(AuditCase):
    """What the product ships, and the names the door holds it to."""

    def test_the_table_ships_with_the_product(self):
        self.assertTrue((paths.data_dir() / schema.SCHEMA_DIR / "audit.json").is_file())
        self.assertIsNotNone(schema.of("audit"))

    def test_the_store_is_the_file_the_item_names(self):
        self.assertEqual(store.path("audit"), paths.data_dir() / "audits.jsonl")

    def test_it_is_a_system_table_with_a_type_of_its_own(self):
        declared = schema.of("audit") or {}
        self.assertEqual(declared.get("type"), "audit")
        self.assertEqual(declared.get("store"), "data/audits.jsonl")


    def test_the_instant_is_declared_as_one(self):
        self.assertEqual(schema.field("audit", audit.WHEN).get("type"), "instant")

    def test_the_vias_and_the_outcomes_are_the_closed_lists(self):
        for field, values in (
            (audit.VIA, audit.VIAS),
            (audit.STATUS, audit.OUTCOMES),
        ):
            with self.subTest(field=field):
                self.assertEqual(
                    sorted(tables.enum_values("audit", field)), sorted(values)
                )


class TheLine(AuditCase):
    """One act, one line — and the fields §3 lists, and no others."""






    def test_no_line_carries_a_reference(self):
        # §3: the ids it cites are RAW DATA. A `ref` in the declaration would make
        # the log a reference, and a reference is what blocks a `delete`.
        fields = (schema.of("audit") or {}).get("fields") or {}
        for name, field in fields.items():
            with self.subTest(field=name):
                self.assertNotIn("ref", field)






class TheBar(AuditCase):
    """The threshold the demand ran under — the field §4 adds to the line (§4,
    ).

    "A leitura do limiar de risco que valia no instante em que uma demanda
    correu, que é o que a linha da auditoria registra": the line says the bar the
    folder had, and it is read when the demand ARRIVES — which matters for the
    one act that moves the bar, and that act is the one §4 names by name.
    """









class TheInstant(AuditCase):
    """A point in time, injected — the suite never compares two clock readings."""





class TheActor(AuditCase):
    """Who acted, per surface — and what happens when nobody did."""




    def test_the_via_of_a_sentence_is_the_interpreter_s(self):
        # §4, : the surface that reaches the interpreter does not become
        # the via — the road the act came through is `nlu`.
        door.ask("cria um papel auditor")
        self.assertEqual(self.lines()[0][audit.VIA], audit.NLU)

    def test_a_sentence_the_interpreter_refused_leaves_nothing(self):
        # A sentence that never became a proposal never reached the core: there
        # is no act to record, and a refusal of the READING is not one of the
        # engine's.
        result = door.ask("banana")
        self.assertEqual(result.kind, "refused")
        self.assertEqual(self.lines(), [])


class TheCeiling(AuditCase):
    """A wall found is a line, and only the admin reads the log (§3)."""

    def test_the_table_answers_read_and_nothing_else(self):
        self.assertEqual(permissions.catalogue().get("audit"), ("read",))
        self.assertTrue(permissions.is_known("audit:read"))
        for name in ("audit:list", "audit:create", "audit:edit", "audit:delete"):
            with self.subTest(permission=name):
                self.assertFalse(permissions.is_known(name))

    def test_the_permission_is_the_declaration_s_and_not_the_action_s_name(self):
        self.assertEqual(permissions.needed("audit", "list"), "audit:read")
        self.assertEqual(permissions.needed("audit", "view"), "audit:read")

    def test_the_help_offers_the_two_reads_and_no_write(self):
        node = next(node for node in tree.table_nodes() if node.name == "audit")
        self.assertEqual([child.name for child in node.children], ["list", "view"])


    def test_only_the_administrator_carries_it(self):
        role = actors.role_for_admin()
        self.assertIn("audit:read", permissions.carried(role))




class TheDeletion(AuditCase):
    """§4: the declaration says no row of its own is erased, and the door obeys."""

    def test_the_declaration_says_it(self):
        self.assertFalse(tables.deletable("audit"))
        self.assertEqual((schema.of("audit") or {}).get("deletable"), False)


    def test_a_number_nobody_wears_is_refused_for_the_same_reason(self):
        # The wall is the TABLE's and not the number's: which id was typed cannot
        # change the answer, and a log is exactly the table whose holes would be
        # worth hiding.
        with self.assertRaises(tables.TableError) as refused:
            tables.delete("audit", 999)
        self.assertIn("Auditoria", str(refused.exception))


    def test_the_refusal_is_itself_a_line(self):
        self.words("audit", "delete", "1")
        self.assertEqual(self.lines()[0][audit.STATUS], audit.REFUSED)
        self.assertEqual(self.lines()[0][audit.REASON], "table.error.not_deletable")



class TheMigration(AuditCase):
    """A folder that already exists gains the table, and its ceiling."""

    def declaration(self) -> Path:
        return paths.data_dir() / schema.SCHEMA_DIR / "audit.json"








class TheFieldMigration(AuditCase):
    """A folder that already has the table gains the field (§3, migration 13).

    A new field inside a declaration that is ALREADY on disk is the hard half of
    , and it is what migration nine's machinery is for: the addition meets
    whatever the person wrote there, missing keys are written, and a collision is
    THEIRS and is said out loud. Thirteen is its own step, with its own list —
    a published migration is never edited — and nine goes on meaning what it
    meant on the day it shipped.
    """

    def declaration(self) -> Path:
        return paths.data_dir() / schema.SCHEMA_DIR / "audit.json"








class TheRefusalMask(AuditCase):
    """The line is the ACT's and never the act's payload (§3)."""




if __name__ == "__main__":
    unittest.main()
