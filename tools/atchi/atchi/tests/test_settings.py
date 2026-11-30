"""The settings through the core's door.

§4 makes the settings reachable through the core API, and this is the door. It
has two halves: `core.settings` owns the FILE — which keys exist, what a value
is, what a write refuses — and `atchi.ui.ask.setting` owns the ACT.

Every test aims Atchi at a throwaway folder with `ATCHI_ROOT`, so the checkout's
own Working Folder is never touched; none of them needs a network or a model.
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
from atchi.core import boot, settings
from atchi.data import schema, store
from atchi.i18n import tr
from atchi.ui.cli import main, tree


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
        """One word through the real `cli`."""
        output = StringIO()
        with redirect_stdout(output):
            code = main(list(args))
        return code, output.getvalue()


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
        # come; a hand moving it would be the folder lying about its own shape.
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


class TheWords(SettingsCase):
    """`atchi setting list|view|edit` — the surface, and what a wrong word costs."""

    def test_the_value_is_read_back_from_the_file(self):
        # What the answer says is what the file now HOLDS and not what was
        # typed: the write is the file's, and the file is the truth.
        code, text = self.words("setting", "edit", "minha_chave", "true")
        self.assertEqual(code, 0)
        self.assertIs(settings.get("minha_chave"), True)
        self.assertIn(tr("setting.edited", setting="minha_chave", value="true"), text)

    def test_the_tree_offers_the_word_and_its_three_actions(self):
        node = next(node for node in tree.words() if node.name == "setting")
        self.assertEqual(
            [child.name for child in node.children], ["list", "view", "edit"]
        )

    def test_a_wrong_action_is_a_usage_error(self):
        code, _ = self.words("setting", "nada")
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
