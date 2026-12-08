"""O dunst é o daemon de notificação do Sway e usa a fonte de leitura do tema."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
SWAY_CONF = ROOT / "dotfiles/home/.config/sway/redemoinho-sway.conf"
ARCH_BASE = ROOT / "dotfiles/pkg/arch-base.txt"
DUNST = ROOT / "apps" / "brand-generator" / "theme" / "dunst.py"


class NotificationTests(unittest.TestCase):
    def test_sway_starts_dunst(self):
        text = SWAY_CONF.read_text(encoding="utf-8")
        self.assertRegex(text, r"(?m)^exec --no-startup-id dunst$")

    def test_arch_base_declares_dunst(self):
        packages = ARCH_BASE.read_text(encoding="utf-8").splitlines()
        self.assertIn("dunst", packages)

    def test_dunst_uses_the_ui_font_and_foreground_text(self):
        text = DUNST.read_text(encoding="utf-8")
        self.assertIn('font = ui_font(tokens, desktop_size(tokens, "notification"))', text)
        self.assertIn('[urgency_low]', text)
        self.assertIn('foreground = "{bar["text"]}"', text)


if __name__ == "__main__":
    unittest.main()
