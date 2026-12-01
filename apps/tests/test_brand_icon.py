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

HERE = pathlib.Path(__file__).resolve().parent
APPS = HERE.parent
REPO = APPS.parent
BRAND = REPO / "brand"
sys.path.insert(0, str(APPS))
sys.path.insert(0, str(BRAND))

import brand_icon  # noqa: E402
import iconpack_vector  # noqa: E402
import make_services  # noqa: E402

NAVY = (0x10, 0x30, 0x4B)
MOON = (0xE6, 0xF3, 0xFA)
SIZE = 72  # pequeno: o ícone real sai em 432
BBOX_SIZE = 432  # mede a bbox com precisão de 1/108
SAFE_RADIUS = 33  # brand/README.md: zona segura de 66/108 (diâmetro)
VISIBLE = iconpack_vector.VISIBLE  # janela visível do adaptativo: 72 de 108
VISIBLE_FRACTION = VISIBLE / iconpack_vector.VIEWPORT

BRAND_SVGS = {
    "símbolo": BRAND / "redemoinho.svg",
    "sino": BRAND / "apps" / "alertas.svg",
}
ICON_SVG = {
    "apps": "brand/redemoinho.svg",
    "alertas": "brand/apps/alertas.svg",
    "painel": "brand/redemoinho.svg",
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


def alpha_bbox(image, threshold: int = 16) -> tuple[int, int, int, int]:
    """Caixa do alfa visível (ignora a franja de antisserrilhado abaixo de `threshold`)."""
    px = image.load()
    xs: list[int] = []
    ys: list[int] = []
    for y in range(image.height):
        for x in range(image.width):
            if px[x, y][3] > threshold:
                xs.append(x)
                ys.append(y)
    return min(xs), min(ys), max(xs), max(ys)


@unittest.skipIf(shutil.which("rsvg-convert") is None, "rsvg-convert ausente")
class OpticalSizeTests(unittest.TestCase):
    """O glifo ocupa no adaptativo a mesma fração da janela visível que ocupa no portal ()."""

    @classmethod
    def setUpClass(cls):
        cls.images = {
            nome: {
                "sem": brand_icon.brand_foreground(BBOX_SIZE, path),
                "com": brand_icon.brand_foreground(
                    BBOX_SIZE, path, scale=brand_icon.OPTICAL_SCALE
                ),
            }
            for nome, path in BRAND_SVGS.items()
        }

    @staticmethod
    def _width(image) -> int:
        left, _, right, _ = alpha_bbox(image)
        return right - left + 1

    def test_factor_is_the_same_as_the_android_iconpack(self):
        # A tela de apps e o pacote Kvaesitso não podem divergir no tamanho óptico.
        self.assertEqual(brand_icon.OPTICAL_SCALE, iconpack_vector.OPTICAL_SCALE)
        self.assertAlmostEqual(brand_icon.OPTICAL_SCALE, 72 / 108)

    def test_default_scale_is_the_unscaled_drawing(self):
        for nome, path in BRAND_SVGS.items():
            with self.subTest(svg=nome):
                self.assertEqual(
                    alpha_bbox(brand_icon.brand_foreground(BBOX_SIZE, path)),
                    alpha_bbox(brand_icon.brand_foreground(BBOX_SIZE, path, scale=1.0)),
                )

    def test_glyph_keeps_the_same_visible_proportion(self):
        # A janela visível é 72 de 108: a bbox encolhe por 72/108, mas a fração vista é a do tile.
        for nome, par in self.images.items():
            with self.subTest(svg=nome):
                sem = self._width(par["sem"]) / BBOX_SIZE
                com = self._width(par["com"]) / (BBOX_SIZE * VISIBLE_FRACTION)
                self.assertAlmostEqual(
                    com, sem, delta=0.01,
                    msg=f"{nome}: {com:.4f} da janela visível contra {sem:.4f} do tile",
                )

    def test_bell_is_about_49_percent_of_the_tile(self):
        # O sino ocupa ~49% da largura no portal; no adaptativo, ~49% da janela visível.
        for chave in ("sem", "com"):
            with self.subTest(medida=chave):
                largura = self._width(self.images["sino"][chave])
                fracao = largura / (BBOX_SIZE if chave == "sem" else BBOX_SIZE * VISIBLE_FRACTION)
                self.assertAlmostEqual(fracao, 0.49, delta=0.01)

    def test_scaled_drawing_uses_the_center_pivot_and_safe_zone(self):
        limite = SAFE_RADIUS * BBOX_SIZE / 108 + 0.5  # folga de meio pixel para o antisserrilhado

        def center(box):
            left, top, right, bottom = box
            return (left + right) / 2, (top + bottom) / 2

        for nome, par in self.images.items():
            with self.subTest(svg=nome):
                image = par["com"]
                # A escala é em torno de (54, 54): o centro da bbox obedece 54 + s·(c − 54).
                sem_x, sem_y = center(alpha_bbox(par["sem"]))
                com_x, com_y = center(alpha_bbox(image))
                meio = BBOX_SIZE / 2
                self.assertAlmostEqual(
                    com_x, meio + brand_icon.OPTICAL_SCALE * (sem_x - meio), delta=1.5
                )
                self.assertAlmostEqual(
                    com_y, meio + brand_icon.OPTICAL_SCALE * (sem_y - meio), delta=1.5
                )
                px = image.load()
                fora = []
                for y in range(BBOX_SIZE):
                    for x in range(BBOX_SIZE):
                        if px[x, y][3] > 0:
                            d = math.hypot(x + 0.5 - meio, y + 0.5 - meio)
                            if d > limite:
                                fora.append((x, y, round(d, 2)))
                self.assertEqual(fora, [], f"{nome}: fora da zona segura: {fora[:5]}")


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


if __name__ == "__main__":
    unittest.main()
