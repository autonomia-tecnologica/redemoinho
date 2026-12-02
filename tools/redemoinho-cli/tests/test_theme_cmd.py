"""`redemoinho theme` (src/theme_cmd.py): only --help and --dry-run, never touching the desktop."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent.parent
REDEMOINHO = ROOT / "redemoinho"


class ThemeCommandTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name).resolve()
        self.env = dict(os.environ, HOME=str(self.home), REDEMOINHO_ROOT=str(REPO), NO_COLOR="1",
                        XDG_CONFIG_HOME=str(self.home / ".config"),
                        HERDR_CONFIG_PATH=str(self.home / ".config/herdr/config.toml"))
        self.env.pop("SWAYSOCK", None)

    def run_theme(self, *args):
        return subprocess.run([sys.executable, str(REDEMOINHO), "theme", *args], env=self.env,
                              capture_output=True, text=True, check=False, timeout=120)

    def test_help(self):
        result = self.run_theme("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        for text in ("redemoinho theme", "--dry-run", "--firefox", "--no-reload"):
            self.assertIn(text, result.stdout)

    def test_unknown_option_is_a_usage_error(self):
        self.assertEqual(self.run_theme("--nope").returncode, 2)

    def test_missing_root_fails_with_a_message(self):
        self.env["REDEMOINHO_ROOT"] = str(self.home / "nowhere")
        result = self.run_theme("--dry-run")
        self.assertEqual(result.returncode, 1)
        self.assertIn("make_theme.py", result.stderr)

    def test_dry_run_lists_the_adopted_files_without_writing(self):
        result = self.run_theme("--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        out = result.stdout
        for text in ("make_theme.py", "make_icons.py", "waybar/style.css", "rofi/redemoinho.rasi",
                     "nwg-menu/menu-start.css", ".config/nwg-panel/menu-start.css",
                     "gtk-3.0/gtk.css", "gtk-3.0/settings.ini", "gtk-4.0/gtk.css",
                     "gtk-4.0/settings.ini", "qt6ct/redemoinho.conf", "qt6ct/qt6ct.conf",
                     ".config/qt6ct/colors/redemoinho.conf", ".config/qt6ct/qt6ct.conf",
                     "kde/Redemoinho.colors", "--group UiSettings --key ColorScheme Redemoinho",
                     "yazi/theme.toml", "dunst/dunstrc", "vlc/redemoinho.conf", ".config/vlc/vlcrc",
                     "opencode/redemoinho.json", "claude/redemoinho.json",
                     ".config/opencode/themes/redemoinho.json", ".claude/themes/redemoinho.json",
                     "systemctl --user restart xdg-desktop-portal-gtk", "/theme",
                     "Theme -> redemoinho"):
            self.assertIn(text, out)
        self.assertNotIn("themes/Redemoinho", out)
        self.assertNotIn("warm-icons", out)
        self.assertNotIn("claude-statusline", out)
        self.assertEqual(list(self.home.rglob("*")), [], "dry-run must write nothing under HOME")

    def test_firefox_dry_run_installs_only_user_js(self):
        mozilla = self.home / ".mozilla" / "firefox"
        mozilla.mkdir(parents=True)
        (mozilla / "profiles.ini").write_text(
            "[Profile0]\nName=default\nIsRelative=1\nPath=abc.default\nDefault=1\n"
            "[General]\nStartWithLastProfile=1\nVersion=2\n", encoding="utf-8")
        result = self.run_theme("--firefox", "--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("user.js", result.stdout)
        self.assertIn("wallpaper/library/v1-custom-dark-center-1-", result.stdout)
        for gone in ("userContent.css", "userChrome.css", "redemoinho-wallpaper.png"):
            self.assertNotIn(gone, result.stdout)
        self.assertFalse((mozilla / "abc.default" / "user.js").exists())

    def test_firefox_dry_run_finds_the_xdg_profile(self):
        config = self.home / ".config" / "mozilla" / "firefox"
        profile = config / "xyz.default-release"
        profile.mkdir(parents=True)
        (config / "profiles.ini").write_text(
            "[Profile0]\nName=default-release\nIsRelative=1\nPath=xyz.default-release\n"
            "[Install4F96D1932A9F858E]\nDefault=xyz.default-release\nLocked=1\n", encoding="utf-8")
        result = self.run_theme("--firefox", "--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(str(profile / "user.js"), result.stdout)
        self.assertFalse((profile / "user.js").exists())


if __name__ == "__main__":
    unittest.main()
