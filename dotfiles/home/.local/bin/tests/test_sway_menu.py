"""Testes do sway-menu: o wrapper chamado pelo Sway e pela Waybar ().

O nwg-menu é substituído por um stub no PATH; nada abre janela.
"""
from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
SCRIPT = HERE.parent / "sway-menu"


class SwayMenuTests(unittest.TestCase):
    def test_is_executable_and_uses_nwg_menu(self):
        self.assertTrue(os.access(SCRIPT, os.X_OK), SCRIPT)
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("exec nwg-menu", text)
        self.assertNotIn("redemoinho-menu", text)

    def test_passes_the_desktop_flags_to_nwg_menu(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            fake = tmp_path / "nwg-menu"
            dumped = tmp_path / "args"
            fake.write_text(
                "#!/bin/sh\nprintf '%s\\n' \"$@\" > " + str(dumped) + "\n",
                encoding="utf-8",
            )
            fake.chmod(0o755)
            env = {**os.environ, "PATH": f"{tmp_path}:{os.environ.get('PATH', '')}"}
            result = subprocess.run([str(SCRIPT)], capture_output=True, text=True,
                                    env=env, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            args = dumped.read_text(encoding="utf-8").split("\n")
            expected = [
                "-wm", "sway",
                "-term", "ghostty",
                "-fm", "ghostty -e yazi",
                "-cmd-lock", "swaylock -f -c 000000",
                "-cmd-logout", "swaymsg exit",
                "-cmd-restart", "systemctl reboot",
                "-cmd-shutdown", "systemctl poweroff",
                "-mb", "31",
            ]
            self.assertEqual(args[:len(expected)], expected)

    def test_falls_back_to_rofi_drun_without_nwg_menu(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            dumped = tmp_path / "args"
            fake = tmp_path / "rofi"
            fake.write_text(
                "#!/bin/sh\nprintf '%s\\n' \"$@\" > " + str(dumped) + "\n",
                encoding="utf-8",
            )
            fake.chmod(0o755)
            result = subprocess.run(
                [shutil.which("bash"), str(SCRIPT)], capture_output=True, text=True,
                env={**os.environ, "PATH": str(tmp_path)}, timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                dumped.read_text(encoding="utf-8").split("\n")[:2],
                ["-show", "drun"],
            )

    def test_call_sites_use_the_wrapper(self):
        root = HERE.parents[4]
        sway = (root / "dotfiles/home/.config/sway/redemoinho-sway.conf").read_text(
            encoding="utf-8")
        waybar = (root / "dotfiles/home/.config/waybar/config.jsonc").read_text(
            encoding="utf-8")
        self.assertIn("set $menu ~/.local/bin/sway-menu", sway)
        self.assertIn('"on-click": "~/.local/bin/sway-menu"', waybar)
        self.assertNotIn("redemoinho-menu", sway + waybar)
        self.assertNotIn("menu.rasi", sway + waybar)


if __name__ == "__main__":
    unittest.main()
