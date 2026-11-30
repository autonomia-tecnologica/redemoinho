"""A segurança de `Arquivos/`: traversal, symlink, --force e somente leitura."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from atchi import files, i18n
from atchi.core import io


class Safety(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.root = Path(self.scratch.name)
        self.env = mock.patch.dict(
            os.environ, {"ATCHI_ROOT": str(self.root), "AT_LANG": "pt_BR"}
        )
        self.env.start()
        i18n.reset()
        self.library = self.root / "Arquivos"
        self.library.mkdir()

    def tearDown(self):
        self.env.stop()
        i18n.reset()
        self.scratch.cleanup()

    def outside(self) -> Path:
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        return Path(other.name)

    def test_traversal_is_refused_before_the_disk(self):
        for name in ("../fora.md", "a/../../fora.md", "..", "./../x"):
            with self.subTest(name=name):
                with self.assertRaises(files.Refused):
                    files.inside(name)
                with self.assertRaises(files.Refused):
                    files.read(name)

    def test_an_absolute_path_is_refused(self):
        for name in ("/etc/passwd", "C:/Windows/win.ini", "//servidor/nota"):
            with self.subTest(name=name):
                with self.assertRaises(files.Refused):
                    files.inside(name)

    def test_a_backslash_or_nul_is_refused(self):
        for name in ("a\\b.md", "a\0b.md"):
            with self.subTest(name=repr(name)):
                with self.assertRaises(files.Refused):
                    files.inside(name)

    def test_a_symlink_to_an_outside_file_is_refused(self):
        target = self.outside() / "segredo.txt"
        target.write_text("segredo\n", encoding="utf-8")
        (self.library / "link.txt").symlink_to(target)
        with self.assertRaises(files.Refused):
            files.read("link.txt")
        with self.assertRaises(files.Refused):
            files.write("link.txt", "x", force=True)
        self.assertEqual(target.read_text(encoding="utf-8"), "segredo\n")

    def test_a_symlinked_folder_is_not_descended(self):
        other = self.outside()
        (other / "dentro.md").write_text("x", encoding="utf-8")
        (self.library / "atalho").symlink_to(other, target_is_directory=True)
        self.assertEqual(files.list_entries(), ["atalho"])
        self.assertEqual(files.list_entries(recursive=True), ["atalho"])
        self.assertEqual(files.find("*.md"), [])

    def test_delete_of_a_symlink_removes_the_link_not_the_target(self):
        target = self.outside() / "alvo.txt"
        target.write_text("fica\n", encoding="utf-8")
        (self.library / "link.txt").symlink_to(target)
        files.delete("link.txt", force=True)
        self.assertFalse((self.library / "link.txt").is_symlink())
        self.assertTrue(target.exists())
        self.assertEqual(target.read_text(encoding="utf-8"), "fica\n")

    def test_the_root_is_never_deleted(self):
        files.write("nota.md", "x")
        with self.assertRaises(files.Refused):
            files.delete("", force=True, recursive=True)
        with self.assertRaises(files.Refused):
            files.delete(".", force=True, recursive=True)
        self.assertTrue(self.library.is_dir())

    def test_a_delete_without_force_is_refused(self):
        files.write("nota.md", "x")
        with self.assertRaises(files.Refused):
            files.delete("nota.md")
        self.assertTrue((self.library / "nota.md").exists())

    def test_a_folder_delete_without_recursive_is_refused(self):
        files.write("sub/nota.md", "x", parents=True)
        with self.assertRaises(files.Refused):
            files.delete("sub", force=True)
        self.assertTrue((self.library / "sub" / "nota.md").exists())

    def test_a_binary_is_refused_by_read(self):
        (self.library / "dado.bin").write_bytes(b"\x89PNG\0\0\0")
        with self.assertRaises(files.Refused):
            files.read("dado.bin")

    def test_the_read_ceiling_is_the_one_the_command_asks_for(self):
        files.write("nota.md", "a" * 100)
        with self.assertRaises(files.Refused):
            files.read("nota.md", max_bytes=99)

    def test_the_write_ceiling_refuses_and_writes_nothing(self):
        with self.assertRaises(files.Refused):
            files.write("grande.md", "a" * (files.listing.MAX_WRITE_BYTES + 1))
        self.assertFalse((self.library / "grande.md").exists())

    def test_readonly_refuses_before_anything_is_touched(self):
        with mock.patch.dict(os.environ, {"ATCHI_READONLY": "1"}):
            with self.assertRaises(io.ReadOnly) as raised:
                files.write("nota.md", "x")
            with self.assertRaises(io.ReadOnly):
                files.mkdir("sub")
        self.assertIn("nota.md", str(raised.exception.where))
        self.assertFalse((self.library / "nota.md").exists())
        self.assertFalse((self.library / "sub").exists())

    def test_readonly_also_guards_move_copy_and_delete(self):
        files.write("um.md", "x")
        files.write("dois.md", "x")
        with mock.patch.dict(os.environ, {"AT_READONLY": "1"}):
            for action in (
                lambda: files.move("um.md", "tres.md"),
                lambda: files.copy("um.md", "quatro.md"),
                lambda: files.delete("dois.md", force=True),
            ):
                with self.subTest(action=action):
                    with self.assertRaises(io.ReadOnly):
                        action()
        self.assertTrue((self.library / "um.md").exists())
        self.assertTrue((self.library / "dois.md").exists())

    def test_readonly_does_not_birth_the_folder(self):
        empty = tempfile.TemporaryDirectory()
        self.addCleanup(empty.cleanup)
        with mock.patch.dict(
            os.environ, {"ATCHI_ROOT": empty.name, "ATCHI_READONLY": "1"}
        ):
            i18n.reset()
            with self.assertRaises(io.ReadOnly):
                files.write("nota.md", "x")
            self.assertFalse((Path(empty.name) / "App").exists())
            self.assertFalse((Path(empty.name) / "Arquivos").exists())


if __name__ == "__main__":
    unittest.main()
