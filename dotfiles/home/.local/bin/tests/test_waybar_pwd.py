"""Testes do waybar-pwd, sem Sway nem o banco real do OpenCode.

Rode com: python3 -m unittest discover -s dotfiles/home/.local/bin/tests
"""

from __future__ import annotations

import importlib.machinery
import importlib.util
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "waybar-pwd"
loader = importlib.machinery.SourceFileLoader("waybar_pwd", str(SCRIPT))
spec = importlib.util.spec_from_file_location("waybar_pwd", SCRIPT, loader=loader)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class TitlePathTests(unittest.TestCase):
    def test_absolute_existing_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(mod.title_path(tmp, []), os.path.normpath(tmp))

    def test_home_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "Repos" / "redemoinho"
            target.mkdir(parents=True)
            with mock.patch.dict(os.environ, {"HOME": tmp}):
                self.assertEqual(mod.title_path("~/Repos/redemoinho", []), str(target))

    def test_left_truncated_title_matches_one_cwd(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "Repos" / "redemoinho"
            target.mkdir(parents=True)
            other = Path(tmp) / "Repos" / "atchi"
            other.mkdir(parents=True)
            self.assertEqual(
                mod.title_path("…/Repos/redemoinho", [str(target), str(other)]),
                str(target),
            )

    def test_ambiguous_truncated_title_is_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            one = Path(tmp) / "one" / "home"
            two = Path(tmp) / "two" / "home"
            one.mkdir(parents=True)
            two.mkdir(parents=True)
            self.assertIsNone(mod.title_path("…/home", [str(one), str(two)]))

    def test_non_path_title_is_none(self):
        self.assertIsNone(mod.title_path("cargo build", ["/home/x/Repos/redemoinho"]))


class MarkupTests(unittest.TestCase):
    def test_escapes_pango_markup(self):
        self.assertEqual(mod.escape_markup("a & b <c>"), "a &amp; b &lt;c&gt;")


class OpenCodeDirectoryTests(unittest.TestCase):
    def make_db(self, root: Path) -> Path:
        database = root / "opencode" / "opencode.db"
        database.parent.mkdir(parents=True)
        conn = sqlite3.connect(database)
        conn.execute(
            "CREATE TABLE session_v2 (title TEXT, directory TEXT, time_updated INTEGER)"
        )
        return database

    def test_exact_title(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "Repos" / "redemoinho"
            project.mkdir(parents=True)
            db = self.make_db(root)
            conn = sqlite3.connect(db)
            conn.execute("INSERT INTO session_v2 VALUES (?, ?, ?)", ("Caminho", str(project), 1))
            conn.commit()
            conn.close()
            with mock.patch.dict(os.environ, {"XDG_DATA_HOME": tmp}):
                self.assertEqual(mod.opencode_directory("OC | Caminho"), str(project))

    def test_truncated_title_matches_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "Repos" / "redemoinho"
            project.mkdir(parents=True)
            db = self.make_db(root)
            conn = sqlite3.connect(db)
            conn.execute(
                "INSERT INTO session_v2 VALUES (?, ?, ?)",
                ("Caminho atual no topo do Ghostty", str(project), 1),
            )
            conn.commit()
            conn.close()
            with mock.patch.dict(os.environ, {"XDG_DATA_HOME": tmp}):
                self.assertEqual(
                    mod.opencode_directory("OC | Caminho atual no topo do Desktop…"),
                    str(project),
                )

    def test_without_session_title(self):
        self.assertIsNone(mod.opencode_directory("OpenCode"))


if __name__ == "__main__":
    unittest.main()
