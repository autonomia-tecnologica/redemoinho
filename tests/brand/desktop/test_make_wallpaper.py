"""Testes do make_wallpaper.py. Rodar: python3 -m unittest discover -s tests/brand/desktop -p 'test_*.py'."""
from __future__ import annotations

import contextlib
import io
import pathlib
import shutil
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
CODE = HERE.parents[2] / "apps" / "brand-generator"
sys.path.insert(0, str(CODE))

from desktop import make_wallpaper as mw  # noqa: E402

try:
    from PIL import Image  # só para medir os PNGs; sem Pillow os testes de pixel são pulados
except ImportError:  # pragma: no cover
    Image = None

SOURCE = mw.DEFAULT_SOURCE
TOKENS = mw.load_tokens()


def rgb(value: str) -> tuple[int, int, int]:
    return tuple(int(value.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))


class SourceTests(unittest.TestCase):
    def test_repo_source_passes_checks(self):
        text = SOURCE.read_text(encoding="utf-8")
        mw.check_source(text)
        for token in ("<text", "<filter", "<image"):
            self.assertNotIn(token, text)

    def test_rejects_text(self):
        with self.assertRaises(ValueError):
            mw.check_source(
                '<svg viewBox="0 0 108 108"><path d="M0 0"/><path d="M1 1"/><text>x</text></svg>'
            )

    def test_rejects_filter_and_image(self):
        for token in ("<filter", "<image"):
            with self.subTest(token=token):
                text = f'<svg viewBox="0 0 108 108"><path d="M0 0"/><path d="M1 1"/>{token}/></svg>'
                with self.assertRaises(ValueError):
                    mw.check_source(text)

    def test_rejects_missing_viewbox(self):
        with self.assertRaises(ValueError):
            mw.check_source('<svg><path d="M0 0"/><path d="M1 1"/></svg>')

    def test_rejects_single_arm(self):
        with self.assertRaises(ValueError):
            mw.check_source('<svg viewBox="0 0 108 108"><path d="M0 0"/></svg>')

    def test_spiral_paths_are_two(self):
        self.assertEqual(len(mw.spiral_paths(SOURCE.read_text(encoding="utf-8"))), 2)


class OpacityTests(unittest.TestCase):
    def test_default_is_in_identity_range(self):
        low, high = mw.OPACITY_RANGE
        self.assertGreaterEqual(mw.DEFAULT_OPACITY, low)
        self.assertLessEqual(mw.DEFAULT_OPACITY, high)
        self.assertGreaterEqual(mw.default_opacity(TOKENS), low)
        self.assertLessEqual(mw.default_opacity(TOKENS), high)

    def test_accepts_limits_and_rejects_outside(self):
        for value in (0.06, 0.08, 0.10):
            with self.subTest(value=value):
                self.assertEqual(mw.validate_opacity(value), value)
        for value in (0.05, 0.11):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    mw.validate_opacity(value)

    def test_spiral_svg_carries_the_opacity(self):
        paths = mw.spiral_paths(SOURCE.read_text(encoding="utf-8"))
        text = mw.spiral_svg(TOKENS, 1920, 1080, paths, 0.08)
        self.assertIn('opacity="0.08"', text)
        self.assertIn('stroke="#8fd0f0"', text)
        self.assertNotIn("<text", text)

    def test_background_has_no_spiral(self):
        text = mw.background_svg(TOKENS, 1920, 1080)
        self.assertIn('fill="#061b31"', text)
        self.assertIn('stop-color="#10304b"', text)
        self.assertNotIn("<path", text)


class BuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if shutil.which("rsvg-convert") is None or mw.image_tool() is None:
            raise unittest.SkipTest("rsvg-convert ou ImageMagick ausente")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = pathlib.Path(cls.tmp.name) / "wallpapers"
        cls.files = mw.build(cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_expected_files(self):
        self.assertEqual(
            {p.name for p in self.files},
            {"redemoinho-3840x2160.png", "redemoinho-1920x1080.png"},
        )

    def test_png_sizes(self):
        for width, height in mw.SIZES:
            with self.subTest(size=(width, height)):
                data = (self.out / f"redemoinho-{width}x{height}.png").read_bytes()
                self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
                if Image is not None:
                    with Image.open(self.out / f"redemoinho-{width}x{height}.png") as img:
                        self.assertEqual(img.size, (width, height))

    @unittest.skipIf(Image is None, "Pillow ausente: sem medida de pixel")
    def test_corner_is_navy_and_center_has_halo_and_spiral(self):
        navy_deep = rgb(TOKENS["palette"]["navy-deep"])
        navy = rgb(TOKENS["palette"]["navy"])
        for width, height in mw.SIZES:
            with self.subTest(size=(width, height)):
                path = self.out / f"redemoinho-{width}x{height}.png"
                with Image.open(path) as img:
                    image = img.convert("RGB")
                    corner = image.getpixel((3, 3))
                    center = image.getpixel((width // 2, height // 2))
                self.assertTrue(
                    all(abs(a - b) <= 4 for a, b in zip(corner, navy_deep)),
                    f"canto {corner} não é navy-deep {navy_deep}",
                )
                # o halo clareia o centro em direção a navy, e o traço aparece por cima
                self.assertTrue(
                    all(center[i] >= corner[i] for i in range(3)),
                    f"centro {center} não é mais claro que o canto {corner}",
                )
                self.assertTrue(
                    all(abs(a - b) <= 80 for a, b in zip(center, navy)),
                    f"centro {center} longe demais de navy {navy}",
                )

    def test_build_is_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            again = mw.build(pathlib.Path(tmp))
            for path in again:
                with self.subTest(name=path.name):
                    self.assertEqual(
                        path.read_bytes(),
                        (self.out / path.name).read_bytes(),
                    )

    def test_build_refuses_bad_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = pathlib.Path(tmp) / "bad.svg"
            bad.write_text(
                '<svg viewBox="0 0 108 108"><path d="M0 0"/><path d="M1 1"/><text>x</text></svg>',
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                mw.build(pathlib.Path(tmp) / "out", source=bad)

    def test_build_refuses_opacity_outside_range(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                mw.build(pathlib.Path(tmp), opacity=0.2)

    def test_check_passes_then_detects_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "wallpapers"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(mw.main(["--out", str(out)]), 0)
                self.assertEqual(mw.check(out), 0)
            (out / "redemoinho-1920x1080.png").unlink()
            with contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(mw.check(out), 1)

    def test_check_detects_stale_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "wallpapers"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(mw.main(["--out", str(out)]), 0)
            target = out / "redemoinho-3840x2160.png"
            target.write_bytes(target.read_bytes() + b"stale")
            with contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(mw.check(out), 1)


if __name__ == "__main__":
    unittest.main()
