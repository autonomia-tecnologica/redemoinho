"""Testes do make_icons.py. Rodar: python3 -m unittest discover -s brand/apps/tests -t brand (na raiz do repo)."""
from __future__ import annotations

import math
import pathlib
import shutil
import struct
import sys
import tempfile
import unittest
import zlib
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import make_icons as mi  # noqa: E402

try:
    from PIL import Image  # só para medir pixels; sem Pillow o teste de zona segura é pulado
except ImportError:  # pragma: no cover
    Image = None


SOURCE = mi.DEFAULT_SOURCE


class SourceTests(unittest.TestCase):
    def test_repo_source_passes_checks(self):
        mi.check_source(SOURCE.read_text(encoding="utf-8"))

    def test_rejects_text(self):
        with self.assertRaises(ValueError):
            mi.check_source('<svg viewBox="0 0 108 108"><rect width="108" height="108" fill="#10304b"/><text>x</text></svg>')

    def test_rejects_filter_and_image(self):
        for token in ("<filter", "<image"):
            with self.subTest(token=token):
                text = f'<svg viewBox="0 0 108 108"><rect width="108" height="108" fill="#10304b"/>{token}/></svg>'
                with self.assertRaises(ValueError):
                    mi.check_source(text)

    def test_rejects_missing_viewbox(self):
        with self.assertRaises(ValueError):
            mi.check_source('<svg><rect width="108" height="108" fill="#10304b"/></svg>')

    def test_rejects_two_background_rects(self):
        text = '<svg viewBox="0 0 108 108"><rect fill="#10304b"/><rect fill="#e6f3fa"/></svg>'
        with self.assertRaises(ValueError):
            mi.check_source(text)

    def test_background_color_is_navy(self):
        self.assertEqual(mi.background_color(SOURCE.read_text(encoding="utf-8")), "#10304b")


class SplitTests(unittest.TestCase):
    def setUp(self):
        self.text = SOURCE.read_text(encoding="utf-8")

    def test_background_has_no_strokes(self):
        bg = mi.background_svg(self.text)
        self.assertIn("<rect", bg)
        self.assertNotIn("<path", bg)

    def test_foreground_has_no_background(self):
        fg = mi.foreground_svg(self.text)
        self.assertNotIn("<rect", fg)
        self.assertEqual(fg.count("<path"), 2)


class RenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if shutil.which("rsvg-convert") is None:
            raise unittest.SkipTest("rsvg-convert ausente")

    def test_png_sizes(self):
        text = SOURCE.read_text(encoding="utf-8")
        for width in (16, 32, 48, 180, 192, 512):
            with self.subTest(width=width):
                self.assertEqual(mi.png_size(mi.rasterize(text, width)), (width, width))

    def test_require_rsvg_exits_when_missing(self):
        with mock.patch.object(mi.shutil, "which", return_value=None):
            with self.assertRaises(SystemExit):
                mi.require_rsvg()

    def test_ico_header_lists_each_size(self):
        pngs = {s: mi.rasterize(SOURCE.read_text(encoding="utf-8"), s) for s in mi.ICO_SIZES}
        data = mi.ico_bytes(pngs)
        reserved, kind, count = struct.unpack("<HHH", data[:6])
        self.assertEqual((reserved, kind, count), (0, 1, 3))
        sizes = [data[6 + 16 * i] for i in range(count)]
        self.assertEqual(sizes, list(mi.ICO_SIZES))


class BuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if shutil.which("rsvg-convert") is None:
            raise unittest.SkipTest("rsvg-convert ausente")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = pathlib.Path(cls.tmp.name) / "dist"
        cls.files = mi.build(cls.out, SOURCE)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_expected_files(self):
        names = {p.relative_to(self.out).as_posix() for p in self.files}
        expected = {f"redemoinho-{s}.png" for s in mi.SIZES} | {
            "favicon-32.png", "favicon.ico", "preview-masks.png",
            "adaptive-background.png", "adaptive-foreground.png", "adaptive-monochrome.png",
            "adaptive-background.svg", "adaptive-foreground.svg", "adaptive-monochrome.svg",
            "waybar/redemoinho.png",
        }
        self.assertEqual(names, expected)

    def test_waybar_logo_is_64_rgba_transparent(self):
        data = (self.out / "waybar/redemoinho.png").read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        width, height = struct.unpack(">II", data[16:24])
        self.assertEqual((width, height), (mi.WAYBAR_PX, mi.WAYBAR_PX))
        self.assertEqual(data[24], 8, "profundidade de 8 bits")
        self.assertEqual(data[25], 6, "color type 6 = RGBA")

        # Descomprime o IDAT e lê o canto superior esquerdo (primeiro pixel da
        # primeira linha): qualquer filtro PNG vale, pois à esquerda e acima só há zero.
        idat = b""
        pos = 8
        while pos < len(data):
            length, kind = struct.unpack(">I4s", data[pos:pos + 8])
            if kind == b"IDAT":
                idat += data[pos + 8:pos + 8 + length]
            pos += 12 + length
        raw = zlib.decompress(idat)
        self.assertEqual(raw[4], 0, "canto superior esquerdo precisa ser transparente")

    def test_adaptive_layers_are_432(self):
        for name in ("adaptive-background", "adaptive-foreground", "adaptive-monochrome"):
            with self.subTest(name=name):
                data = (self.out / f"{name}.png").read_bytes()
                self.assertEqual(mi.png_size(data), (mi.ADAPTIVE_PX, mi.ADAPTIVE_PX))

    def test_preview_is_png(self):
        data = (self.out / "preview-masks.png").read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")

    def test_build_refuses_bad_source(self):
        bad = pathlib.Path(self.tmp.name) / "bad.svg"
        bad.write_text('<svg viewBox="0 0 108 108"><rect fill="#10304b"/><text>x</text></svg>', encoding="utf-8")
        with self.assertRaises(ValueError):
            mi.build(pathlib.Path(self.tmp.name) / "x", bad)

    @unittest.skipIf(Image is None, "Pillow ausente: sem medida de pixel")
    def test_foreground_stays_in_safe_zone(self):
        # Todo pixel de traço no fundo transparente cai dentro do círculo da zona segura (raio 33).
        fg = self.out / "adaptive-foreground.png"
        img = Image.open(fg).convert("RGBA").resize((108, 108), Image.LANCZOS)
        worst = 0.0
        for y in range(108):
            for x in range(108):
                if img.getpixel((x, y))[3] > 0:
                    worst = max(worst, math.hypot(x + 0.5 - 54, y + 0.5 - 54))
        self.assertLessEqual(worst, mi.SAFE_RADIUS, f"traço chega a {worst:.1f} do centro")


if __name__ == "__main__":
    unittest.main()
