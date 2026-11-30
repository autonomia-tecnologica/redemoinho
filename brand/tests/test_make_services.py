"""Testes do make_services.py. Rodar: python3 -m unittest discover -s brand/tests -p 'test_make_services.py'."""
from __future__ import annotations

import pathlib
import shutil
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import make_services as ms  # noqa: E402


def svg(drawing: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 108 108" width="108" height="108">'
        "<title>Teste</title>"
        '<rect width="108" height="108" fill="#10304b"/>'
        f"{drawing}"
        "</svg>"
    )


class ValidationTests(unittest.TestCase):
    def test_all_services_pass(self):
        paths = ms.service_paths()
        self.assertEqual(len(paths), 17)
        for path in paths:
            with self.subTest(path=path.name):
                ms.validate_file(path)

    def test_symbol_passes(self):
        ms.validate_file(ms.SYMBOL)

    def test_refined_icons_pass(self):
        for stem in ms.REFINED:
            with self.subTest(stem=stem):
                ms.validate_file(ms.SERVICES / f"{stem}.svg")

    def test_rejects_wrong_viewbox(self):
        text = svg('<circle cx="54" cy="54" r="10" fill="#e6f3fa"/>').replace(
            'viewBox="0 0 108 108"', 'viewBox="0 0 512 512"'
        )
        with self.assertRaises(ValueError):
            ms.validate_text(text)

    def test_rejects_wrong_color(self):
        text = svg('<circle cx="54" cy="54" r="10" fill="#ff0000"/>')
        with self.assertRaises(ValueError):
            ms.validate_text(text)

    def test_rejects_wrong_color_on_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp, "cor.svg")
            path.write_text(svg('<circle cx="54" cy="54" r="10" fill="#ff0000"/>'), encoding="utf-8")
            with self.assertRaises(ValueError):
                ms.validate_file(path)

    def test_rejects_outside_safe_zone(self):
        # Um círculo opaco de raio 34 passa da zona segura de 33.
        text = svg('<circle cx="54" cy="54" r="34" fill="#e6f3fa"/>')
        with self.assertRaises(ValueError):
            ms.validate_text(text)

    def test_rejects_second_rect(self):
        text = svg('<rect x="40" y="40" width="20" height="20" fill="#e6f3fa"/>')
        with self.assertRaises(ValueError):
            ms.validate_text(text)

    def test_rejects_forbidden_element(self):
        text = svg('<text x="54" y="60">x</text>')
        with self.assertRaises(ValueError):
            ms.validate_text(text)

    def test_rejects_outside_safe_zone_on_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp, "fora.svg")
            path.write_text(svg('<circle cx="54" cy="54" r="40" fill="#e6f3fa"/>'), encoding="utf-8")
            with self.assertRaises(ValueError):
                ms.validate_file(path)

    def test_accepts_background_and_navy_detail(self):
        text = svg(
            '<path d="M40 40 H68 V68 H40 Z" fill="#e6f3fa"/>'
            '<path d="M46 54 H62" fill="none" stroke="#10304b" stroke-width="7"/>'
        )
        ms.validate_text(text)


class PngTests(unittest.TestCase):
    def test_decode_encode_roundtrip(self):
        width, height = 4, 3
        pixels = bytes(
            value
            for y in range(height)
            for x in range(width)
            for value in (x * 20, y * 40, 7, 255)
        )
        data = ms.png_encode(width, height, pixels)
        self.assertEqual(ms.png_size(data), (width, height))
        got_width, got_height, got = ms.png_rgba(data)
        self.assertEqual((got_width, got_height), (width, height))
        self.assertEqual(bytes(got), pixels)

    def test_nearest_upscale(self):
        width, height = 2, 2
        pixels = bytes(
            [255, 0, 0, 255, 0, 255, 0, 255,
             0, 0, 255, 255, 255, 255, 255, 255]
        )
        data = ms.png_encode(width, height, pixels)
        enlarged = ms.png_nearest_up(data, 4)
        self.assertEqual(ms.png_size(enlarged), (8, 8))
        got_width, _, got = ms.png_rgba(enlarged)
        self.assertEqual(bytes(got[0:4]), bytes((255, 0, 0, 255)))
        self.assertEqual(bytes(got[(1 * got_width + 1) * 4 : (1 * got_width + 1) * 4 + 4]), bytes((255, 0, 0, 255)))
        self.assertEqual(bytes(got[(4 * got_width + 4) * 4 : (4 * got_width + 4) * 4 + 4]), bytes((255, 255, 255, 255)))


class BuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if shutil.which("rsvg-convert") is None:
            raise unittest.SkipTest("rsvg-convert ausente")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = pathlib.Path(cls.tmp.name) / "services"
        cls.files = ms.build(cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_expected_files(self):
        names = {path.name for path in self.files}
        expected = {"grid.png", "redemoinho-512.png"} | {
            f"{path.stem}-512.png" for path in ms.service_paths()
        } | {f"masks-{stem}.png" for stem in ms.REFINED}
        self.assertEqual(names, expected)

    def test_grid_size(self):
        width, height, rows = ms.grid_layout(len(ms.service_paths()) + 1)
        self.assertEqual(rows, 3)
        data = (self.out / "grid.png").read_bytes()
        self.assertEqual(ms.png_size(data), (width, height))

    def test_masks_are_png(self):
        for stem in ms.REFINED:
            with self.subTest(stem=stem):
                data = (self.out / f"masks-{stem}.png").read_bytes()
                self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(ms.png_size(data)[0], 1200)

    def test_inspection_png_is_512(self):
        stems = ["redemoinho"] + [path.stem for path in ms.service_paths()]
        for stem in stems:
            with self.subTest(stem=stem):
                data = (self.out / f"{stem}-512.png").read_bytes()
                self.assertEqual(ms.png_size(data), (512, 512))


if __name__ == "__main__":
    unittest.main()
