"""§7b's secret, on the READING side (, fatia A): `at.core.gate_secret`.

The AT reads the secret the instance's infra wrote; it never draws it. So what is
proved here is the reader: which file it reads, which one wins, and that a
missing or empty file closes the gate instead of drawing one.
"""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from at import i18n
from at.core import boot, gate_secret


class TheSecretReader(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        # `AT_GATE_FILE` is set empty here, so the folder's file is what is read
        # unless a test hands a copy on purpose.
        self.env = mock.patch.dict(
            os.environ,
            {"AT_ROOT": self.scratch.name, "AT_LANG": "pt_BR",
             gate_secret.GATE_PATH_ENV: ""},
        )
        self.env.start()
        self.addCleanup(self.env.stop)
        i18n.reset()
        self.addCleanup(i18n.reset)
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()

    def test_the_header_is_the_one_the_edge_sends(self):
        self.assertEqual(gate_secret.GATE_HEADER, "X-AT-Gate")

    def test_the_folder_file_is_app_gate(self):
        self.assertEqual(gate_secret.gate_path(), Path(self.scratch.name) / "App" / "gate")

    def test_the_secret_is_read_off_the_folder_file(self):
        gate_secret.gate_path().write_text("segredo-da-infra\n", encoding="utf-8")
        self.assertEqual(gate_secret.gate_secret(), "segredo-da-infra")

    def test_a_handed_copy_is_read_before_the_folder_file(self):
        gate_secret.gate_path().write_text("da-pasta\n", encoding="utf-8")
        handed = Path(self.scratch.name) / "handed"
        handed.write_text("materializado\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {gate_secret.GATE_PATH_ENV: str(handed)}):
            self.assertEqual(gate_secret.gate_handed(), handed)
            self.assertEqual(gate_secret.gate_secret(), "materializado")

    def test_a_missing_file_is_no_secret_and_nothing_is_drawn(self):
        self.assertIsNone(gate_secret.gate_secret())
        self.assertFalse(gate_secret.gate_path().exists())

    def test_an_empty_file_is_no_secret(self):
        gate_secret.gate_path().write_text("\n", encoding="utf-8")
        self.assertIsNone(gate_secret.gate_secret())


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
