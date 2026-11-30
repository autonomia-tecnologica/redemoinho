"""Testes do rasterizador da marca e dos ícones usados por apps.apk e alertas.apk (sem Android SDK).

Os dois SVGs (o símbolo e o sino do alertas) passam pela mesma validação de grade do `brand/`:
viewBox 108, um `rect` de fundo navy, só navy e moon e o desenho inteiro dentro da zona segura.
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
REPO = APPS.parent
BRAND = REPO / "brand"
sys.path.insert(0, str(APPS))
sys.path.insert(0, str(BRAND))

import brand_icon  # noqa: E402
import make_services  # noqa: E402

NAVY = (0x10, 0x30, 0x4B)
MOON = (0xE6, 0xF3, 0xFA)
SIZE = 72  # pequeno: o ícone real sai em 432
SAFE_RADIUS = 33  # brand/README.md: zona segura de 66/108 (diâmetro)

BRAND_SVGS = {
    "símbolo": BRAND / "redemoinho.svg",
    "sino": BRAND / "apps" / "alertas.svg",
}
ICON_SVG = {
    "apps": "brand/redemoinho.svg",
    "alertas": "brand/apps/alertas.svg",
}


@unittest.skipIf(shutil.which("rsvg-convert") is None, "rsvg-convert ausente")
class BrandSvgGridTests(unittest.TestCase):
    """A validação do `brand/make_services.py`: grade, cores e zona segura dos dois SVGs."""

    def test_both_svgs_follow_the_brand_grid(self):
        for nome, path in BRAND_SVGS.items():
            with self.subTest(svg=nome):
                make_services.validate_file(path)


@unittest.skipIf(shutil.which("rsvg-convert") is None, "rsvg-convert ausente")
class BrandForegroundTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.images = {
            nome: brand_icon.brand_foreground(SIZE, path) for nome, path in BRAND_SVGS.items()
        }

    def test_size_and_mode(self):
        for nome, image in self.images.items():
            with self.subTest(svg=nome):
                self.assertEqual(image.size, (SIZE, SIZE))
                self.assertEqual(image.mode, "RGBA")

    def test_background_is_transparent_and_navy_composite(self):
        # O rect de fundo sai do SVG: o canto é transparente e o fundo do ícone é o navy do
        # ic_launcher.xml, não um desenho.
        from PIL import Image

        for nome, image in self.images.items():
            with self.subTest(svg=nome):
                self.assertEqual(image.getpixel((0, 0))[3], 0)
                fundo = Image.new("RGBA", image.size, NAVY + (255,))
                composto = Image.alpha_composite(fundo, image)
                self.assertEqual(composto.getpixel((0, 0)), NAVY + (255,))

    def test_stroke_is_moon(self):
        for nome, image in self.images.items():
            with self.subTest(svg=nome):
                px = image.load()
                full = 0
                for y in range(SIZE):
                    for x in range(SIZE):
                        r, g, b, a = px[x, y]
                        if a == 255:
                            full += 1
                            self.assertLessEqual(
                                max(abs(r - MOON[0]), abs(g - MOON[1]), abs(b - MOON[2])), 3,
                                f"{nome}: pixel opaco fora do traço moon em {(x, y)}",
                            )
                self.assertGreater(full, 200, f"{nome}: traço moon ausente ou fino demais")

    def test_drawing_stays_inside_safe_zone(self):
        for nome, image in self.images.items():
            with self.subTest(svg=nome):
                px = image.load()
                limite = SAFE_RADIUS * SIZE / 108 + 0.5  # folga de meio pixel para o antisserrilhado
                fora = []
                for y in range(SIZE):
                    for x in range(SIZE):
                        if px[x, y][3] > 0:
                            d = math.hypot(x + 0.5 - SIZE / 2, y + 0.5 - SIZE / 2)
                            if d > limite:
                                fora.append((x, y, round(d, 2)))
                self.assertEqual(
                    fora, [],
                    f"{nome}: desenho fora da zona segura (raio {SAFE_RADIUS}/108): {fora[:5]}",
                )


class IconConfigTests(unittest.TestCase):
    def _config(self, nome: str) -> dict:
        return json.loads((APPS / nome / "config.json").read_text(encoding="utf-8"))

    def test_both_apps_use_the_brand_navy(self):
        # Mesma cor de fundo do ícone adaptativo nos dois APKs.
        for nome in ("apps", "alertas"):
            with self.subTest(app=nome):
                self.assertEqual(self._config(nome)["icon_color"].lower(), "#10304b")

    def test_icon_svg_points_to_the_expected_brand_file(self):
        # O app de aplicações usa o símbolo; o alertas usa o sino ().
        for nome, esperado in ICON_SVG.items():
            with self.subTest(app=nome):
                cfg = self._config(nome)
                self.assertEqual(cfg["icon_svg"], esperado)
                self.assertTrue((REPO / cfg["icon_svg"]).is_file(), f"{nome}: {cfg['icon_svg']}")

    def test_alertas_account_stays_the_symbol(self):
        # A conta Redemoinho é a identidade (espiral); o app é o alerta (sino).
        self.assertEqual(self._config("alertas")["account_svg"], "brand/redemoinho.svg")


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
        tokens = json.loads((BRAND / "tokens.json").read_text(encoding="utf-8"))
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
