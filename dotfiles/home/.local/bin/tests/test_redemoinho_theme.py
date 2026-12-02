"""Testes do comando redemoinho-theme. Sem tocar no desktop: só --help e --dry-run."""
from __future__ import annotations

import os
import pathlib
import subprocess
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
SCRIPT = HERE.parent / "redemoinho-theme"
ROOT = HERE.parents[4]
ENV = {**os.environ, "REDEMOINHO_ROOT": str(ROOT)}


class ThemeCommandTests(unittest.TestCase):
    def test_is_executable(self):
        self.assertTrue(os.access(SCRIPT, os.X_OK), SCRIPT)

    def test_help(self):
        result = subprocess.run([str(SCRIPT), "--help"], capture_output=True, text=True, env=ENV)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("redemoinho-theme", result.stdout)
        self.assertIn("--dry-run", result.stdout)
        self.assertIn("--firefox", result.stdout)

    def test_dry_run_lists_the_adopted_files_without_writing(self):
        before = {path: path.stat().st_mtime_ns for path in SCRIPT.parent.glob("*") if path.is_file()}
        with tempfile.TemporaryDirectory() as state:
            env = {**ENV, "XDG_STATE_HOME": state}
            result = subprocess.run([str(SCRIPT), "--dry-run"], capture_output=True, text=True, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("make_theme.py", result.stdout)
        self.assertIn("make_icons.py", result.stdout)
        self.assertIn("waybar/style.css", result.stdout)
        self.assertIn("rofi/redemoinho.rasi", result.stdout)
        self.assertIn("nwg-menu/menu-start.css", result.stdout)
        self.assertIn(".config/nwg-panel/menu-start.css", result.stdout)
        self.assertIn("gtk-3.0/gtk.css", result.stdout)
        self.assertIn("gtk-3.0/settings.ini", result.stdout)
        self.assertIn("gtk-4.0/gtk.css", result.stdout)
        self.assertIn("gtk-4.0/settings.ini", result.stdout)
        # Qt sem KDE: paleta do qt6ct instalada no ~/.config/qt6ct.
        self.assertIn("qt6ct/redemoinho.conf", result.stdout)
        self.assertIn("qt6ct/qt6ct.conf", result.stdout)
        self.assertIn(".config/qt6ct/colors/redemoinho.conf", result.stdout)
        self.assertIn(".config/qt6ct/qt6ct.conf", result.stdout)
        self.assertNotIn("themes/Redemoinho", result.stdout)
        self.assertIn("kde/Redemoinho.colors", result.stdout)
        self.assertIn("--group UiSettings --key ColorScheme Redemoinho", result.stdout)
        self.assertIn("yazi/theme.toml", result.stdout)
        self.assertIn("dunst/dunstrc", result.stdout)
        self.assertIn("vlc/redemoinho.conf", result.stdout)
        self.assertIn(".config/vlc/vlcrc", result.stdout)
        self.assertIn("opencode/redemoinho.json", result.stdout)
        self.assertIn("claude/redemoinho.json", result.stdout)
        self.assertIn("claude-statusline.py", result.stdout)
        self.assertIn(".config/opencode/themes/redemoinho.json", result.stdout)
        self.assertIn(".claude/themes/redemoinho.json", result.stdout)
        self.assertIn("redemoinho-claude-statusline", result.stdout)
        self.assertNotIn("redemoinho-menu", result.stdout)
        self.assertNotIn("warm-icons", result.stdout)
        # O portal GTK3 mantém o CSS no start; o tema reinicia para os diálogos
        # de arquivo pegarem a headerbar nova sem logout.
        self.assertIn("systemctl --user restart xdg-desktop-portal-gtk", result.stdout)
        self.assertIn("/theme", result.stdout)
        self.assertIn("Theme -> redemoinho", result.stdout)
        after = {path: path.stat().st_mtime_ns for path in SCRIPT.parent.glob("*") if path.is_file()}
        self.assertEqual(before, after)

    def test_firefox_dry_run_installs_only_user_js_and_writes_no_file(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as state:
            mozilla = pathlib.Path(home) / ".mozilla" / "firefox"
            mozilla.mkdir(parents=True)
            (mozilla / "profiles.ini").write_text(
                "[Profile0]\nName=default\nIsRelative=1\nPath=abc.default\nDefault=1\n"
                "[General]\nStartWithLastProfile=1\nVersion=2\n",
                encoding="utf-8",
            )
            env = {
                **ENV,
                "HOME": home,
                "XDG_CONFIG_HOME": str(pathlib.Path(home) / ".config"),
                "XDG_STATE_HOME": state,
                "HERDR_CONFIG_PATH": str(pathlib.Path(home) / ".config/herdr/config.toml"),
            }
            result = subprocess.run(
                [str(SCRIPT), "--firefox", "--dry-run"],
                capture_output=True, text=True, env=env,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("user.js", result.stdout)
            self.assertNotIn("userContent.css", result.stdout)
            self.assertNotIn("userChrome.css", result.stdout)
            self.assertNotIn("redemoinho-wallpaper.png", result.stdout)
            profile = mozilla / "abc.default"
            self.assertFalse((profile / "user.js").exists())
            self.assertFalse((profile / "chrome" / "userContent.css").exists())

    def test_firefox_dry_run_finds_the_xdg_profile(self):
        # Firefox 161 guarda o perfil em $XDG_CONFIG_HOME/mozilla/firefox.
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as state:
            config = pathlib.Path(home) / ".config"
            profile = config / "mozilla" / "firefox" / "xyz.default-release"
            profile.mkdir(parents=True)
            (config / "mozilla" / "firefox" / "profiles.ini").write_text(
                "[Profile0]\nName=default-release\nIsRelative=1\nPath=xyz.default-release\n"
                "[Install4F96D1932A9F858E]\nDefault=xyz.default-release\nLocked=1\n",
                encoding="utf-8",
            )
            env = {
                **ENV,
                "HOME": home,
                "XDG_CONFIG_HOME": str(config),
                "XDG_STATE_HOME": state,
                "HERDR_CONFIG_PATH": str(pathlib.Path(home) / ".config/herdr/config.toml"),
            }
            result = subprocess.run(
                [str(SCRIPT), "--firefox", "--dry-run"],
                capture_output=True, text=True, env=env,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(str(profile / "user.js"), result.stdout)
            self.assertNotIn("userContent.css", result.stdout)
            self.assertNotIn("userChrome.css", result.stdout)
            self.assertNotIn("redemoinho-wallpaper.png", result.stdout)
            self.assertFalse((profile / "user.js").exists())
            self.assertFalse((profile / "chrome" / "userContent.css").exists())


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
