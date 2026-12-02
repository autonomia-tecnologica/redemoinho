"""Qt (Ark/Okular/Kdenlive) herda a paleta sem Plasma/KDE: o ambiente do desktop aponta para o qt6ct."""
from __future__ import annotations

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[5]


class QtEnvironmentTests(unittest.TestCase):
    """Qt (Ark/Okular/Kdenlive) herda a paleta sem Plasma/KDE."""

    CONF = ROOT / "dotfiles/home/.config/environment.d/10-qt.conf"

    def test_qt_platform_theme_is_qt6ct(self):
        self.assertTrue(self.CONF.is_file(), self.CONF)
        lines = [
            line.strip()
            for line in self.CONF.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        self.assertIn("QT_QPA_PLATFORMTHEME=qt6ct", lines)
        # qgtk3 e plasma-integration ficam fora (decisão do arquiteto).
        self.assertNotIn("QT_QPA_PLATFORMTHEME=gtk3", lines)
        self.assertNotIn("QT_QPA_PLATFORMTHEME=kde", lines)

    def test_plasma_integration_stays_out(self):
        # Decisão do arquiteto (30/11/2026): GTK3/GTK4 e Qt, sem Plasma/KDE.
        text = self.CONF.read_text(encoding="utf-8")
        self.assertNotIn("plasma-integration", text)
        self.assertNotIn("QT_QPA_PLATFORMTHEME=kde", text)

    def test_gtk_settings_keep_adwaita(self):
        # O tema nomeado incompleto quebrava os apps GTK; o Qt não depende dele.
        for version in (3, 4):
            settings = ROOT / f"dotfiles/home/.config/gtk-{version}.0/settings.ini"
            with self.subTest(version=version):
                text = settings.read_text(encoding="utf-8")
                self.assertIn("gtk-theme-name=Adwaita", text)


if __name__ == "__main__":
    unittest.main()
