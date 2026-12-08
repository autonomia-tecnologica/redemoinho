"""A `.jsonl` of a table the product no longer declares survives the boot intact.

The `note` table is gone from the product, and a folder that carried
`Tabelas/notes.jsonl` keeps it: the boot neither reads it as a table, nor
rewrites it, nor deletes it. Only the code is cut; the instance's data is not.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from atchi.core import boot, paths
from atchi.data import store

ORPHAN_ROWS = '{"id": 1, "text": "uma nota antiga", "tags": []}\n'


class TheOrphanStore(unittest.TestCase):
    def setUp(self) -> None:
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        patcher = mock.patch.dict(os.environ, {paths.ROOT_ENV: self._dir.name})
        patcher.start()
        self.addCleanup(patcher.stop)

    def _orphan(self, name: str) -> Path:
        where = paths.data_dir() / name
        where.parent.mkdir(parents=True, exist_ok=True)
        where.write_text(ORPHAN_ROWS, encoding="utf-8")
        return where

    def test_an_orphan_notes_file_survives_the_boot(self):
        boot.create_working_folder()
        where = self._orphan("notes.jsonl")
        boot.create_working_folder()
        self.assertEqual(where.read_text(encoding="utf-8"), ORPHAN_ROWS)

    def test_an_orphan_file_is_not_read_as_a_table(self):
        boot.create_working_folder()
        self._orphan("tasks.jsonl")
        self.assertIsNone(store.path("tasks"))
        self.assertEqual(store.load("tasks"), [])


if __name__ == "__main__":
    unittest.main()
