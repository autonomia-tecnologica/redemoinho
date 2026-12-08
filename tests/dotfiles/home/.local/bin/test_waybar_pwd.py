"""Testes do waybar-pwd, sem Sway.

Rode com: python3 -m unittest discover -s tests/dotfiles/home/.local/bin
"""

from __future__ import annotations

import importlib.machinery
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[5]
SCRIPT = ROOT / "dotfiles/home/.local/bin/waybar-pwd"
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


if __name__ == "__main__":
    unittest.main()
