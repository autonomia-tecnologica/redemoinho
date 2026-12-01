"""Contrato dos tokens e dos arquivos gerados pelo `make_theme.py`.

A geração inteira é coberta em módulos por responsabilidade: este arquivo
guarda o contrato dos tokens, a lista de arquivos esperados e o modo `--check`;
`test_theme_surfaces.py` cobre as superfícies de terminal e desktop;
`test_theme_agents.py` cobre os temas dos agentes; `test_theme_assets.py` cobre
lançador, web, Android, papel de parede e prévia.

Rodar: python3 -m unittest discover -s brand/tests -p 'test_*.py'
"""
from __future__ import annotations

import contextlib
import io
import pathlib
import shutil
import tempfile
import unittest

from theme_support import TOKENS, TEXT_SUFFIXES, BuildCase, mt, text_of


EXPECTED = {
    "sway/redemoinho-colors.conf",
    "sway/redemoinho-bar-colors.snippet",
    "waybar/style.css",
    "ghostty/redemoinho",
    "gtk-3.0/gtk.css",
    "gtk-3.0/settings.ini",
    "gtk-4.0/gtk.css",
    "gtk-4.0/settings.ini",
    "kde/Redemoinho.colors",
    "qt6ct/redemoinho.conf",
    "qt6ct/qt6ct.conf",
    "vlc/redemoinho.conf",
    "firefox/userChrome.css",
    "firefox/userContent.css",
    "firefox/user.js",
    "rofi/redemoinho.rasi",
    "nwg-menu/menu-start.css",
    "wofi/style.css",
    "yazi/theme.toml",
    "dunst/dunstrc",
    "herdr/redemoinho.toml",
    "opencode/redemoinho.json",
    "claude/redemoinho.json",
    "web/tokens.css",
    "android/values/colors.xml",
    "android/Luna.java",
    "preview.html",
    "wallpapers/redemoinho-1080x2400.svg",
    "wallpapers/redemoinho-1080x2340.svg",
}

EXPECTED_MONO = {
    "mono/sway/redemoinho-colors.conf",
    "mono/waybar/style.css",
    "mono/rofi/redemoinho.rasi",
    "mono/nwg-menu/menu-start.css",
    "mono/ghostty/redemoinho",
    "mono/gtk-3.0/gtk.css",
    "mono/gtk-4.0/gtk.css",
    "mono/kde/Redemoinho.colors",
    "mono/firefox/userChrome.css",
    "mono/firefox/userContent.css",
    "mono/firefox/user.js",
    "mono/yazi/theme.toml",
}


class TokensV2Tests(unittest.TestCase):
    def test_required_sections(self):
        self.assertEqual(TOKENS["version"], 2)
        for key in ("ramps", "motion", "terminal", "platform", "wallpaper"):
            self.assertIn(key, TOKENS)
        for ramp in ("navy", "steel", "moon", "blue", "glow", "teal"):
            self.assertIn(ramp, TOKENS["ramps"])
        for platform in ("sway", "gtk", "kde", "firefox", "launcher", "android"):
            self.assertIn(platform, TOKENS["platform"])

    def test_type_family_and_motion(self):
        self.assertIn("Hack Nerd Font Mono", TOKENS["type"]["family"])
        self.assertIn("Hack Nerd Font Mono", TOKENS["type"]["mono"])
        self.assertIn("Noto Sans Mono", TOKENS["type"]["family"])
        self.assertEqual(TOKENS["type"]["family"], TOKENS["type"]["mono"])
        self.assertEqual(TOKENS["motion"]["fast"], 120)
        self.assertEqual(TOKENS["motion"]["base"], 180)
        self.assertEqual(TOKENS["motion"]["slow"], 240)
        self.assertEqual(TOKENS["motion"]["easing"], "cubic-bezier(.2,.8,.2,1)")

    def test_type_linux_is_mono_and_android_is_google_sans(self):
        typo = TOKENS["type"]
        linux, android = typo["linux"], typo["android"]
        self.assertEqual(linux["kind"], "monospaced")
        self.assertEqual(linux["family"], typo["family"])
        self.assertEqual(linux["family"], typo["mono"])
        self.assertIn("Hack Nerd Font Mono", linux["family"])
        self.assertEqual(android["kind"], "sans-serif")
        self.assertEqual(android["family"], "Google Sans")
        self.assertEqual(android["fallback"], ["Roboto", "sans-serif"])
        self.assertNotEqual(linux["family"], android["family"])

    def test_terminal_has_sixteen_ansi_colors(self):
        self.assertEqual(len(TOKENS["terminal"]["ansi"]), 16)
        for color in TOKENS["terminal"]["ansi"]:
            self.assertRegex(color, r"^#[0-9a-f]{6}$")

    def test_ramps_match_design_values(self):
        self.assertEqual(TOKENS["ramps"]["navy"]["700"], "#10304b")
        self.assertEqual(TOKENS["ramps"]["navy"]["900"], "#061b31")
        self.assertEqual(TOKENS["ramps"]["moon"]["200"], "#e6f3fa")
        self.assertEqual(TOKENS["ramps"]["steel"]["400"], "#5b7c93")
        self.assertEqual(TOKENS["ramps"]["blue"]["600"], "#1d5f8a")
        self.assertEqual(TOKENS["ramps"]["glow"]["300"], "#8fd0f0")
        self.assertEqual(TOKENS["ramps"]["teal"]["600"], "#18646a")

    def test_wallpaper_variants(self):
        variants = TOKENS["wallpaper"]["variants"]
        self.assertEqual(
            [(v["width"], v["height"]) for v in variants],
            [(1080, 2400), (1080, 2340)],
        )
        self.assertEqual(
            [v["name"] for v in variants],
            ["redemoinho-1080x2400", "redemoinho-1080x2340"],
        )
        self.assertEqual(TOKENS["wallpaper"]["background"], "#061b31")
        self.assertGreaterEqual(TOKENS["wallpaper"]["strokeOpacity"], 0.06)
        self.assertLessEqual(TOKENS["wallpaper"]["strokeOpacity"], 0.10)


class BuildTests(BuildCase):
    def test_expected_files_exist(self):
        names = {path.relative_to(self.out).as_posix() for path in self.files}
        expected = set(EXPECTED) | set(EXPECTED_MONO)
        if shutil.which("rsvg-convert") is not None:
            expected |= {
                f"wallpapers/{variant['name']}.png"
                for variant in TOKENS["wallpaper"]["variants"]
            }
        self.assertEqual(names, expected)
        for rel in expected:
            with self.subTest(rel=rel):
                self.assertTrue((self.out / rel).exists())

    def test_mono_has_no_wallpaper(self):
        names = {path.relative_to(self.out).as_posix() for path in self.files}
        self.assertFalse({name for name in names if name.startswith("mono/wallpapers/")})

    def test_text_files_have_no_placeholders(self):
        for path in self.files:
            if path.suffix not in TEXT_SUFFIXES:
                continue
            text = text_of(path)
            with self.subTest(path=path.name):
                for marker in ("{{", "TODO", "None"):
                    self.assertNotIn(marker, text)

    def test_every_text_file_says_it_is_generated(self):
        for path in self.files:
            if path.suffix not in TEXT_SUFFIXES:
                continue
            text = text_of(path)
            with self.subTest(path=path.name):
                self.assertIn("brand/make_theme.py", text)
                self.assertIn("não editar à mão", text)

    def test_css_comments_are_closed(self):
        for path in self.files:
            if path.suffix not in (".css", ".rasi", ".html"):
                continue
            text = text_of(path)
            with self.subTest(path=path.name):
                self.assertEqual(text.count("/*"), text.count("*/"))

    def test_no_light_variant_is_generated(self):
        names = {path.relative_to(self.out).as_posix() for path in self.files}
        lightish = {name for name in names
                    if "light" in name.lower() or name.endswith("-light.css")}
        self.assertEqual(lightish, set())
        # O modo claro também não vaza no conteúdo dos textos gerados.
        for path in self.files:
            if path.suffix not in TEXT_SUFFIXES:
                continue
            text = text_of(path)
            with self.subTest(path=path.name):
                self.assertNotIn("prefers-color-scheme: light", text)
                self.assertNotIn("RedemoinhoLight", text)

    def test_single_mono_font_reaches_every_surface(self):
        stack = TOKENS["type"]["family"]
        self.assertIn("Hack Nerd Font Mono", stack)
        # GTK: o CSS emite a stack inteira, sem um nome só.
        for rel in ("gtk-3.0/gtk.css", "gtk-4.0/gtk.css"):
            with self.subTest(rel=rel):
                self.assertIn(f"font-family: {stack};", self.read(rel))
        # Ghostty: um nome por linha, sem o genérico.
        ghostty = self.read("ghostty/redemoinho")
        self.assertIn("font-family = Hack Nerd Font Mono", ghostty)
        self.assertIn("font-family = Noto Sans Mono", ghostty)
        # Web: a stack inteira nas duas variáveis.
        web = self.read("web/tokens.css")
        self.assertIn(f"--luna-font-ui: {stack};", web)
        self.assertIn(f"--luna-font-mono: {stack};", web)


class CheckTests(unittest.TestCase):
    def test_check_passes_then_detects_change_and_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "dist"
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(mt.main(["--out", str(out)]), 0)

            desktop = {
                "redemoinho-3840x2160.png": b"\x89PNG\r\n\x1a\ndesktop-4k-de-outra-frente",
                "redemoinho-1920x1080.png": b"\x89PNG\r\n\x1a\ndesktop-fhd-de-outra-frente",
            }
            (out / "wallpapers").mkdir(parents=True, exist_ok=True)
            for name, data in desktop.items():
                (out / "wallpapers" / name).write_bytes(data)

            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(mt.main(["--out", str(out), "--check"]), 0)
            for name, data in desktop.items():
                with self.subTest(name=name):
                    self.assertEqual((out / "wallpapers" / name).read_bytes(), data)

            target = out / "ghostty/redemoinho"
            original = target.read_text(encoding="utf-8")
            target.write_text(original + "# alterado\n", encoding="utf-8")
            errors = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
                self.assertEqual(mt.main(["--out", str(out), "--check"]), 1)
            self.assertIn("difere: ghostty/redemoinho", errors.getvalue())

            target.write_text(original, encoding="utf-8")
            (out / "android/values/colors.xml").unlink()
            errors = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
                self.assertEqual(mt.main(["--out", str(out), "--check"]), 1)
            self.assertIn("falta: android/values/colors.xml", errors.getvalue())

    def test_check_covers_the_mono_variant(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "dist"
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(mt.main(["--out", str(out)]), 0)

            target = out / "mono/ghostty/redemoinho"
            original = target.read_text(encoding="utf-8")
            target.write_text(original + "# alterado\n", encoding="utf-8")
            errors = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
                self.assertEqual(mt.main(["--out", str(out), "--check"]), 1)
            self.assertIn("difere: mono/ghostty/redemoinho", errors.getvalue())

            target.write_text(original, encoding="utf-8")
            (out / "mono/yazi/theme.toml").unlink()
            errors = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
                self.assertEqual(mt.main(["--out", str(out), "--check"]), 1)
            self.assertIn("falta: mono/yazi/theme.toml", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
