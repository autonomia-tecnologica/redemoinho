"""Contract of the Autonomia Tecnologica application art.

Rodar: python3 -m unittest discover -s tests/brand/identity -p 'test_*.py'
"""
from __future__ import annotations

import contextlib
import io
import pathlib
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CODE = ROOT / "apps" / "brand-generator"
AUT = CODE / "identity" / "autonomia"
SVG = "{http://www.w3.org/2000/svg}"

sys.path.insert(0, str(AUT))
sys.path.insert(0, str(CODE))

import applications  # noqa: E402
import make_applications  # noqa: E402
from lib.svg_raster import png_rgba, png_size, rasterize  # noqa: E402

PURPLE = (124, 58, 237, 255)
HAVE_RSVG = shutil.which("rsvg-convert") is not None


def svg_root(text: str) -> ET.Element:
    return ET.fromstring(text)


class AvatarSvgTests(unittest.TestCase):
    def test_square_avatar_is_a_full_purple_square_with_the_white_ribbon(self):
        root = svg_root(applications.square_avatar_svg(512))
        self.assertEqual(root.get("viewBox"), "0 0 512 512")
        self.assertIsNotNone(root.find(f"{SVG}title"))
        self.assertEqual(len(root.findall(f"{SVG}rect")), 1)
        self.assertEqual(root.find(f"{SVG}rect").get("fill"), applications.PURPLE)
        white = [p for p in root.iter(SVG + "path") if p.get("fill") == "#FFFFFF"]
        self.assertEqual(len(white), 3)

    def test_square_avatar_has_no_forbidden_svg_feature(self):
        text = applications.square_avatar_svg(1024)
        for token in ("<text", "<image", "<filter", "<script", "<style",
                      "href", "url(#", "linearGradient"):
            self.assertNotIn(token, text)


class SubstackWordmarkTests(unittest.TestCase):
    def test_wordmark_is_transparent_and_flat(self):
        root = svg_root(applications.substack_wordmark_svg())
        self.assertEqual(root.get("viewBox"), "0 0 1344 256")
        self.assertEqual(root.findall(f"{SVG}rect"), [])
        circle = next(root.iter(SVG + "circle"), None)
        self.assertIsNotNone(circle)
        self.assertEqual(circle.get("fill"), applications.PURPLE)
        white = [p for p in root.iter(SVG + "path") if p.get("fill") == "#FFFFFF"]
        self.assertEqual(len(white), 3 + 23)


class OutputFilesTests(unittest.TestCase):
    def test_output_set_and_sizes(self):
        expected = {
            "github/avatar-512.png": (512, 512),
            "github/avatar-1024.png": (1024, 1024),
            "youtube/avatar-800.png": (800, 800),
            "substack/wordmark-1344x256.png": (1344, 256),
        }
        got = {name: (width, height) for name, (width, height, _) in applications.files().items()}
        self.assertEqual(got, expected)


@unittest.skipUnless(HAVE_RSVG, "rsvg-convert não encontrado")
class RasterTests(unittest.TestCase):
    def test_avatar_is_opaque_and_the_optical_margin_is_even(self):
        data = rasterize(applications.square_avatar_svg(512), 512)
        self.assertEqual(png_size(data), (512, 512))
        width, height, rgba = png_rgba(data)
        self.assertEqual(rgba[0:4], bytearray(PURPLE))
        ys = [
            y
            for y in range(height)
            for x in range(width)
            if rgba[(y * width + x) * 4:(y * width + x) * 4 + 3] >= bytearray(b"\xf0\xf0\xf0")
        ]
        # 450/512 symbol, 16/512 optical shift: the white bbox sits lower than centre.
        self.assertEqual(min(ys), 144)
        self.assertEqual(height - 1 - max(ys), 113)

    def test_wordmark_keeps_a_transparent_background(self):
        data = rasterize(applications.substack_wordmark_svg(), 1344)
        self.assertEqual(png_size(data), (1344, 256))
        width, height, rgba = png_rgba(data)
        self.assertEqual(rgba[3], 0)

    def test_build_is_deterministic_and_check_catches_a_stale_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp)
            make_applications.build(out)
            first = {path.name: path.read_bytes() for path in out.rglob("*.png")}
            make_applications.build(out)
            second = {path.name: path.read_bytes() for path in out.rglob("*.png")}
            self.assertEqual(first, second)
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(make_applications.check(out), 0)
            (out / "github" / "avatar-512.png").write_bytes(b"stale")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(make_applications.check(out), 1)


if __name__ == "__main__":
    unittest.main()
