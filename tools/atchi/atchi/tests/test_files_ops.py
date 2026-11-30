"""Os atos sobre `Arquivos/` (`atchi.files.ops`) — sem passar pela CLI."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from atchi import files, i18n


class FilesCase(unittest.TestCase):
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

    @property
    def library(self) -> Path:
        return self.root / "Arquivos"


class TheRoot(FilesCase):
    def test_write_births_app_and_arquivos(self):
        files.write("nota.md", "olá\n")
        self.assertTrue((self.root / "App" / "settings.json").is_file())
        self.assertTrue(self.library.is_dir())
        self.assertFalse((self.root / "Tabelas").exists())

    def test_list_does_not_birth_anything(self):
        self.assertEqual(files.list_entries(), [])
        self.assertFalse((self.root / "App").exists())
        self.assertFalse(self.library.exists())

    def test_a_legacy_name_is_still_the_same_folder(self):
        old = self.root / "Biblioteca"
        old.mkdir()
        (old / "nota.md").write_text("antiga\n", encoding="utf-8")
        self.assertEqual(files.root.root(), old)
        self.assertEqual(files.read("nota.md")["text"], "antiga\n")
        files.write("nova.md", "nova\n")
        self.assertTrue((old / "nova.md").is_file())
        self.assertFalse(self.library.exists())

    def test_every_legacy_face_is_read(self):
        for name in ("Files", "Library", "prose"):
            with self.subTest(name=name):
                other = tempfile.TemporaryDirectory()
                self.addCleanup(other.cleanup)
                with mock.patch.dict(os.environ, {"ATCHI_ROOT": other.name}):
                    i18n.reset()
                    where = Path(other.name) / name
                    where.mkdir()
                    (where / "nota.md").write_text(name, encoding="utf-8")
                    self.assertEqual(files.read("nota.md")["text"], name)


class Listing(FilesCase):
    def test_a_folder_is_listed_with_a_slash_and_files_without(self):
        files.write("sub/nota.md", "x", parents=True)
        files.write("raiz.md", "x")
        self.assertEqual(files.list_entries(), ["Bem-vindo.md", "raiz.md", "sub/"])
        self.assertEqual(files.list_entries("sub"), ["sub/nota.md"])

    def test_recursive_lists_the_whole_tree(self):
        files.write("a/b/c.md", "x", parents=True)
        self.assertEqual(files.list_entries(recursive=True),
                         ["Bem-vindo.md", "a/", "a/b/", "a/b/c.md"])

    def test_hidden_entries_are_left_out_unless_asked(self):
        files.write(".oculto.md", "x")
        files.write("visivel.md", "x")
        self.assertEqual(files.list_entries(), ["Bem-vindo.md", "visivel.md"])
        self.assertEqual(files.list_entries(show_all=True),
                         [".oculto.md", "Bem-vindo.md", "visivel.md"])

    def test_find_without_a_slash_matches_the_basename(self):
        files.write("a/nota.md", "x", parents=True)
        files.write("b/outra.txt", "x", parents=True)
        self.assertEqual(files.find("*.md"), ["Bem-vindo.md", "a/nota.md"])
        self.assertEqual(files.find("nota.*"), ["a/nota.md"])

    def test_find_with_a_slash_matches_the_relative_path(self):
        files.write("a/nota.md", "x", parents=True)
        files.write("b/nota.md", "x", parents=True)
        self.assertEqual(files.find("a/*.md"), ["a/nota.md"])

    def test_find_uses_the_glob_brackets_and_question_mark(self):
        files.write("nota1.md", "x")
        files.write("nota2.md", "x")
        self.assertEqual(files.find("nota[12].md"), ["nota1.md", "nota2.md"])
        self.assertEqual(files.find("nota?.md"), ["nota1.md", "nota2.md"])


class Reading(FilesCase):
    def test_read_answers_the_utf8_text(self):
        files.write("nota.md", "primeira\nsegunda\n")
        answer = files.read("nota.md")
        self.assertEqual(answer["text"], "primeira\nsegunda\n")
        self.assertEqual(answer["path"], "nota.md")
        self.assertEqual(answer["bytes"], len("primeira\nsegunda\n".encode()))

    def test_read_refuses_a_file_above_the_limit(self):
        files.write("grande.md", "a" * 20)
        with self.assertRaises(files.Refused) as raised:
            files.read("grande.md", max_bytes=10)
        self.assertIn("10", str(raised.exception))

    def test_read_refuses_a_binary(self):
        files.write("dado.bin", "antes")
        (self.library / "dado.bin").write_bytes(b"a\0b")
        with self.assertRaises(files.Refused):
            files.read("dado.bin")


class Writing(FilesCase):
    def test_overwrite_needs_force(self):
        files.write("nota.md", "um\n")
        with self.assertRaises(files.Refused):
            files.write("nota.md", "dois\n")
        self.assertEqual(files.read("nota.md")["text"], "um\n")
        files.write("nota.md", "dois\n", force=True)
        self.assertEqual(files.read("nota.md")["text"], "dois\n")

    def test_append_adds_without_force(self):
        files.write("nota.md", "um\n")
        files.write("nota.md", "dois\n", append=True)
        self.assertEqual(files.read("nota.md")["text"], "um\ndois\n")

    def test_a_missing_parent_needs_parents(self):
        with self.assertRaises(files.Refused):
            files.write("a/b/nota.md", "x")
        files.write("a/b/nota.md", "x", parents=True)
        self.assertEqual(files.read("a/b/nota.md")["text"], "x")

    def test_write_is_atomic_and_leaves_no_temporary(self):
        files.write("nota.md", "uma linha\n")
        self.assertFalse((self.library / "nota.md.tmp").exists())


class Moving(FilesCase):
    def test_move_renames_and_needs_force_to_replace(self):
        files.write("um.md", "um")
        files.write("dois.md", "dois")
        files.move("um.md", "tres.md")
        self.assertEqual(files.read("tres.md")["text"], "um")
        with self.assertRaises(files.Refused):
            files.move("tres.md", "dois.md")
        files.move("tres.md", "dois.md", force=True)
        self.assertEqual(files.read("dois.md")["text"], "um")

    def test_copy_copies_a_file(self):
        files.write("um.md", "um")
        files.copy("um.md", "dois.md")
        self.assertEqual(files.read("dois.md")["text"], "um")

    def test_copy_of_a_folder_needs_recursive(self):
        files.write("sub/nota.md", "x", parents=True)
        with self.assertRaises(files.Refused):
            files.copy("sub", "outra")
        files.copy("sub", "outra", recursive=True)
        self.assertEqual(files.read("outra/nota.md")["text"], "x")

    def test_copy_into_an_existing_folder_keeps_the_name(self):
        files.write("um.md", "um")
        files.mkdir("sub")
        files.copy("um.md", "sub")
        self.assertEqual(files.read("sub/um.md")["text"], "um")


class CreatingAndDeleting(FilesCase):
    def test_mkdir_creates_a_folder_or_a_tree(self):
        files.mkdir("um")
        self.assertTrue((self.library / "um").is_dir())
        with self.assertRaises(files.Refused):
            files.mkdir("a/b")
        files.mkdir("a/b", parents=True)
        self.assertTrue((self.library / "a" / "b").is_dir())

    def test_delete_needs_force_and_a_folder_needs_recursive(self):
        files.write("sub/nota.md", "x", parents=True)
        with self.assertRaises(files.Refused):
            files.delete("sub/nota.md")
        with self.assertRaises(files.Refused):
            files.delete("sub", force=True)
        files.delete("sub", force=True, recursive=True)
        self.assertFalse((self.library / "sub").exists())

    def test_delete_of_a_file(self):
        files.write("nota.md", "x")
        files.delete("nota.md", force=True)
        self.assertFalse((self.library / "nota.md").exists())


if __name__ == "__main__":
    unittest.main()
