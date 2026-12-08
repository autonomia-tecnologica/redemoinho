"""Testes da família de ícones de interface e do make_ui_icons.py.

Rodar: python3 -m unittest discover -s tests/brand/ui -p 'test_*.py' (na raiz do repo).
"""
from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
CODE = HERE.parents[2] / "apps" / "brand-generator"
sys.path.insert(0, str(CODE))

from ui import make_ui_icons as mu  # noqa: E402


EXPECTED = {
    "search", "external-link", "chevron-right",
    "power", "restart", "logout", "lock", "contrast", "reload",
}
ATTRS = (
    'xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
    'fill="none" stroke="currentColor" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round"'
)


def svg(drawing: str = '<path d="M4 12h16"/>') -> str:
    return f"<svg {ATTRS}>{drawing}</svg>"


class ValidationTests(unittest.TestCase):
    def test_the_family_has_the_expected_icons(self):
        paths = mu.icon_paths()
        self.assertEqual({path.stem for path in paths}, EXPECTED)

    def test_the_whole_family_passes_the_grid(self):
        for path in mu.icon_paths():
            with self.subTest(path=path.name):
                mu.validate_file(path)

    def test_names_are_lowercase_english_and_hyphenated(self):
        for path in mu.icon_paths():
            with self.subTest(path=path.name):
                self.assertRegex(path.stem, r"^[a-z][a-z0-9-]*$")

    def test_icons_use_viewbox_24_stroke_2_and_current_color(self):
        for path in mu.icon_paths():
            with self.subTest(path=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertIn('viewBox="0 0 24 24"', text)
                self.assertIn('stroke-width="2"', text)
                self.assertIn('stroke="currentColor"', text)
                self.assertIn('fill="none"', text)
                self.assertIn('stroke-linecap="round"', text)
                self.assertIn('stroke-linejoin="round"', text)

    def test_rejects_wrong_viewbox(self):
        with self.assertRaises(ValueError):
            mu.validate_text(svg().replace('viewBox="0 0 24 24"', 'viewBox="0 0 108 108"'))

    def test_rejects_wrong_size(self):
        with self.assertRaises(ValueError):
            mu.validate_text(svg().replace('width="24"', 'width="32"'))

    def test_rejects_hex_color(self):
        with self.assertRaises(ValueError):
            mu.validate_text(svg('<path d="M4 12h16" stroke="#10304b"/>'))

    def test_rejects_fill(self):
        with self.assertRaises(ValueError):
            mu.validate_text(svg('<path d="M4 12h16" fill="currentColor"/>'))

    def test_rejects_non_current_color_stroke(self):
        with self.assertRaises(ValueError):
            mu.validate_text(svg('<path d="M4 12h16" stroke="#fff"/>'))

    def test_rejects_wrong_stroke_width(self):
        with self.assertRaises(ValueError):
            mu.validate_text(svg('<path d="M4 12h16" stroke-width="3"/>'))

    def test_rejects_square_caps_or_joins(self):
        for attribute in ("stroke-linecap", "stroke-linejoin"):
            with self.subTest(attribute=attribute):
                bad = svg().replace(f'{attribute}="round"', f'{attribute}="butt"')
                with self.assertRaises(ValueError):
                    mu.validate_text(bad)

    def test_rejects_text_filter_image_and_script(self):
        for token in ("<text", "<filter", "<image", "<script", "<foreignObject", "<use"):
            with self.subTest(token=token):
                with self.assertRaises(ValueError):
                    mu.validate_text(svg(f"{token}/>"))

    def test_rejects_document_without_drawing(self):
        with self.assertRaises(ValueError):
            mu.validate_text(svg(""))

    def test_rejects_malformed_xml(self):
        with self.assertRaises(ValueError):
            mu.validate_text("<svg")

    def test_default_out_is_the_portal_icons_folder(self):
        self.assertEqual(
            mu.DEFAULT_OUT,
            HERE.parents[2] / "ansible/files/vps/host/apps/static/icons/ui",
        )


class CopyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = pathlib.Path(self.tmp.name) / "ui"

    def tearDown(self):
        self.tmp.cleanup()

    def test_copy_is_byte_for_byte(self):
        files = mu.copy_all(self.out)
        self.assertEqual({path.name for path in files}, {f"{name}.svg" for name in EXPECTED})
        for source in mu.icon_paths():
            with self.subTest(source=source.name):
                self.assertEqual((self.out / source.name).read_bytes(), source.read_bytes())

    def test_check_passes_on_a_fresh_copy(self):
        mu.copy_all(self.out)
        self.assertEqual({path.stem for path in mu.check(self.out)}, EXPECTED)

    def test_check_fails_when_a_copy_differs(self):
        mu.copy_all(self.out)
        target = self.out / "search.svg"
        target.write_text(target.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            mu.check(self.out)

    def test_check_fails_when_a_copy_is_missing(self):
        mu.copy_all(self.out)
        (self.out / "chevron-right.svg").unlink()
        with self.assertRaises(ValueError):
            mu.check(self.out)

    def test_main_check_returns_zero_and_one(self):
        mu.copy_all(self.out)
        self.assertEqual(mu.main(["--check", "--out", str(self.out)]), 0)
        (self.out / "external-link.svg").write_text("<svg", encoding="utf-8")
        self.assertEqual(mu.main(["--check", "--out", str(self.out)]), 1)

    def test_check_reads_the_brand_family_before_copying(self):
        source = pathlib.Path(self.tmp.name) / "brand-ui"
        source.mkdir()
        (source / "broken.svg").write_text(svg('<path d="M4 12h16" fill="#fff"/>'), encoding="utf-8")
        with self.assertRaises(ValueError):
            mu.copy_all(self.out, source)


if __name__ == "__main__":
    unittest.main()
