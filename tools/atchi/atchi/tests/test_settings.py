"""The settings through the core's door — `setting:read`, `setting:edit`, the line.

's third slice: §4 makes the settings reachable through the core API, and
this is the door. It has two halves, and both are measured here: `core.settings`
owns the FILE — which keys exist, what a value is, what a write refuses — and
`atchi.ui.ask.setting` owns the ACT, because it is the one that knows the actor and
the via, and therefore the one that owes §3 its line.

Four sentences are held to the code:

- **the door is the only one a surface has.** §5 says the `cli` reaches
  everything, and it reaches the settings by `setting list|view|edit` — the three
  words are the object's own actions, read from the catalogue, and `setting:read`
  is the one read while `setting:edit` is the one write.
- **what a VALUE is, the core says.** `0.95` is the float the filter compares
  against, `true` turns a permission on, and `forms` is the word the gate reads:
  one reader, and it is not the surface's.
- **what the door refuses is named, and nothing is written.** A key Atchi owns and a
  key with no name are refused by name, and the file does not move.
- **an edit is an act like any other**: exactly one line, one version, the via of
  the surface and the actor of the folder — and a READ leaves nothing at all.

Every test aims Atchi at a throwaway folder with `ATCHI_ROOT`, so the checkout's own
Working Folder is never touched; none of them needs a network or a model.
"""

from __future__ import annotations

import os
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
    permissions,
    settings,
)
from atchi.data import schema, store
from atchi.i18n import tr
from atchi.ui.cli import main, tree
from atchi.ui.webapp import app as webapp


class SettingsCase(unittest.TestCase):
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

    def words(self, *args: str) -> tuple[int, str]:
        """One word through the real `cli`, so the actor and the via are the ones
        that surface resolves and not the ones a test hands in."""
        output = StringIO()
        with redirect_stdout(output):
            code = main(list(args))
        return code, output.getvalue()

    def lines(self) -> list[dict]:
        return store.load("audit")


class TheDoor(SettingsCase):
    """`core.settings` — the file's door: which keys, what a value is, and what a
    write refuses."""


    def test_a_key_the_product_does_not_read_is_still_shown(self):
        # The file is the PERSON's: a door that hid half of it would be the door
        # lying, so what the folder carries comes along, after the known ones.
        settings.save({**settings.load(), "minha_chave": 7})
        self.assertEqual(settings.keys()[-1], "minha_chave")



    def test_a_key_at_owns_is_refused_by_name(self):
        # `schema` is what a migration reads to know how far this folder has
        # come; a hand moving it would be the folder lying about its own shape,
        # and the next update would skip the catch-up the stamp exists for.
        with self.assertRaises(settings.Refused) as refused:
            settings.put("schema", 2)
        self.assertEqual(refused.exception.key, "setting.error.reserved")
        self.assertEqual(str(refused.exception), tr("setting.error.reserved", setting="schema"))
        self.assertEqual(settings.get("schema"), settings.SCHEMA)

    def test_a_key_with_no_name_is_refused(self):
        for name in ("", "   "):
            with self.subTest(key=name):
                with self.assertRaises(settings.Refused) as refused:
                    settings.put(name, 1)
                self.assertEqual(refused.exception.key, "setting.error.key")







class TheCatalogue(SettingsCase):
    """The object in the catalogue: two permissions, and three words."""

    def test_the_settings_declare_the_one_read_and_the_one_write(self):
        self.assertEqual(permissions.catalogue().get(permissions.SETTING), ("read", "edit"))
        for name, known in (
            ("setting:read", True),
            ("setting:edit", True),
            ("setting:list", False),
            ("setting:view", False),
            ("setting:create", False),
            ("setting:delete", False),
        ):
            with self.subTest(permission=name):
                self.assertIs(permissions.is_known(name), known)

    def test_the_words_are_the_actions_the_object_declares(self):
        # The narrowing of an object that is not a table is declared in the
        # catalogue, and read by the same door a table's is: `list` and `view`
        # are the read, `edit` is the write, and the order is the engine's.
        self.assertEqual(
            permissions.actions(permissions.SETTING), ("list", "view", "edit")
        )
        self.assertEqual(permissions.needed(permissions.SETTING, "list"), "setting:read")
        self.assertEqual(permissions.needed(permissions.SETTING, "view"), "setting:read")
        self.assertEqual(permissions.needed(permissions.SETTING, "edit"), "setting:edit")

    def test_the_tree_offers_the_word_and_its_three_actions(self):
        node = next(node for node in tree.words() if node.name == permissions.SETTING)
        self.assertEqual(
            [child.name for child in node.children], ["list", "view", "edit"]
        )

    def test_the_admin_role_carries_both(self):
        role = actors.role_for_admin()
        self.assertIn("setting:read", permissions.carried(role))
        self.assertIn("setting:edit", permissions.carried(role))


class TheWords(SettingsCase):
    """`atchi setting list|view|edit` — the surface, and what a wrong word costs."""





    def test_the_value_is_read_back_from_the_file(self):
        # What the answer says is what the file now HOLDS and not what was
        # typed: the write is the file's, and the file is the truth.
        code, text = self.words("setting", "edit", "basic_auth", "true")
        self.assertEqual(code, 0)
        self.assertIs(settings.get("basic_auth"), True)
        self.assertTrue(webapp.basic_allowed())
        self.assertIn(tr("setting.edited", setting="basic_auth", value="true"), text)








class TheLine(SettingsCase):
    """The act and its line — and the read that leaves nothing at all."""






    def test_a_refusal_is_a_line_with_the_reason_key_and_no_value(self):
        code, _ = self.words("setting", "edit", "schema", "2")
        self.assertEqual(code, 1)
        row = self.lines()[0]
        self.assertEqual(row[audit.STATUS], audit.REFUSED)
        self.assertEqual(row[audit.REASON], "setting.error.reserved")
        self.assertEqual(row[audit.WHAT], "setting:edit")
        self.assertNotIn("2", str(row.get("reason", "")))




class TheInstant(SettingsCase):
    """The line is stamped by the engine, like every other one (§3)."""




if __name__ == "__main__":
    unittest.main()
