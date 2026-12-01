"""Testes do pacote de ícones Android (Kvaesitso) e do make_android_iconpack.py.

Rodar: python3 -m unittest discover -s brand/tests -p 'test_*.py'
"""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import re
import struct
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BRAND = ROOT / "brand"
sys.path.insert(0, str(BRAND))

import make_android_iconpack as ai  # noqa: E402
import iconpack_vector as iconpack  # noqa: E402
import make_icon_theme as mi  # noqa: E402
import make_theme  # noqa: E402

ANDROID = f"{{{iconpack.ANDROID_NS}}}"
HEX = re.compile(r"#[0-9a-fA-F]{6}")
SUITE = {
    "ComponentInfo{stream.redemoinho.alerts/stream.redemoinho.alerts.MainActivity}",
    "ComponentInfo{stream.redemoinho.apps/apps.launcher.MainActivity}",
    "ComponentInfo{stream.redemoinho.lauda/stream.redemoinho.lauda.ui.MainActivity}",
    "ComponentInfo{stream.redemoinho.visualizer/stream.redemoinho.visualizer.MainActivity}",
}


def run_main(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = ai.main(list(args))
    return code, out.getvalue(), err.getvalue()


def xml(path: pathlib.Path) -> ET.Element:
    return ET.parse(path).getroot()


def drawable_names() -> list[str]:
    root = xml(ai.PACKAGE / "drawable.xml")
    return [item.get("drawable") for item in root.findall("item")]


class PackageTests(unittest.TestCase):
    def test_check_is_clean(self):
        code, out, err = run_main("--check")
        self.assertEqual(code, 0, err)
        self.assertIn("pacote Android ok", out)

    def test_generate_then_check_in_a_temp_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "iconpack"
            code, _, err = run_main("--out", str(out))
            self.assertEqual(code, 0, err)
            self.assertTrue((out / "appfilter.xml").is_file())
            code, _, err = run_main("--check", "--out", str(out))
            self.assertEqual(code, 0, err)

    def test_check_detects_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "iconpack"
            self.assertEqual(run_main("--out", str(out))[0], 0)
            target = out / "appfilter.xml"
            target.write_text(target.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            code, _, err = run_main("--check", "--out", str(out))
            self.assertEqual(code, 1)
            self.assertIn("desatualizado", err)

    def test_check_detects_extra_drawable(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "iconpack"
            self.assertEqual(run_main("--out", str(out))[0], 0)
            (out / "drawables" / "stale.xml").write_text("<vector/>", encoding="utf-8")
            code, _, err = run_main("--check", "--out", str(out))
            self.assertEqual(code, 1)
            self.assertIn("sobra: drawables/stale.xml", err)

    def test_generate_removes_stale_and_keeps_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "iconpack"
            self.assertEqual(run_main("--out", str(out))[0], 0)
            stale = out / "drawables" / "stale.xml"
            stale.write_text("<vector/>", encoding="utf-8")
            source = out / "sources" / "keep.svg"
            source.parent.mkdir(parents=True)
            source.write_text("<svg/>", encoding="utf-8")
            self.assertEqual(run_main("--out", str(out))[0], 0)
            self.assertFalse(stale.exists())
            self.assertTrue(source.exists())

    def test_deterministic(self):
        first = ai.build_files()
        second = ai.build_files()
        self.assertEqual(first, second)


class PackageContentTests(unittest.TestCase):
    def test_appfilter_maps_the_suite_apps(self):
        root = xml(ai.PACKAGE / "appfilter.xml")
        components = {item.get("component") for item in root.findall("item")}
        self.assertEqual(components, SUITE)
        for item in root.findall("item"):
            name = item.get("drawable")
            self.assertIn(name, drawable_names())
            self.assertTrue((ai.PACKAGE / "drawables" / f"{name}.xml").is_file())

    def test_suite_carries_the_visualizer(self):
        entry = next(item for item in ai.SUITE if item["drawable"] == "visualizer")
        self.assertEqual(entry["label"], "Visualizador")
        self.assertEqual(entry["path"], "services/own/visualizer.svg")
        self.assertEqual(
            entry["component"],
            "ComponentInfo{stream.redemoinho.visualizer/"
            "stream.redemoinho.visualizer.MainActivity}",
        )
        self.assertIn("visualizer", drawable_names())

    def test_adaptive_layers_apply_the_optical_scale(self):
        # A janela visível é 72 de 108: as duas camadas de desenho encolhem em torno de (54, 54).
        for name in drawable_names():
            if name == "lauda":
                continue
            for layer in ("foreground", "monochrome"):
                with self.subTest(name=name, layer=layer):
                    vector = xml(ai.PACKAGE / "drawables" / f"{name}_{layer}.xml")
                    groups = [
                        group for group in vector.iter("group")
                        if group.get(f"{ANDROID}scaleX") is not None
                    ]
                    self.assertEqual(len(groups), 1)
                    group = groups[0]
                    self.assertAlmostEqual(
                        float(group.get(f"{ANDROID}scaleX")), iconpack.OPTICAL_SCALE, delta=1e-3
                    )
                    self.assertEqual(
                        group.get(f"{ANDROID}scaleX"), group.get(f"{ANDROID}scaleY")
                    )
                    self.assertEqual(group.get(f"{ANDROID}pivotX"), "54")
                    self.assertEqual(group.get(f"{ANDROID}pivotY"), "54")

    def test_lauda_stays_out_of_the_optical_scale(self):
        # A haste do Lauda desce até a borda de propósito: sem grupo de escala.
        for layer in ("foreground", "monochrome"):
            with self.subTest(layer=layer):
                vector = xml(ai.PACKAGE / "drawables" / f"lauda_{layer}.xml")
                scaled = [
                    group for group in vector.iter("group")
                    if group.get(f"{ANDROID}scaleX") is not None
                ]
                self.assertEqual(scaled, [])
                self.assertTrue(list(vector.iter("path")))

    def test_drawable_and_iconpack_agree(self):
        names = drawable_names()
        root = xml(ai.PACKAGE / "iconpack.xml")
        array = root.find("string-array[@name='icon_pack']")
        self.assertIsNotNone(array)
        self.assertEqual([item.text for item in array.findall("item")], names)
        self.assertEqual(names, sorted(names))

    def test_every_service_is_covered(self):
        names = set(drawable_names())
        for path in sorted((BRAND / "services" / "own").glob("*.svg")):
            self.assertIn(ai.drawable_name(path.stem), names)

    def test_every_drawable_is_adaptive_with_monochrome(self):
        for name in drawable_names():
            with self.subTest(name=name):
                root = xml(ai.PACKAGE / "drawables" / f"{name}.xml")
                self.assertEqual(root.tag, "adaptive-icon")
                layers = {child.tag: child.get(f"{ANDROID}drawable") for child in root}
                self.assertEqual(layers["background"], "@drawable/plate")
                self.assertEqual(layers["foreground"], f"@drawable/{name}_foreground")
                self.assertEqual(layers["monochrome"], f"@drawable/{name}_monochrome")
                for layer in ("foreground", "monochrome"):
                    vector = xml(ai.PACKAGE / "drawables" / f"{name}_{layer}.xml")
                    self.assertEqual(vector.tag, "vector")
                    self.assertEqual(vector.get(f"{ANDROID}viewportWidth"), "108")
                    self.assertEqual(vector.get(f"{ANDROID}viewportHeight"), "108")
                    self.assertTrue(list(vector.iter("path")))

    def test_plate_is_the_navy_token(self):
        tokens = json.loads((BRAND / "tokens.json").read_text(encoding="utf-8"))
        root = xml(ai.PACKAGE / "drawables" / "plate.xml")
        path = next(root.iter("path"))
        self.assertEqual(path.get(f"{ANDROID}fillColor"), tokens["palette"]["navy"])

    def test_only_token_colors_and_white_in_drawables(self):
        tokens = json.loads((BRAND / "tokens.json").read_text(encoding="utf-8"))
        allowed = {tokens["palette"]["navy"], tokens["palette"]["moon"], "#ffffff"}
        for path in sorted((ai.PACKAGE / "drawables").glob("*.xml")):
            for color in HEX.findall(path.read_text(encoding="utf-8")):
                with self.subTest(path=path.name, color=color):
                    self.assertIn(color.lower(), allowed)

    def test_monochrome_has_no_plate_color(self):
        for name in drawable_names():
            text = (ai.PACKAGE / "drawables" / f"{name}_monochrome.xml").read_text(
                encoding="utf-8"
            )
            self.assertNotIn("#10304b", text.lower())
            self.assertNotIn("#e6f3fa", text.lower())

    def test_manifest_declares_the_iconpack_intents(self):
        root = xml(ai.PACKAGE / "AndroidManifest.xml")
        self.assertEqual(root.tag, "manifest")
        self.assertEqual(root.get("package"), ai.PACKAGE_ID)
        application = root.find("application")
        self.assertIsNotNone(application)
        self.assertEqual(application.get(f"{ANDROID}hasCode"), "false")
        activity = application.find("activity")
        self.assertIsNotNone(activity)
        actions = {
            action.get(f"{ANDROID}name")
            for action in activity.iter("action")
        }
        self.assertEqual(actions, {
            "org.adw.ActivityStarter.THEMES",
            "com.novalauncher.THEME",
            "app.lawnchair.icons.THEMED_ICON",
        })

    def test_no_raster_and_no_machine_path(self):
        for path in sorted(ai.PACKAGE.rglob("*")):
            if not path.is_file():
                continue
            self.assertNotIn(path.suffix.lower(), {".png", ".webp", ".jpg"})
            text = path.read_text(encoding="utf-8", errors="ignore")
            for needle in ("/home/", "/Users/", "/tmp/"):
                self.assertNotIn(needle, text, f"{path}: caminho de máquina")

    def test_lauda_source_is_a_vector_transcription(self):
        source = ai.PACKAGE / "sources" / "lauda.svg"
        text = source.read_text(encoding="utf-8")
        mi.validate_own(text, str(source), 108)
        self.assertIn('fill-rule="evenodd"', text)
        self.assertNotIn("<text", text)
        self.assertNotIn("<image", text)


class WallpaperTests(unittest.TestCase):
    def test_android_variant_is_dark_and_1080x2400(self):
        tokens = json.loads((BRAND / "tokens.json").read_text(encoding="utf-8"))
        variants = tokens["wallpaper"]["variants"]
        android = [item for item in variants if item["width"] == 1080 and item["height"] == 2400]
        self.assertTrue(android)
        self.assertLess(make_theme.relative_luminance(tokens["wallpaper"]["background"]), 0.05)

    def test_generated_wallpaper_has_the_android_size(self):
        png = BRAND / "dist" / "wallpapers" / "redemoinho-1080x2400.png"
        if not png.is_file():
            self.skipTest("papel de parede ainda não gerado (rode make -C brand generate)")
        data = png.read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        width, height = struct.unpack(">II", data[16:24])
        self.assertEqual((width, height), (1080, 2400))


if __name__ == "__main__":
    unittest.main()
