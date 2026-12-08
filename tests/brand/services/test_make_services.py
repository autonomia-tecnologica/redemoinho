"""Testes do make_services.py. Rodar: python3 -m unittest discover -s tests/brand/services -p 'test_make_services.py'."""
from __future__ import annotations

import pathlib
import shutil
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
CODE = HERE.parents[2] / "apps" / "brand-generator"
sys.path.insert(0, str(CODE / "services"))

import make_services as ms  # noqa: E402


def svg(drawing: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 108 108" width="108" height="108">'
        "<title>Teste</title>"
        '<rect width="108" height="108" fill="#10304b"/>'
        f"{drawing}"
        "</svg>"
    )


def plate(drawing: str) -> str:
    return svg(drawing)


def official(drawing: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
        f"<title>Teste</title>{drawing}</svg>"
    )


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.manifest = ms.load_manifest()
        self.items = ms.service_items(self.manifest)

    def test_eight_classified(self):
        self.assertEqual(len(self.items), 8)
        kinds = {kind: sum(1 for item in self.items if item["kind"] == kind) for kind in ms.KINDS}
        self.assertEqual(kinds, {"own": 0, "upstream": 7, "pending": 1})

    def test_ids_match_the_sources(self):
        ids = {item["id"] for item in self.items}
        self.assertEqual({path.stem for path in ms.OWN.glob("*.svg")},
                         ids - {item["id"] for item in self.items if item["kind"] == "upstream"})
        self.assertEqual({path.stem for path in ms.UPSTREAM.glob("*.svg")},
                         {item["id"] for item in self.items if item["kind"] == "upstream"})

    def test_every_upstream_has_license_origin_and_hash(self):
        for item in self.items:
            if item["kind"] != "upstream":
                continue
            with self.subTest(id=item["id"]):
                self.assertTrue(item.get("license"))
                self.assertTrue(item.get("origin"))
                self.assertEqual(ms.sha256(ms.UPSTREAM / f"{item['id']}.svg"), item["sha256"])

    def test_pending_has_a_reason_and_no_upstream_file(self):
        for item in self.items:
            if item["kind"] != "pending":
                continue
            with self.subTest(id=item["id"]):
                self.assertTrue(item.get("reason"))
                self.assertFalse((ms.UPSTREAM / f"{item['id']}.svg").exists())
                self.assertTrue((ms.OWN / f"{item['id']}.svg").is_file())

    def test_rejects_missing_license(self):
        data = ms.load_manifest()
        data["services"]["items"][0]["license"] = ""
        with self.assertRaises(ValueError):
            ms.validate_manifest(data)

    def test_rejects_wrong_sha256(self):
        data = ms.load_manifest()
        upstream = next(item for item in data["services"]["items"] if item["kind"] == "upstream")
        upstream["sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            ms.validate_manifest(data)

    def test_rejects_extra_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            own = pathlib.Path(tmp, "own")
            upstream = pathlib.Path(tmp, "upstream")
            own.mkdir()
            upstream.mkdir()
            (own / "sample.svg").write_text(svg('<circle cx="54" cy="54" r="10" fill="#e6f3fa"/>'),
                                                encoding="utf-8")
            (own / "sobra.svg").write_text("<svg/>", encoding="utf-8")
            data = {"services": {"canvas": 108, "plate": ms.NAVY, "box": 72, "items": [
                {"id": "sample", "label": "Amostra", "kind": "own",
                 "license": "repo", "origin": "own"},
            ]}}
            with self.assertRaises(ValueError):
                ms.validate_manifest(data, own, upstream)

    def test_rejects_svg_at_the_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            own = pathlib.Path(tmp, "own")
            upstream = pathlib.Path(tmp, "upstream")
            own.mkdir()
            upstream.mkdir()
            (own / "sample.svg").write_text(svg('<circle cx="54" cy="54" r="10" fill="#e6f3fa"/>'),
                                                encoding="utf-8")
            (pathlib.Path(tmp) / "solto.svg").write_text("<svg/>", encoding="utf-8")
            data = {"services": {"canvas": 108, "plate": ms.NAVY, "box": 72, "items": [
                {"id": "sample", "label": "Amostra", "kind": "own",
                 "license": "repo", "origin": "own"},
            ]}}
            with self.assertRaises(ValueError):
                ms.validate_manifest(data, own, upstream)


class OwnValidationTests(unittest.TestCase):
    def test_every_own_and_pending_passes(self):
        paths = sorted(ms.OWN.glob("*.svg"))
        self.assertEqual(len(paths), 1)
        for path in paths:
            with self.subTest(path=path.name):
                ms.validate_file(path)

    def test_symbol_passes(self):
        ms.validate_file(ms.SYMBOL)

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

    def test_rejects_outside_safe_zone(self):
        with self.assertRaises(ValueError):
            ms.validate_text(svg('<circle cx="54" cy="54" r="34" fill="#e6f3fa"/>'))

    def test_rejects_second_rect(self):
        with self.assertRaises(ValueError):
            ms.validate_text(svg('<rect x="40" y="40" width="20" height="20" fill="#e6f3fa"/>'))

    def test_rejects_forbidden_element(self):
        with self.assertRaises(ValueError):
            ms.validate_text(svg('<text x="54" y="60">x</text>'))

    def test_accepts_background_and_navy_detail(self):
        text = svg(
            '<path d="M40 40 H68 V68 H40 Z" fill="#e6f3fa"/>'
            '<path d="M46 54 H62" fill="none" stroke="#10304b" stroke-width="7"/>'
        )
        ms.validate_text(text)


class UpstreamTests(unittest.TestCase):
    def test_every_upstream_composes_inside_the_box(self):
        for icon in ms.service_icons():
            if icon["kind"] != "upstream":
                continue
            with self.subTest(id=icon["id"]):
                ms.validate_plate(icon["text"], icon["id"])

    def test_official_colors_are_preserved(self):
        text = ms.compose_upstream(official('<path d="M0 0 H100 V100 H0 Z" fill="#abcdef"/>'), "X")
        self.assertIn("#abcdef", text)
        self.assertIn(ms.NAVY, text)

    def test_rejects_raster_logo(self):
        with self.assertRaises(ValueError):
            ms.validate_upstream_text(official('<image href="logo.png"/>'))

    def test_rejects_logo_out_of_the_box(self):
        text = plate('<circle cx="54" cy="54" r="40" fill="#e6f3fa"/>')
        with self.assertRaises(ValueError):
            ms.validate_plate(text)

    def test_rejects_logo_without_license_in_manifest(self):
        # A checagem de licença é do manifesto; o SVG sozinho não carrega procedência.
        data = ms.load_manifest()
        data["services"]["items"] = [
            item for item in data["services"]["items"] if item["kind"] != "upstream"
        ] + [{"id": "other", "label": "Other", "kind": "upstream",
              "origin": "x", "sha256": "0" * 64}]
        with self.assertRaises(ValueError):
            ms.validate_manifest(data)


class PortalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if shutil.which("rsvg-convert") is None:
            raise unittest.SkipTest("rsvg-convert ausente")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = pathlib.Path(cls.tmp.name) / "services"
        cls.portal = pathlib.Path(cls.tmp.name) / "icons"
        cls.files = ms.build(cls.out, cls.portal)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_expected_files(self):
        names = {path.name for path in self.files if path.parent == self.out}
        ids = [icon["id"] for icon in ms.service_icons()]
        expected = {"grid.png", "redemoinho-512.png"} | {
            f"{ident}-512.png" for ident in ids
        } | {f"masks-{ident}.png" for ident in ids}
        self.assertEqual(names, expected)

    def test_portal_gets_the_composed_svg(self):
        problems = ms.check_portal(self.portal)
        self.assertEqual(problems, [])
        for icon in ms.service_icons():
            path = self.portal / f"{icon['id']}.svg"
            self.assertEqual(path.read_text(encoding="utf-8"), icon["text"])
            self.assertIn(ms.NAVY, icon["text"])

    def test_portal_check_detects_drift(self):
        target = self.portal / "languagetool.svg"
        target.write_text("<svg/>", encoding="utf-8")
        try:
            self.assertIn("diferente no portal: languagetool.svg", ms.check_portal(self.portal))
        finally:
            target.write_text(
                next(icon["text"] for icon in ms.service_icons() if icon["id"] == "languagetool"),
                encoding="utf-8",
            )

    def test_grid_size(self):
        from service_preview import grid_layout

        width, height, rows = grid_layout(9)
        self.assertEqual(rows, 2)
        self.assertEqual(ms.png_size((self.out / "grid.png").read_bytes()), (width, height))

    def test_masks_are_png(self):
        for icon in ms.service_icons():
            with self.subTest(id=icon["id"]):
                data = (self.out / f"masks-{icon['id']}.png").read_bytes()
                self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(ms.png_size(data)[0], 1200)

    def test_inspection_png_is_512(self):
        for ident in ["redemoinho"] + [icon["id"] for icon in ms.service_icons()]:
            with self.subTest(id=ident):
                data = (self.out / f"{ident}-512.png").read_bytes()
                self.assertEqual(ms.png_size(data), (512, 512))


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
        pixels = bytes(
            [255, 0, 0, 255, 0, 255, 0, 255,
             0, 0, 255, 255, 255, 255, 255, 255]
        )
        data = ms.png_encode(2, 2, pixels)
        enlarged = ms.png_nearest_up(data, 4)
        self.assertEqual(ms.png_size(enlarged), (8, 8))


if __name__ == "__main__":
    unittest.main()
