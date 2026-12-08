"""Cobra que a identidade é userland: nada de sudo, pkexec, doas ou escrita em /etc e /usr.

Rodar: python3 -m unittest discover -s tests/brand/lib -p 'test_*.py'
"""
from __future__ import annotations

import os
import pathlib
import re
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CODE = ROOT / "apps" / "brand-generator"
SCRIPT_SUFFIXES = (".py", ".sh")
COMMAND = re.compile(r"(?m)^\s*(?:sudo|pkexec|doas)\b")
PIPE = re.compile(r"(?m)\|\s*(?:sudo|pkexec|doas)\b")
WRITE_SYSTEM = re.compile(
    r"(?m)\b(?:cp|mv|install|mkdir|rm|tee|chmod|chown)\b[^\n]*\s/(?:etc|usr)(?:/|\s|$)"
)


def scripts() -> list[pathlib.Path]:
    found = [
        path for path in CODE.rglob("*")
        if path.is_file()
        and path.suffix in SCRIPT_SUFFIXES
        and "__pycache__" not in path.parts
        and "tests" not in path.parts
    ]
    makefile = CODE / "Makefile"
    if makefile.is_file():
        found.append(makefile)
    return sorted(found)


class UserlandTests(unittest.TestCase):
    def test_no_root_command_in_scripts(self):
        for path in scripts():
            text = path.read_text(encoding="utf-8")
            with self.subTest(path=path.name):
                self.assertIsNone(COMMAND.search(text), f"{path}: comando com root")
                self.assertIsNone(PIPE.search(text), f"{path}: pipe para root")

    def test_no_write_to_etc_or_usr_in_scripts(self):
        for path in scripts():
            text = path.read_text(encoding="utf-8")
            with self.subTest(path=path.name):
                self.assertIsNone(WRITE_SYSTEM.search(text), f"{path}: escrita em /etc ou /usr")

    def test_installer_guards_the_home_directory(self):
        text = (CODE / "desktop" / "install.sh").read_text(encoding="utf-8")
        self.assertIn('case "$DEST_REAL" in', text)
        self.assertIn('"$HOME_REAL"/*', text)
        self.assertIn('fora de \\$HOME', text)
        self.assertIn("XDG_DATA_HOME", text)

    def test_installer_is_executable(self):
        path = CODE / "desktop" / "install.sh"
        self.assertTrue(os.access(path, os.X_OK), "install.sh sem bit de execução")

    def test_makefile_does_not_copy_into_a_consumer(self):
        text = (CODE / "Makefile").read_text(encoding="utf-8")
        generate = text.split("generate:", 1)[1].split("check:", 1)[0]
        self.assertNotIn("make_ui_icons.py", generate)
        self.assertIn("--no-generate", text)

    def test_makefile_has_no_root(self):
        text = (CODE / "Makefile").read_text(encoding="utf-8")
        self.assertIsNone(COMMAND.search(text))
        self.assertIsNone(WRITE_SYSTEM.search(text))

    def test_no_system_systemd(self):
        for path in scripts():
            text = path.read_text(encoding="utf-8")
            with self.subTest(path=path.name):
                self.assertNotIn("systemctl --system", text)
                self.assertNotIn("systemctl enable", text)


if __name__ == "__main__":
    unittest.main()
