"""The resolution of a folder's name: every face, and the internal name.

`paths.candidates` is the whole promise that a folder that keeps an old name is
still the folder Atchi reads (§3). These tests hold the ORDER it tries and the fact
that a retired face answers — the two things a rename can break.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from atchi import i18n
from atchi.core import paths


class Resolution(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.root = Path(self.scratch.name)
        self.env = mock.patch.dict(
            os.environ, {"ATCHI_ROOT": str(self.root), "AT_LANG": "pt_BR"}
        )
        self.env.start()
        i18n.reset()

    def tearDown(self):
        self.env.stop()
        i18n.reset()
        self.scratch.cleanup()

    def test_a_folder_under_the_retired_name_is_still_found(self):
        # A pessoa não perde os arquivos: a resolução aceita a grafia que a
        # pasta ainda carrega, e `files_dir()` a devolve.
        old = self.root / "Biblioteca"
        old.mkdir()
        (old / "nota.md").write_text("olá\n", encoding="utf-8")
        self.assertEqual(paths.folder("files"), old)
        self.assertEqual(paths.files_dir(), old)
        self.assertEqual(
            (paths.files_dir() / "nota.md").read_text(encoding="utf-8"), "olá\n"
        )

    def test_the_candidates_try_every_face_then_the_internal_name(self):
        # A língua ativa, a outra língua, as faces aposentadas na ordem em que
        # foram declaradas, e o nome interno por último.
        self.assertEqual(
            paths.candidates("files"),
            ("Arquivos", "Biblioteca", "Library", "Files", "prose", "files"),
        )

    def test_a_shared_folder_under_the_retired_name_is_still_found(self):
        # A face aposentada de `shared/` continua resolvida: quem não migrou
        # ainda lê os arquivos que guardou em `Compartilhada/`.
        old = self.root / "Compartilhada"
        old.mkdir()
        (old / "nota.md").write_text("olá\n", encoding="utf-8")
        self.assertEqual(paths.folder("shared"), old)
        self.assertEqual(paths.shared_dir(), old)

    def test_the_shared_candidates_put_the_retired_face_before_the_internal_name(self):
        self.assertEqual(
            paths.candidates("shared"),
            ("Compartilhado", "Shared", "Compartilhada", "shared"),
        )


if __name__ == "__main__":
    unittest.main()
