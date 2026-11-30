"""The single writer, and the read-only switch (`atchi.core.files`).

`atomic_write_text` is the one writer of a text file, and the switch is read by
the write itself: under it nothing lands on disk and the refusal names the path.
The write counter that the old cadence read is gone with the cadence, so nothing
here counts writes.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from atchi.core import files


class TheWriteThroughTheDoor(unittest.TestCase):
    """`atomic_write_text` is the one writer: it lands the text whole, and under
    the switch it writes nothing and says so by name."""

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.target = Path(self.scratch.name) / "nota.txt"

    def tearDown(self):
        self.scratch.cleanup()

    def test_a_write_lands_whole_and_leaves_no_temporary_behind(self):
        with mock.patch.dict(os.environ, {files.ENV_READONLY: "0"}):
            files.atomic_write_text(self.target, "uma linha\n")
        self.assertEqual(self.target.read_text(encoding="utf-8"), "uma linha\n")
        self.assertFalse(self.target.with_name(self.target.name + ".tmp").exists())

    def test_under_the_switch_nothing_is_written_and_the_refusal_names_the_path(self):
        with mock.patch.dict(os.environ, {files.ENV_READONLY: "1"}):
            with self.assertRaises(files.ReadOnly) as raised:
                files.atomic_write_text(self.target, "não deveria existir\n")
        self.assertFalse(self.target.exists())
        self.assertIn("nota.txt", str(raised.exception.where))


class TheSwitch(unittest.TestCase):
    def test_it_reads_the_environment(self):
        for value, expected in (
            ("1", True), ("true", True), ("YES", True), ("on", True),
            ("0", False), ("", False), ("nao", False),
        ):
            with self.subTest(value=value):
                with mock.patch.dict(os.environ, {files.ENV_READONLY: value}):
                    self.assertEqual(files.readonly(), expected)

    def test_unset_is_writable(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(files.ENV_READONLY, None)
            self.assertFalse(files.readonly())

    def test_guard_refuses_only_when_the_switch_is_on(self):
        with mock.patch.dict(os.environ, {files.ENV_READONLY: "1"}):
            with self.assertRaises(files.ReadOnly) as raised:
                files.guard("algum/caminho")
            self.assertEqual(raised.exception.where, "algum/caminho")
        with mock.patch.dict(os.environ, {files.ENV_READONLY: "0"}):
            files.guard("algum/caminho")  # does not raise


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
