"""Testes do tema de ícones XDG e do make_icon_theme.py.

Rodar: python3 -m unittest discover -s tests/brand/desktop -p 'test_*.py'
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import json
import pathlib
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CODE = ROOT / "apps" / "brand-generator"
sys.path.insert(0, str(CODE))

from desktop import make_icon_theme as mi  # noqa: E402

PLATE = "#10304b"
TRANSFORM = re.compile(r"translate\(([-\d.]+) ([-\d.]+)\) scale\(([-\d.]+)\)")


def svg(attrs: str = 'viewBox="0 0 100 50"', body: str = '<rect width="100" height="50" fill="#ff0000"/>') -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" {attrs}>{body}</svg>'


def manifest(apps: list[dict] | None = None) -> dict:
    return {
        "version": 1,
        "theme": {
            "id": "Redemoinho",
            "name": "Redemoinho",
            "comment": "teste",
            "canvas": 108,
            "plate": PLATE,
            "box": 72,
            "inherits": "hicolor",
        },
        "apps": apps if apps is not None else [
            {
                "id": "redemoinho",
                "label": "Redemoinho",
                "kind": "own",
                "path": "redemoinho.svg",
                "required": True,
                "license": "repo",
                "upstream": "brand/redemoinho.svg",
            },
            {
                "id": "foo",
                "label": "Foo",
                "kind": "system",
                "names": ["foo"],
                "required": False,
                "license": "MIT",
                "upstream": "https://example.invalid/foo",
            },
        ],
    }


class ManifestTests(unittest.TestCase):
    def test_the_real_manifest_is_valid(self):
        data = mi.load_manifest()
        self.assertEqual(data["theme"]["id"], "Redemoinho")
        self.assertTrue(data["apps"])

    def test_rejects_wrong_version(self):
        data = manifest()
        data["version"] = 2
        with self.assertRaises(ValueError):
            mi.validate_manifest(data)

    def test_rejects_bad_plate(self):
        data = manifest()
        data["theme"]["plate"] = "navy"
        with self.assertRaises(ValueError):
            mi.validate_manifest(data)

    def test_rejects_box_outside_canvas(self):
        data = manifest()
        data["theme"]["box"] = 200
        with self.assertRaises(ValueError):
            mi.validate_manifest(data)

    def test_rejects_duplicate_id(self):
        data = manifest()
        data["apps"].append(copy.deepcopy(data["apps"][0]))
        with self.assertRaises(ValueError):
            mi.validate_manifest(data)

    def test_rejects_unknown_kind(self):
        data = manifest()
        data["apps"][1]["kind"] = "raster"
        with self.assertRaises(ValueError):
            mi.validate_manifest(data)

    def test_rejects_system_without_names(self):
        data = manifest()
        del data["apps"][1]["names"]
        with self.assertRaises(ValueError):
            mi.validate_manifest(data)

    def test_rejects_own_without_path(self):
        data = manifest()
        del data["apps"][0]["path"]
        with self.assertRaises(ValueError):
            mi.validate_manifest(data)

    def test_requires_license_and_upstream(self):
        for key in ("license", "upstream"):
            data = manifest()
            del data["apps"][1][key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                mi.validate_manifest(data)

    def test_rejects_unknown_symbolic_mode(self):
        data = manifest()
        data["apps"][1]["symbolic"] = "colorido"
        with self.assertRaises(ValueError):
            mi.validate_manifest(data)

    def test_rejects_bad_symbolic_path(self):
        data = manifest()
        data["apps"][1]["symbolic_path"] = 42
        with self.assertRaises(ValueError):
            mi.validate_manifest(data)

    def test_upstream_requires_sha256(self):
        data = manifest()
        data["apps"][1] = {
            "id": "foo", "label": "Foo", "kind": "upstream",
            "path": "tests/brand/desktop/fixtures/upstream-example.svg", "required": True,
            "license": "MIT", "upstream": "https://example.invalid/foo",
        }
        with self.assertRaises(ValueError):
            mi.validate_manifest(data)

    def test_rejects_bad_sha256(self):
        data = manifest()
        data["apps"][1]["sha256"] = "abc"
        with self.assertRaises(ValueError):
            mi.validate_manifest(data)


class SvgTests(unittest.TestCase):
    def test_viewbox(self):
        self.assertEqual(mi.viewbox_of(svg()), (0.0, 0.0, 100.0, 50.0))

    def test_width_height_in_units(self):
        got = mi.viewbox_of('<svg width="10mm" height="5mm"/>')
        self.assertAlmostEqual(got[2], 37.7952755906, places=6)
        self.assertAlmostEqual(got[3], 18.8976377953, places=6)

    def test_single_quotes(self):
        got = mi.viewbox_of("<svg width='100' height='40'/>")
        self.assertEqual(got, (0.0, 0.0, 100.0, 40.0))

    def test_missing_dimensions(self):
        with self.assertRaises(ValueError):
            mi.viewbox_of("<svg/>")

    def test_normalize_centers_and_keeps_color(self):
        out = mi.normalize_official(svg(), "Foo", manifest()["theme"])
        self.assertIn('viewBox="0 0 108 108"', out)
        self.assertIn(f'fill="{PLATE}"', out)
        self.assertIn('fill="#ff0000"', out)
        self.assertIn("<title>Foo</title>", out)
        match = TRANSFORM.search(out)
        self.assertIsNotNone(match)
        tx, ty, scale = (float(value) for value in match.groups())
        self.assertAlmostEqual(scale, 72 / 100)
        self.assertAlmostEqual(tx, 54 - 50 * (72 / 100))
        self.assertAlmostEqual(ty, 54 - 25 * (72 / 100))

    def test_normalize_negative_viewbox(self):
        out = mi.normalize_official(svg('viewBox="-10 -20 100 50"'), "Foo", manifest()["theme"])
        tx, ty, scale = (float(value) for value in TRANSFORM.search(out).groups())
        self.assertAlmostEqual(scale, 0.72)
        self.assertAlmostEqual(tx, 54 - 40 * 0.72)
        self.assertAlmostEqual(ty, 54 - 5 * 0.72)

    def test_normalize_strips_editor_metadata_but_keeps_namespace(self):
        fixture = (
            '<svg xmlns="http://www.w3.org/2000/svg" '
            'xmlns:sodipodi="http://sodipodi.sourceforge.net/DTD/sodipodi-0.0.dtd" '
            'viewBox="0 0 10 10">'
            '<metadata>ruído</metadata><sodipodi:namedview id="x"/>'
            '<rect width="10" height="10" fill="#123456"/>'
            "</svg>"
        )
        out = mi.normalize_official(fixture, "Foo", manifest()["theme"])
        self.assertNotIn("<metadata", out)
        self.assertNotIn("<sodipodi:namedview", out)
        self.assertIn('xmlns:sodipodi="http://sodipodi.sourceforge.net/DTD/sodipodi-0.0.dtd"', out)
        self.assertIn('fill="#123456"', out)

    def test_rejects_raster_image(self):
        with self.assertRaises(ValueError):
            mi.normalize_official(svg(body='<image href="x.png"/>'), "Foo", manifest()["theme"])

    def test_rejects_script(self):
        with self.assertRaises(ValueError):
            mi.normalize_official(svg(body="<script>alert(1)</script>"), "Foo", manifest()["theme"])

    def test_rejects_data_image(self):
        with self.assertRaises(ValueError):
            mi.normalize_official(
                svg(body='<use href="data:image/png;base64,AAAA"/>'), "Foo", manifest()["theme"]
            )

    def test_own_icon_must_be_108(self):
        own = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="108" height="108" '
            'viewBox="0 0 108 108"><rect width="108" height="108" fill="#10304b"/></svg>'
        )
        mi.validate_own(own, "own", 108)
        with self.assertRaises(ValueError):
            mi.validate_own(own.replace('viewBox="0 0 108 108"', 'viewBox="0 0 24 24"'), "own", 108)


class ResolveTests(unittest.TestCase):
    def test_resolve_system_tries_names_in_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = pathlib.Path(tmp)
            (directory / "foo.svg").write_text(svg(), encoding="utf-8")
            app = {"id": "foo", "names": ["bar", "foo"]}
            self.assertEqual(mi.resolve_system(app, [directory]), directory / "foo.svg")

    def test_default_dirs_put_user_before_system(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(
            mi.os.environ, {"XDG_DATA_HOME": tmp, "XDG_DATA_DIRS": "/opt/share"}
        ):
            dirs = mi.default_icon_dirs()
            self.assertEqual(dirs[0], pathlib.Path(tmp) / "icons/hicolor/scalable/apps")
            self.assertIn(pathlib.Path("/opt/share/icons/hicolor/scalable/apps"), dirs)

    def test_extra_dirs_come_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            dirs = mi.default_icon_dirs([pathlib.Path(tmp)])
            self.assertEqual(dirs[0], pathlib.Path(tmp))

    def test_own_path_cannot_escape_brand(self):
        with self.assertRaises(ValueError):
            mi.resolve_local({"id": "x", "path": "../README.md"})


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.icons = pathlib.Path(self.tmp.name) / "icons"
        self.icons.mkdir()
        (self.icons / "foo.svg").write_text(svg(body='<rect width="100" height="50" fill="#00ff00"/>'), encoding="utf-8")
        self.out = pathlib.Path(self.tmp.name) / "out"

    def build(self, data: dict, **kwargs):
        theme_tmp, report = mi.build_theme(data, self.out, [self.icons], **kwargs)
        self.addCleanup(lambda: shutil.rmtree(theme_tmp.parent, ignore_errors=True))
        return theme_tmp, report

    def test_build_writes_own_system_and_index(self):
        theme_tmp, report = self.build(manifest())
        self.assertEqual({entry["id"]: entry["status"] for entry in report}, {"redemoinho": "written", "foo": "written"})
        self.assertTrue((theme_tmp / "scalable/apps/redemoinho.svg").is_file())
        foo = (theme_tmp / "scalable/apps/foo.svg").read_text(encoding="utf-8")
        self.assertIn(f'fill="{PLATE}"', foo)
        self.assertIn('fill="#00ff00"', foo)
        index = (theme_tmp / "index.theme").read_text(encoding="utf-8")
        self.assertIn("Name=Redemoinho", index)
        self.assertIn("Inherits=hicolor", index)
        self.assertIn("Example=redemoinho", index)
        self.assertIn("Size=108", index)

    def test_missing_optional_is_skipped(self):
        data = manifest()
        data["apps"][1]["names"] = ["missing"]
        theme_tmp, report = self.build(data)
        self.assertFalse((theme_tmp / "scalable/apps/foo.svg").exists())
        self.assertEqual(report[1]["status"], "missing")

    def test_missing_optional_is_error_in_strict(self):
        data = manifest()
        data["apps"][1]["names"] = ["missing"]
        with self.assertRaises(ValueError):
            self.build(data, strict=True)

    def test_only_filters(self):
        theme_tmp, report = self.build(manifest(), only={"foo"})
        self.assertEqual([entry["id"] for entry in report], ["foo"])
        self.assertTrue((theme_tmp / "scalable/apps/foo.svg").is_file())
        self.assertFalse((theme_tmp / "scalable/apps/redemoinho.svg").exists())
        self.assertIn("Example=foo", (theme_tmp / "index.theme").read_text(encoding="utf-8"))

    def test_own_icon_is_copied_byte_for_byte(self):
        theme_tmp, _ = self.build(manifest(), only={"redemoinho"})
        source = (ROOT / "brand/redemoinho.svg").read_text(encoding="utf-8")
        target = (theme_tmp / "scalable/apps/redemoinho.svg").read_text(encoding="utf-8")
        self.assertEqual(target, source)

    def test_deterministic(self):
        first, _ = self.build(manifest())
        second, _ = self.build(manifest())
        files = sorted(p.relative_to(first) for p in first.rglob("*") if p.is_file())
        self.assertEqual(files, sorted(p.relative_to(second) for p in second.rglob("*") if p.is_file()))
        for rel in files:
            self.assertEqual((first / rel).read_bytes(), (second / rel).read_bytes())

    def upstream_manifest(self, digest: str) -> dict:
        return manifest(apps=[{
            "id": "foo",
            "label": "Foo",
            "kind": "upstream",
            "path": "tests/brand/desktop/fixtures/upstream-example.svg",
            "required": True,
            "license": "MIT",
            "upstream": "https://example.invalid/foo",
            "sha256": digest,
        }])

    def test_upstream_with_correct_sha_is_generated(self):
        fixture = HERE / "fixtures/upstream-example.svg"
        digest = hashlib.sha256(fixture.read_bytes()).hexdigest()
        with mock.patch.object(mi, "BRAND_ROOT", ROOT):
            theme_tmp, report = self.build(self.upstream_manifest(digest))
        self.assertEqual(report[0]["status"], "written")
        text = (theme_tmp / "scalable/apps/foo.svg").read_text(encoding="utf-8")
        self.assertIn('fill="#ff8800"', text)

    def test_upstream_with_wrong_sha_fails(self):
        digest = "0" * 64
        with mock.patch.object(mi, "BRAND_ROOT", ROOT):
            with self.assertRaises(ValueError):
                self.build(self.upstream_manifest(digest))


class SymbolicTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.icons = pathlib.Path(self.tmp.name) / "icons"
        self.icons.mkdir()
        (self.icons / "foo.svg").write_text(svg(), encoding="utf-8")
        self.out = pathlib.Path(self.tmp.name) / "out"

    def build(self, data: dict, **kwargs):
        theme_tmp, report = mi.build_theme(data, self.out, [self.icons], **kwargs)
        self.addCleanup(lambda: shutil.rmtree(theme_tmp.parent, ignore_errors=True))
        return theme_tmp, report

    def test_index_declares_symbolic_dir(self):
        theme_tmp, _ = self.build(manifest())
        index = (theme_tmp / "index.theme").read_text(encoding="utf-8")
        self.assertIn("Directories=scalable/apps,symbolic/apps", index)
        self.assertIn("[symbolic/apps]", index)

    def test_own_symbolic_is_flat_and_has_no_plate(self):
        theme_tmp, report = self.build(manifest(), only={"redemoinho"})
        path = theme_tmp / "symbolic/apps/redemoinho-symbolic.svg"
        text = path.read_text(encoding="utf-8")
        self.assertEqual(report[0]["symbolic"], "generated")
        self.assertIn("currentColor", text)
        self.assertNotIn(PLATE, text)
        self.assertNotIn("fill=\"#", text)
        self.assertNotRegex(text, r"(?:fill|stroke)=\"#[0-9a-fA-F]{3,8}\"")

    def test_official_symbolic_is_recolored(self):
        (self.icons / "foo-symbolic.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
            '<path fill="#2e3436" d="M2 8h12v2H2z"/></svg>',
            encoding="utf-8",
        )
        theme_tmp, report = self.build(manifest())
        text = (theme_tmp / "symbolic/apps/foo-symbolic.svg").read_text(encoding="utf-8")
        self.assertTrue(report[1]["symbolic"].startswith("source:"))
        self.assertIn('fill="currentColor"', text)
        self.assertNotIn("#2e3436", text)

    def test_symbolic_off_writes_nothing(self):
        data = manifest()
        data["apps"][1]["symbolic"] = "off"
        theme_tmp, report = self.build(data)
        self.assertFalse((theme_tmp / "symbolic/apps/foo-symbolic.svg").exists())
        self.assertEqual(report[1]["symbolic"], "off")

    def test_symbolic_require_fails_when_missing(self):
        data = manifest()
        data["apps"][1]["symbolic"] = "require"
        with self.assertRaises(ValueError):
            self.build(data)

    def test_symbolic_derive_is_opt_in_and_has_no_color(self):
        data = manifest()
        data["apps"][1]["symbolic"] = "derive"
        theme_tmp, report = self.build(data)
        text = (theme_tmp / "symbolic/apps/foo-symbolic.svg").read_text(encoding="utf-8")
        self.assertEqual(report[1]["symbolic"], "derived")
        self.assertIn('fill="currentColor"', text)
        self.assertNotIn(PLATE, text)
        self.assertNotIn("#00ff00", text)

    def test_symbolic_path_uses_our_drawing(self):
        data = manifest()
        data["apps"][0]["path"] = "brand/redemoinho.svg"
        data["apps"][1]["symbolic"] = "auto"
        data["apps"][1]["symbolic_path"] = "tests/brand/desktop/fixtures/symbolic-example.svg"
        with mock.patch.object(mi, "BRAND_ROOT", ROOT):
            theme_tmp, report = self.build(data)
        text = (theme_tmp / "symbolic/apps/foo-symbolic.svg").read_text(encoding="utf-8")
        self.assertTrue(report[1]["symbolic"].startswith("own:"))
        self.assertIn("currentColor", text)

    def test_source_recolors_context_fill_and_opacity(self):
        text = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
            '<path fill="context-fill" fill-opacity="context-fill-opacity" d="M0 0h16v16H0z"/>'
            "</svg>"
        )
        out = mi.symbolic_from_source(text, "Foo", "<teste>")
        self.assertIn('fill="currentColor"', out)
        self.assertIn('fill-opacity="1"', out)

    def test_remove_full_rect_keeps_small_rect(self):
        text = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 108 108">'
            '<rect width="108" height="108" fill="#10304b"/>'
            '<rect x="10" y="10" width="8" height="8" fill="#e6f3fa"/>'
            "</svg>"
        )
        out = mi.remove_full_rect(text, 108)
        self.assertEqual(out.count("<rect"), 1)
        self.assertIn('width="8"', out)

    def test_validate_symbolic_rejects_fixed_color(self):
        with self.assertRaises(ValueError):
            mi.validate_symbolic('<svg><rect fill="#fff"/></svg>', "x")

    def test_derived_output_has_no_hex_and_is_valid_xml(self):
        data = manifest()
        data["apps"][1]["symbolic"] = "derive"
        theme_tmp, _ = self.build(data)
        text = (theme_tmp / "symbolic/apps/foo-symbolic.svg").read_text(encoding="utf-8")
        import xml.etree.ElementTree as ET
        ET.fromstring(text)
        self.assertNotRegex(text, r'(?:fill|stroke)="#[0-9a-fA-F]{3,8}"')


class RunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        self.icons = self.base / "icons"
        self.icons.mkdir()
        (self.icons / "foo.svg").write_text(svg(), encoding="utf-8")
        self.manifest = self.base / "icons.json"
        self.manifest.write_text(json.dumps(manifest()), encoding="utf-8")
        self.out = self.base / "out"

    def run_silent(self, **kwargs):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = mi.run(self.manifest, self.out, kwargs.pop("check", False), kwargs.pop("strict", False),
                          [self.icons], kwargs.pop("only", None))
        return code, out.getvalue(), err.getvalue()

    def test_generate_then_check_is_clean(self):
        code, _, _ = self.run_silent()
        self.assertEqual(code, 0)
        self.assertTrue((self.out / "Redemoinho/index.theme").is_file())
        code, _, _ = self.run_silent(check=True)
        self.assertEqual(code, 0)

    def test_check_detects_drift(self):
        self.run_silent()
        index = self.out / "Redemoinho/index.theme"
        index.write_text(index.read_text(encoding="utf-8") + "\n# mudou\n", encoding="utf-8")
        code, _, err = self.run_silent(check=True)
        self.assertEqual(code, 1)
        self.assertIn("desatualizado", err)

    def test_check_detects_missing_theme(self):
        code, _, err = self.run_silent(check=True)
        self.assertEqual(code, 1)
        self.assertIn("falta o tema", err)

    def test_main_generates_and_checks(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = mi.main(["--manifest", str(self.manifest), "--out", str(self.out),
                            "--icon-dir", str(self.icons)])
        self.assertEqual(code, 0, err.getvalue())
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = mi.main(["--manifest", str(self.manifest), "--out", str(self.out), "--check",
                            "--icon-dir", str(self.icons)])
        self.assertEqual(code, 0)

    def test_main_returns_2_on_bad_manifest(self):
        bad = self.base / "bad.json"
        bad.write_text("{", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = mi.main(["--manifest", str(bad), "--out", str(self.out)])
        self.assertEqual(code, 2)

    def test_main_strict_returns_2_when_optional_missing(self):
        data = manifest()
        data["apps"][1]["names"] = ["missing"]
        self.manifest.write_text(json.dumps(data), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = mi.main(["--manifest", str(self.manifest), "--out", str(self.out), "--strict",
                            "--icon-dir", str(self.icons)])
        self.assertEqual(code, 2)


class RealManifestTests(unittest.TestCase):
    def test_every_own_icon_exists_and_is_generated(self):
        data = mi.load_manifest()
        own = {app["id"] for app in data["apps"] if app["kind"] == "own"}
        with tempfile.TemporaryDirectory() as tmp:
            theme_tmp, report = mi.build_theme(data, pathlib.Path(tmp), [], only=own)
            try:
                self.assertEqual({entry["id"] for entry in report}, own)
                for app_id in own:
                    self.assertTrue((theme_tmp / f"scalable/apps/{app_id}.svg").is_file())
            finally:
                shutil.rmtree(theme_tmp.parent, ignore_errors=True)

    def test_every_third_party_has_license_and_upstream(self):
        data = mi.load_manifest()
        for app in data["apps"]:
            if app["kind"] == "own":
                continue
            with self.subTest(id=app["id"]):
                self.assertTrue(app["license"])
                self.assertTrue(app["upstream"].startswith("http"))


WAYBAR = ROOT / "dotfiles" / "home" / ".config" / "waybar"
# arch-264: na barra, os únicos atalhos de app são terminal, Firefox, e-mail e pasta.
BAR_LAUNCHERS = {
    "custom/terminal": "ghostty", "custom/browser": "firefox",
    "custom/email": "thunderbird", "custom/files": "dolphin",
}
# Clique que não é atalho de app: menu e energia do próprio repo e ajuste de rede e áudio.
BAR_OTHER_CLICKS = {"~/.local/bin/sway-menu", "~/.local/bin/sway-power", "ghostty -e nmtui",
                    "pavucontrol --tab=2"}


def waybar_config(name: str) -> dict:
    text = (WAYBAR / name).read_text(encoding="utf-8")
    return json.loads("\n".join(line for line in text.splitlines() if not line.lstrip().startswith("//")))


class StatusBarLogosTests(unittest.TestCase):
    def test_bar_launchers_are_only_the_four(self):
        bars = [waybar_config(name) for name in ("config.jsonc", "top.jsonc")]
        launchers = [module for bar in bars for module in bar.get("modules-center", [])]
        self.assertEqual(sorted(launchers), sorted(BAR_LAUNCHERS))
        for bar in bars:
            for name, module in bar.items():
                click = module.get("on-click") if isinstance(module, dict) else None
                if click is None:
                    continue
                with self.subTest(module=name):
                    self.assertIn(click, {BAR_LAUNCHERS.get(name)} | BAR_OTHER_CLICKS)


if __name__ == "__main__":
    unittest.main()
