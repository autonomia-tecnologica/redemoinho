"""Testes do redemoinho-mode: tudo em $HOME/XDG temporários, sem tocar no desktop.

Os destinos reais do dotfiles são symlinks para o repo (bin/link-configs.sh);
aqui usamos symlinks de mentira para os mesmos arquivos e conferimos que o repo
não muda quando o modo mono entra ou sai.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
SCRIPT = HERE.parent / "redemoinho-mode"
ROOT = HERE.parents[4]
DIST = ROOT / "brand/dist"

SWAY_REL = "sway/redemoinho-colors.conf"
SWAY_REPO = "dotfiles/home/.config/sway/redemoinho-colors.conf"
SWAY_DST = ".config/sway/redemoinho-colors.conf"
WAYBAR_REL = "waybar/style.css"
WAYBAR_DST = ".config/waybar/style.css"


class ModeTestBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = pathlib.Path(self._tmp.name)
        self.home = base / "home"
        self.home.mkdir()
        self.state_home = base / "state"
        self.data_home = base / "data"
        self.bin = base / "bin"
        self.bin.mkdir()
        self.env = {
            **os.environ,
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.home / ".config"),
            "XDG_STATE_HOME": str(self.state_home),
            "XDG_DATA_HOME": str(self.data_home),
            "REDEMOINHO_ROOT": str(ROOT),
            "PATH": str(self.bin),  # sem swaymsg/pkill/notify-send de verdade
            "SWAYSOCK": "",
        }
        self.state_dir = self.state_home / "redemoinho"
        self.mode_file = self.state_dir / "mode"
        self.links_file = self.state_dir / "links.json"
        self.mono_store = self.data_home / "redemoinho/mono"

    def run_mode(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            capture_output=True, text=True, env=self.env,
        )

    def make_symlink(self, dst_rel: str, repo_rel: str) -> pathlib.Path:
        dst = self.home / dst_rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.symlink_to(ROOT / repo_rel)
        return dst

    def read_links(self) -> dict:
        return json.loads(self.links_file.read_text(encoding="utf-8"))


@unittest.skipUnless(
    DIST.is_dir(),
    "brand/dist não existe; rode `python3 brand/make_theme.py` antes deste teste",
)
class ModeTests(ModeTestBase):
    def test_is_executable(self):
        self.assertTrue(os.access(SCRIPT, os.X_OK), SCRIPT)

    def test_help(self):
        result = self.run_mode("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("redemoinho-mode", result.stdout)
        self.assertIn("toggle", result.stdout)
        self.assertIn("--dry-run", result.stdout)

    def test_status_defaults_to_color_and_does_not_write(self):
        result = self.run_mode("status")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "color")
        self.assertFalse(self.state_dir.exists())

    def test_mono_swaps_symlink_without_touching_repo(self):
        dst = self.make_symlink(SWAY_DST, SWAY_REPO)
        repo_file = ROOT / SWAY_REPO
        original = repo_file.read_bytes()
        original_link = os.readlink(dst)

        result = self.run_mode("mono", "--no-reload")
        self.assertEqual(result.returncode, 0, result.stderr)

        self.assertTrue(dst.is_symlink())
        target = pathlib.Path(os.readlink(dst))
        self.assertEqual(target, self.mono_store / SWAY_REL)
        self.assertEqual(target.read_bytes(),
                         (DIST / "mono" / SWAY_REL).read_bytes())
        self.assertEqual(repo_file.read_bytes(), original, "o repo foi alterado")
        self.assertEqual(self.mode_file.read_text(encoding="utf-8").strip(), "mono")
        self.assertEqual(self.read_links()[SWAY_REL],
                         {"kind": "symlink", "target": original_link})

        # Rodar de novo não pode reescrever o backup/alvo original.
        links_before = self.links_file.read_bytes()
        result = self.run_mode("mono", "--no-reload")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.links_file.read_bytes(), links_before)
        self.assertEqual(os.readlink(dst), str(self.mono_store / SWAY_REL))
        self.assertEqual(repo_file.read_bytes(), original)

    def test_color_restores_original_symlink(self):
        dst = self.make_symlink(SWAY_DST, SWAY_REPO)
        original_link = os.readlink(dst)
        self.assertEqual(self.run_mode("mono", "--no-reload").returncode, 0)

        result = self.run_mode("color", "--no-reload")
        self.assertEqual(result.returncode, 0, result.stderr)

        self.assertTrue(dst.is_symlink())
        self.assertEqual(os.readlink(dst), original_link)
        self.assertEqual(self.mode_file.read_text(encoding="utf-8").strip(), "color")
        self.assertEqual(self.read_links(), {})

    def test_regular_file_gets_backup_and_is_restored(self):
        dst = self.home / WAYBAR_DST
        dst.parent.mkdir(parents=True, exist_ok=True)
        original = b"conteudo colorido original\n"
        dst.write_bytes(original)

        result = self.run_mode("mono", "--no-reload")
        self.assertEqual(result.returncode, 0, result.stderr)

        self.assertFalse(dst.is_symlink())
        self.assertEqual(dst.read_bytes(), (DIST / "mono" / WAYBAR_REL).read_bytes())
        backup = self.state_dir / "backup" / WAYBAR_REL
        self.assertTrue(backup.is_file())
        self.assertEqual(backup.read_bytes(), original)
        self.assertEqual(self.read_links()[WAYBAR_REL],
                         {"kind": "file", "backup": WAYBAR_REL})

        result = self.run_mode("color", "--no-reload")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(dst.read_bytes(), original)
        self.assertFalse(backup.exists())

    def test_dry_run_writes_nothing(self):
        dst = self.make_symlink(SWAY_DST, SWAY_REPO)
        repo_file = ROOT / SWAY_REPO
        original = repo_file.read_bytes()
        original_link = os.readlink(dst)

        result = self.run_mode("mono", "--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("symlink mono", result.stdout)

        self.assertTrue(dst.is_symlink())
        self.assertEqual(os.readlink(dst), original_link)
        self.assertEqual(repo_file.read_bytes(), original)
        self.assertFalse(self.state_dir.exists())
        self.assertFalse(self.mono_store.exists())

    def test_toggle_alternates(self):
        dst = self.make_symlink(SWAY_DST, SWAY_REPO)
        original_link = os.readlink(dst)

        result = self.run_mode("toggle", "--no-reload")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.mode_file.read_text(encoding="utf-8").strip(), "mono")
        self.assertNotEqual(os.readlink(dst), original_link)

        result = self.run_mode("toggle", "--no-reload")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.mode_file.read_text(encoding="utf-8").strip(), "color")
        self.assertEqual(os.readlink(dst), original_link)

    def test_color_first_run_does_not_write_through_repo_symlink(self):
        dst = self.make_symlink(SWAY_DST, SWAY_REPO)
        repo_file = ROOT / SWAY_REPO
        original = repo_file.read_bytes()
        original_link = os.readlink(dst)

        result = self.run_mode("color", "--no-reload")
        self.assertEqual(result.returncode, 0, result.stderr)

        self.assertTrue(dst.is_symlink())
        self.assertEqual(os.readlink(dst), original_link)
        self.assertEqual(repo_file.read_bytes(), original)

    def test_color_recovers_mono_symlink_without_links_file(self):
        dst = self.make_symlink(SWAY_DST, SWAY_REPO)
        self.assertEqual(self.run_mode("mono", "--no-reload").returncode, 0)
        self.links_file.unlink()

        result = self.run_mode("color", "--no-reload")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(dst.is_symlink())
        self.assertEqual(dst.read_bytes(), (DIST / SWAY_REL).read_bytes())

    def test_mono_gtk_keeps_the_libadwaita_colors(self):
        """O P&B cobre o gtk.css novo (cores nomeadas + popover.menu) e fica cinza."""
        for rel in ("mono/gtk-3.0/gtk.css", "mono/gtk-4.0/gtk.css"):
            path = DIST / rel
            self.assertTrue(path.is_file(), f"rode make_theme.py: {path}")
            text = path.read_text(encoding="utf-8")
            for name in ("window_bg_color", "popover_bg_color",
                         "dialog_bg_color", "accent_bg_color"):
                self.assertIn(f"@define-color {name} ", text)
            self.assertIn("popover.menu", text)
            if "gtk-4.0" in rel:
                self.assertIn("modelbutton", text)
            for color in re.findall(r"#[0-9a-f]{6}", text):
                red, green, blue = (int(color[i:i + 2], 16) for i in (1, 3, 5))
                self.assertEqual((red, green, blue), (red, red, red), color)

    def test_firefox_profile_files_are_backed_up_and_restored(self):
        profile = self.home / ".mozilla/firefox/abc.default"
        (profile / "chrome").mkdir(parents=True)
        ini = self.home / ".mozilla/firefox/profiles.ini"
        ini.write_text(
            "[Profile0]\nName=default\nIsRelative=1\nPath=abc.default\nDefault=1\n",
            encoding="utf-8",
        )
        originals = {
            profile / "chrome/userChrome.css": b"chrome colorido\n",
            profile / "chrome/userContent.css": b"content colorido\n",
            profile / "user.js": b"// user.js colorido\n",
        }
        for path, data in originals.items():
            path.write_bytes(data)

        result = self.run_mode("mono", "--no-reload")
        self.assertEqual(result.returncode, 0, result.stderr)
        for name, path in (
            ("firefox/userChrome.css", profile / "chrome/userChrome.css"),
            ("firefox/userContent.css", profile / "chrome/userContent.css"),
            ("firefox/user.js", profile / "user.js"),
        ):
            self.assertEqual(path.read_bytes(), (DIST / "mono" / name).read_bytes(), name)
            self.assertTrue((self.state_dir / "backup" / name).is_file(), name)

        result = self.run_mode("color", "--no-reload")
        self.assertEqual(result.returncode, 0, result.stderr)
        for path, data in originals.items():
            self.assertEqual(path.read_bytes(), data, path)

    def test_firefox_profile_under_xdg_config_is_found(self):
        # Firefox 161 usa $XDG_CONFIG_HOME/mozilla/firefox, não ~/.mozilla.
        base = self.home / ".config/mozilla/firefox"
        profile = base / "xyz.default-release"
        (profile / "chrome").mkdir(parents=True)
        (base / "profiles.ini").write_text(
            "[Profile0]\nName=default-release\nIsRelative=1\nPath=xyz.default-release\n"
            "[Install4F96D1932A9F858E]\nDefault=xyz.default-release\nLocked=1\n",
            encoding="utf-8",
        )
        originals = {
            profile / "chrome/userChrome.css": b"chrome colorido\n",
            profile / "chrome/userContent.css": b"content colorido\n",
            profile / "user.js": b"// user.js colorido\n",
        }
        for path, data in originals.items():
            path.write_bytes(data)

        result = self.run_mode("mono", "--no-reload")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((profile / "chrome/userChrome.css").read_bytes(),
                         (DIST / "mono/firefox/userChrome.css").read_bytes())

        result = self.run_mode("color", "--no-reload")
        self.assertEqual(result.returncode, 0, result.stderr)
        for path, data in originals.items():
            self.assertEqual(path.read_bytes(), data, path)


if __name__ == "__main__":
    unittest.main()
