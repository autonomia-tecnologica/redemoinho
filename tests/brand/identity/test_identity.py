"""Contract of the two own brands: formula, flat art and safe SVG.

Run: python3 -m unittest discover -s tests/brand/identity -p 'test_*.py'
"""
from __future__ import annotations

import importlib.util
import json
import math
import pathlib
import sys
import unittest
import xml.etree.ElementTree as ET

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CODE = ROOT / "apps" / "brand-generator"
IDENTITY = ROOT / "brand" / "identity"
RED = CODE / "identity" / "redemoinho"
AUT = CODE / "identity" / "autonomia"
DATA_RED = IDENTITY / "redemoinho"
DATA_AUT = IDENTITY / "autonomia"
SVG = "{http://www.w3.org/2000/svg}"

sys.path.insert(0, str(RED))
import symbol  # noqa: E402


def load(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


red_logo = load("redemoinho_make_logo", RED / "make_logo.py")
aut_logo = load("autonomia_make_logo", AUT / "make_logo.py")
PALETTE = json.loads((IDENTITY / "palette.json").read_text(encoding="utf-8"))


def radius(point: tuple[float, float]) -> float:
    return math.hypot(point[0] - 54.0, point[1] - 54.0)


def svg_root(text: str) -> ET.Element:
    return ET.fromstring(text)


def all_tags(root: ET.Element) -> list[str]:
    return [element.tag for element in root.iter()]


class SpiralFormulaTests(unittest.TestCase):
    def test_first_arm_starts_and_ends_where_documented(self):
        points = list(symbol.spiral_points(0))
        self.assertAlmostEqual(points[0][0], 81.0, places=2)
        self.assertAlmostEqual(points[0][1], 54.0, places=2)
        self.assertAlmostEqual(points[-1][0], 58.95, places=2)
        self.assertAlmostEqual(points[-1][1], 49.05, places=2)

    def test_second_arm_is_half_a_turn_later(self):
        first = list(symbol.spiral_points(0))
        second = list(symbol.spiral_points(1))
        self.assertAlmostEqual(second[0][0], 27.0, places=2)
        self.assertAlmostEqual(second[0][1], 54.0, places=2)
        self.assertAlmostEqual(second[-1][0], 49.05, places=2)
        self.assertAlmostEqual(second[-1][1], 58.95, places=2)
        gap = math.dist(first[-1], second[-1])
        self.assertAlmostEqual(gap, 14.0, places=2)
        self.assertGreater(gap - symbol.STROKE, 3.8)

    def test_radius_falls_linearly_between_the_two_limits(self):
        for arm in (0, 1):
            points = list(symbol.spiral_points(arm))
            radii = [radius(point) for point in points]
            self.assertAlmostEqual(radii[0], symbol.R_OUTER, places=2)
            self.assertAlmostEqual(radii[-1], symbol.R_INNER, places=2)
            for value in radii:
                self.assertGreaterEqual(value, symbol.R_INNER - 0.01)
                self.assertLessEqual(value, symbol.R_OUTER + 0.01)
            self.assertTrue(all(a >= b - 0.001 for a, b in zip(radii, radii[1:])))

    def test_disc_keeps_the_spiral_inside_with_breathing_room(self):
        scaled_outer = symbol.R_OUTER * symbol.DISC_SCALE + symbol.STROKE * symbol.DISC_SCALE / 2
        self.assertLess(scaled_outer, 54.0)
        self.assertGreater(54.0 - scaled_outer, 15.0)

    def test_logo_height_and_width_follow_the_grid(self):
        root = svg_root(symbol.logo_svg("#2563EB"))
        viewbox = root.get("viewBox").split()
        self.assertEqual(viewbox[0], "0")
        self.assertEqual(viewbox[1], "0")
        self.assertEqual(viewbox[3], "108")
        self.assertGreater(float(viewbox[2]), 400.0)
        self.assertLess(float(viewbox[2]), 600.0)


class SafeSvgTests(unittest.TestCase):
    def test_logo_svgs_have_no_text_image_filter_or_external_reference(self):
        texts = [path.read_text(encoding="utf-8") for path in sorted((DATA_RED / "svg").glob("*.svg"))]
        texts += [path.read_text(encoding="utf-8") for path in sorted((DATA_AUT / "svg").glob("*.svg"))]
        self.assertTrue(texts)
        for text in texts:
            with self.subTest(text=text[:40]):
                root = svg_root(text)
                tags = all_tags(root)
                for forbidden in ("{http://www.w3.org/2000/svg}text",
                                  "{http://www.w3.org/2000/svg}image",
                                  "{http://www.w3.org/2000/svg}filter",
                                  "{http://www.w3.org/2000/svg}script",
                                  "{http://www.w3.org/2000/svg}style"):
                    self.assertNotIn(forbidden, tags)
                self.assertNotIn("href", text)
                self.assertNotIn("xlink:href", text)
                self.assertNotIn("url(#", text)

    def test_every_own_svg_declares_a_title(self):
        for path in list((DATA_RED / "svg").glob("*.svg")) + list((DATA_AUT / "svg").glob("*.svg")):
            with self.subTest(path=path.name):
                root = svg_root(path.read_text(encoding="utf-8"))
                self.assertIsNotNone(root.find(f"{SVG}title"))


class RedemoinhoFilesTests(unittest.TestCase):
    def test_committed_svgs_match_the_formula(self):
        out = DATA_RED / "svg"
        for name, render in red_logo.FILES.items():
            with self.subTest(name=name):
                self.assertEqual((out / name).read_text(encoding="utf-8"), render())

    def test_primary_logo_uses_the_brand_blue(self):
        text = (DATA_RED / "svg" / "logo-horizontal.svg").read_text(encoding="utf-8")
        self.assertIn(PALETTE["brands"]["redemoinho"]["primary"], text)
        self.assertIn("#FFFFFF", text)
        self.assertIn("redemoinho", (RED / "wordmark.py").read_text(encoding="utf-8"))

    def test_dark_logo_uses_the_light_blue_on_the_wordmark(self):
        text = (DATA_RED / "svg" / "logo-horizontal-dark.svg").read_text(encoding="utf-8")
        self.assertIn(PALETTE["brands"]["redemoinho"]["onDark"], text)
        self.assertIn(PALETTE["brands"]["redemoinho"]["primary"], text)

    def test_wordmark_is_outlined_not_live_text(self):
        module = (RED / "wordmark.py").read_text(encoding="utf-8")
        self.assertIn("PATHS = [", module)
        self.assertNotIn("<text", module)


class AutonomiaFilesTests(unittest.TestCase):
    def test_official_source_has_the_expected_ribbon_and_wordmark(self):
        root = ET.parse(DATA_AUT / "source" / "logo-official.svg").getroot()
        paths = list(root.iter(SVG + "path"))
        white = [path for path in paths if path.get("fill") == "rgb(100%, 100%, 100%)"]
        ink = [path for path in paths if path.get("fill") == "rgb(0%, 0%, 0%)"]
        gradients = [path for path in paths if (path.get("fill") or "").startswith("url(#")]
        self.assertEqual(len(white), 3)
        self.assertEqual(len(ink), 23)
        self.assertEqual(len(gradients), 1)

    def test_flat_logo_has_no_gradient(self):
        text = (DATA_AUT / "svg" / "logo-horizontal.svg").read_text(encoding="utf-8")
        self.assertNotIn("linearGradient", text)
        self.assertNotIn("url(#", text)
        root = svg_root(text)
        circle = root.find(f"{SVG}circle")
        self.assertIsNotNone(circle)
        self.assertEqual(circle.get("fill"), PALETTE["brands"]["autonomia"]["primary"])

    def test_flat_logo_keeps_the_three_white_paths_and_the_wordmark(self):
        root = svg_root((DATA_AUT / "svg" / "logo-horizontal.svg").read_text(encoding="utf-8"))
        white = [p for p in root.iter(SVG + "path") if p.get("fill") == "#FFFFFF"]
        ink = [p for p in root.iter(SVG + "path")
               if p.get("fill") == PALETTE["brands"]["autonomia"]["primary"]]
        self.assertEqual(len(white), 3)
        self.assertEqual(len(ink), 23)

    def test_committed_svgs_match_the_official_source(self):
        out = DATA_AUT / "svg"
        for name, render in aut_logo.FILES.items():
            with self.subTest(name=name):
                self.assertEqual((out / name).read_text(encoding="utf-8"), render())


class PaletteTests(unittest.TestCase):
    def test_relationship_is_one_saturation_and_two_hues(self):
        at = PALETTE["brands"]["autonomia"]["primary"]
        rd = PALETTE["brands"]["redemoinho"]["primary"]
        self.assertNotEqual(at, rd)
        self.assertEqual(PALETTE["brands"]["autonomia"]["onPrimary"], "#FFFFFF")
        self.assertEqual(PALETTE["brands"]["redemoinho"]["onPrimary"], "#FFFFFF")

    def test_primary_colors_pass_contrast_on_white(self):
        def luminance(value: str) -> float:
            value = value.lstrip("#")
            channels = [int(value[index:index + 2], 16) / 255 for index in (0, 2, 4)]
            linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
            return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

        def contrast(a: str, b: str) -> float:
            high, low = sorted((luminance(a), luminance(b)), reverse=True)
            return (high + 0.05) / (low + 0.05)

        for brand in ("autonomia", "redemoinho"):
            color = PALETTE["brands"][brand]["primary"]
            with self.subTest(brand=brand):
                self.assertGreaterEqual(contrast(color, "#FFFFFF"), 4.5)


if __name__ == "__main__":
    unittest.main()
