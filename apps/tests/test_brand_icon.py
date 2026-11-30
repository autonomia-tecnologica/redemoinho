"""Testes do rasterizador da marca e do fundo do tema usados por apps.apk e alertas.apk (sem Android SDK).

Rodar da raiz da worktree (pasta `redemoinho/`): python3 -m unittest apps/tests/test_brand_icon.py
"""

from __future__ import annotations

import json
import math
import pathlib
import shutil
import sys
import unittest
import xml.etree.ElementTree as ET

HERE = pathlib.Path(__file__).resolve().parent
APPS = HERE.parent
sys.path.insert(0, str(APPS))

import brand_icon  # noqa: E402

NAVY = (0x10, 0x30, 0x4B)
MOON = (0xE6, 0xF3, 0xFA)
SIZE = 72  # pequeno: o ícone real sai em 432
SAFE_RADIUS = 33  # brand/README.md: zona segura de 66/108 (diâmetro)


@unittest.skipIf(shutil.which("rsvg-convert") is None, "rsvg-convert ausente")
class BrandForegroundTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = brand_icon.brand_foreground(SIZE)

    def test_size_and_mode(self):
        self.assertEqual(self.image.size, (SIZE, SIZE))
        self.assertEqual(self.image.mode, "RGBA")

    def test_background_is_transparent_and_navy_composite(self):
        # O rect de fundo sai do SVG: o canto é transparente e o fundo do ícone é o navy do
        # ic_launcher.xml, não um desenho.
        self.assertEqual(self.image.getpixel((0, 0))[3], 0)
        from PIL import Image

        fundo = Image.new("RGBA", self.image.size, NAVY + (255,))
        composto = Image.alpha_composite(fundo, self.image)
        self.assertEqual(composto.getpixel((0, 0)), NAVY + (255,))

    def test_stroke_is_moon(self):
        px = self.image.load()
        full = 0
        for y in range(SIZE):
            for x in range(SIZE):
                r, g, b, a = px[x, y]
                if a == 255:
                    full += 1
                    self.assertLessEqual(max(abs(r - MOON[0]), abs(g - MOON[1]), abs(b - MOON[2])), 3,
                                         f"pixel opaco fora do traço moon em {(x, y)}")
        self.assertGreater(full, 200, "traço moon ausente ou fino demais")

    def test_drawing_stays_inside_safe_zone(self):
        px = self.image.load()
        limite = SAFE_RADIUS * SIZE / 108 + 0.5  # folga de meio pixel para o antisserrilhado
        fora = []
        for y in range(SIZE):
            for x in range(SIZE):
                if px[x, y][3] > 0:
                    d = math.hypot(x + 0.5 - SIZE / 2, y + 0.5 - SIZE / 2)
                    if d > limite:
                        fora.append((x, y, round(d, 2)))
        self.assertEqual(fora, [], f"desenho fora da zona segura (raio {SAFE_RADIUS}/108): {fora[:5]}")


class IconConfigTests(unittest.TestCase):
    def test_both_apps_use_the_brand_navy(self):
        # Mesma cor de fundo do ícone adaptativo nos dois APKs (alertas já era #10304b).
        for nome in ("apps", "alertas"):
            with self.subTest(app=nome):
                cfg = json.loads((APPS / nome / "config.json").read_text(encoding="utf-8"))
                self.assertEqual(cfg["icon_color"].lower(), "#10304b")


class AndroidThemeColorsTests(unittest.TestCase):
    """O fundo da janela (AppTheme) é cópia do tokens.json, como o Theme.java e o app.css."""

    RES = APPS / "apps" / "android" / "res"

    @staticmethod
    def _window_bg(path: pathlib.Path) -> str:
        root = ET.parse(path).getroot()
        el = root.find("color[@name='window_bg']")
        if el is None or el.text is None:
            raise AssertionError(f"{path}: falta <color name=\"window_bg\">")
        return el.text.strip().lower()

    def test_window_bg_matches_tokens(self):
        tokens = json.loads((APPS.parent / "brand" / "tokens.json").read_text(encoding="utf-8"))
        android = tokens["platform"]["android"]
        for qualifier, key in (("values", "light"), ("values-night", "dark")):
            with self.subTest(qualifier=qualifier):
                self.assertEqual(
                    self._window_bg(self.RES / qualifier / "colors.xml"),
                    android[key]["bg"].lower(),
                    f"window_bg de {qualifier} difere de platform.android.{key}.bg",
                )


if __name__ == "__main__":
    unittest.main()
