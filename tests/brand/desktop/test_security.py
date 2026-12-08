"""Cobra a política de segurança e o endurecimento do gerador de ícones.

Rodar: python3 -m unittest discover -s tests/brand/desktop -p 'test_*.py'
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CODE = ROOT / "apps" / "brand-generator"
BRAND = ROOT / "brand"
sys.path.insert(0, str(CODE))

from desktop import make_icon_theme as mi  # noqa: E402
from lib import upstream_checks as uc  # noqa: E402

SECRET_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
)
NETWORK_IMPORT = re.compile(
    r"(?m)^\s*(?:import|from)\s+(?:requests|urllib|http\.client|socket|httpx|aiohttp)\b"
)
NETWORK_SHELL = re.compile(r"\b(?:curl|wget|git\s+clone|pacman\s+-S)\b")
TEXT_SUFFIXES = {
    ".py", ".md", ".json", ".sh", ".svg", ".css", ".conf", ".rasi", ".snippet",
    ".txt", ".colors", ".xml", ".html", ".js", ".mjs", ".yaml", ".yml",
}


def production_files() -> list[pathlib.Path]:
    files: list[pathlib.Path] = []
    for base in (CODE, BRAND):
        files.extend(
            path for path in base.rglob("*")
            if path.is_file()
            and "__pycache__" not in path.parts
            and "tests" not in path.parts
            and (path.suffix in {".py", ".sh"} or path.name == "Makefile")
        )
    return sorted(set(files))


def text_files() -> list[pathlib.Path]:
    files: list[pathlib.Path] = []
    for base in (CODE, BRAND):
        files.extend(
            path for path in base.rglob("*")
            if path.is_file()
            and "__pycache__" not in path.parts
            and "dist" not in path.parts
            and (path.suffix in TEXT_SUFFIXES or path.name == "Makefile")
        )
    policy = ROOT / "SECURITY.md"
    if policy.is_file():
        files.append(policy)
    return sorted(set(files))


class PolicyTests(unittest.TestCase):
    def test_security_policy_exists_and_is_substantial(self):
        policy = ROOT / "SECURITY.md"
        self.assertTrue(policy.is_file())
        text = policy.read_text(encoding="utf-8")
        self.assertGreater(len(text), 3000)
        self.assertIn("Segurança é a prioridade", text)

    def test_policy_has_the_required_sections(self):
        text = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
        for section in (
            "Modelo de ameaça",
            "Invariantes",
            "SVG: a fronteira",
            "Instalador",
            "Reportar uma vulnerabilidade",
            "Versões suportadas",
            "Lacunas conhecidas",
            "Revisão",
        ):
            with self.subTest(section=section):
                self.assertIn(section, text)

    def test_policy_is_explicit_about_private_reporting_and_userland(self):
        text = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
        self.assertIn("abra issue pública", text)
        self.assertIn("Fulano Exemplo", text)
        self.assertIn("sudo", text)
        self.assertIn("Build sem rede", text)
        self.assertIn("root", text)

    def test_policy_keeps_every_invariant(self):
        text = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
        for number in range(1, 13):
            with self.subTest(invariant=number):
                self.assertIn(f"**S{number}:", text)

    def test_policy_covers_fuzzing_checksums_and_ci(self):
        text = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
        self.assertIn("Fuzzing e checksums", text)
        self.assertIn("SHA256SUMS", text)
        self.assertIn("tests/brand/desktop/fuzz/fuzz_svg.py", text)
        self.assertIn("make -C apps/brand-generator check", text)
        self.assertIn("gitleaks", text)

    def test_ci_runs_the_brand_check_and_gitleaks(self):
        workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("make brand-check", workflow)
        self.assertIn("gitleaks", workflow)
        self.assertIn("matrix.suite.name == 'brand/lib'", workflow)

    def test_manifest_points_to_the_policy(self):
        manifest = json.loads((BRAND / "manifest.json").read_text(encoding="utf-8"))
        security = manifest["security"]
        self.assertEqual(security["policy"], "SECURITY.md")
        self.assertEqual(security["priority"], 1)
        self.assertTrue((ROOT / security["policy"]).is_file())
        self.assertIn("issue pública", security["report"])


class SvgHardeningTests(unittest.TestCase):
    def assert_rejected(self, body: str) -> None:
        with self.assertRaises(ValueError):
            mi.check_vector(body, "teste")

    def test_clean_svg_passes(self):
        mi.check_vector(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
            '<rect width="10" height="10" fill="#10304b"/></svg>',
            "limpo",
        )

    def test_rejects_code_and_active_content(self):
        cases = {
            "script": "<script>alert(1)</script>",
            "foreignObject": '<foreignObject width="1" height="1"/>',
            "iframe": "<iframe src='x'/>",
            "event": '<rect onload="alert(1)"/>',
            "anchor": '<a href="https://example.invalid">x</a>',
            "animate": '<animate attributeName="x" values="0;1"/>',
            "handler": '<handler type="text/javascript"/>',
            "listener": '<listener event="click"/>',
            "expression": '<style>div{width:expression(alert(1))}</style>',
            "behavior": '<style>div{behavior:url(#x)}</style>',
        }
        for name, body in cases.items():
            with self.subTest(name=name):
                self.assert_rejected(body)

    def test_rejects_external_references(self):
        cases = {
            "href": '<use xlink:href="https://example.invalid/x.svg"/>',
            "href_protocol_relative": '<use href="//example.invalid/x.svg"/>',
            "href_file": '<use href="file:///etc/passwd"/>',
            "css_import": '<style>@import url("https://example.invalid/x.css");</style>',
            "css_url": '<style>div{background:url(https://example.invalid/x.png)}</style>',
        }
        for name, body in cases.items():
            with self.subTest(name=name):
                self.assert_rejected(body)

    def test_rejects_embedded_raster_and_data(self):
        cases = {
            "image": '<image href="x.png"/>',
            "data_image": '<use href="data:image/png;base64,AAAA"/>',
            "data_css": '<style>div{background:url(data:image/png;base64,AAAA)}</style>',
        }
        for name, body in cases.items():
            with self.subTest(name=name):
                self.assert_rejected(body)

    def test_rejects_xml_entities_and_stylesheets(self):
        self.assert_rejected('<!DOCTYPE svg [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>')
        self.assert_rejected('<?xml-stylesheet href="https://example.invalid/x.css"?>')

    def test_rejects_oversized_svg(self):
        self.assert_rejected("a" * (mi.MAX_BYTES + 1))

    def test_generated_output_has_no_external_reference(self):
        theme = {
            "canvas": 108,
            "plate": "#10304b",
            "box": 72,
        }
        clean = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
            '<rect width="10" height="10" fill="#ff0000"/></svg>'
        )
        out = mi.normalize_official(clean, "Foo", theme)
        self.assertNotIn('href="http', out)
        self.assertNotIn("url(http", out)
        self.assertNotIn("data:", out)
        self.assertNotIn("<script", out)


class SupplyChainTests(unittest.TestCase):
    def test_no_network_import_in_identity_scripts(self):
        for path in production_files():
            if path.suffix != ".py":
                continue
            text = path.read_text(encoding="utf-8")
            with self.subTest(path=path.name):
                self.assertIsNone(NETWORK_IMPORT.search(text), f"{path}: importa rede")

    def test_no_network_command_in_identity_scripts(self):
        for path in production_files():
            if path.suffix not in {".sh"} and path.name != "Makefile":
                continue
            text = path.read_text(encoding="utf-8")
            with self.subTest(path=path.name):
                self.assertIsNone(NETWORK_SHELL.search(text), f"{path}: comando de rede")

    def test_no_high_signal_secret(self):
        for path in text_files():
            text = path.read_text(encoding="utf-8", errors="ignore")
            for pattern in SECRET_PATTERNS:
                with self.subTest(path=path.name, pattern=pattern.pattern):
                    self.assertIsNone(pattern.search(text), f"{path}: possível segredo")

    def test_installer_stays_inside_home(self):
        text = (CODE / "desktop" / "install.sh").read_text(encoding="utf-8")
        self.assertIn('case "$DEST_REAL" in', text)
        self.assertIn('"$HOME_REAL"/*', text)
        self.assertNotIn("sudo", text.replace("nada de sudo", ""))


class UpstreamChecksumTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._tmp.name)
        (self.root / "README.md").write_text("doc", encoding="utf-8")
        self.logo = self.root / "logo.svg"
        self.logo.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"/>\n',
            encoding="utf-8",
        )
        self.write_sums(f"{self.digest(self.logo)}  logo.svg\n")

    def tearDown(self):
        self._tmp.cleanup()

    @staticmethod
    def digest(path: pathlib.Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def write_sums(self, text: str) -> None:
        (self.root / uc.SUMS_NAME).write_text(text, encoding="utf-8")

    def test_real_upstream_passes(self):
        self.assertGreaterEqual(uc.verify_upstream(), 0)

    def test_matching_checksum_passes(self):
        self.assertEqual(uc.verify_upstream(self.root), 1)

    def test_comment_and_blank_lines_are_ignored(self):
        self.write_sums(f"# cabeçalho\n\n{self.digest(self.logo)}  logo.svg\n")
        self.assertEqual(uc.verify_upstream(self.root), 1)

    def test_rejects_tampered_file(self):
        self.logo.write_text("<svg>trocado</svg>\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            uc.verify_upstream(self.root)

    def test_rejects_missing_sums(self):
        (self.root / uc.SUMS_NAME).unlink()
        with self.assertRaises(ValueError):
            uc.verify_upstream(self.root)

    def test_rejects_unlisted_file(self):
        (self.root / "extra.svg").write_text("<svg/>\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            uc.verify_upstream(self.root)

    def test_rejects_listed_missing_file(self):
        self.write_sums(f"{'0' * 64}  missing.svg\n")
        with self.assertRaises(ValueError):
            uc.verify_upstream(self.root)

    def test_rejects_bad_line(self):
        self.write_sums("nao-e-sha256\n")
        with self.assertRaises(ValueError):
            uc.verify_upstream(self.root)

    def test_rejects_absolute_path(self):
        self.write_sums(f"{'0' * 64}  /etc/passwd\n")
        with self.assertRaises(ValueError):
            uc.verify_upstream(self.root)

    def test_rejects_path_traversal(self):
        self.write_sums(f"{'0' * 64}  ../fora.svg\n")
        with self.assertRaises(ValueError):
            uc.verify_upstream(self.root)

    def test_rejects_duplicate_entry(self):
        digest = self.digest(self.logo)
        self.write_sums(f"{digest}  logo.svg\n{digest}  logo.svg\n")
        with self.assertRaises(ValueError):
            uc.verify_upstream(self.root)

    def test_rejects_symlink(self):
        (self.root / "link.svg").symlink_to(self.logo)
        with self.assertRaises(ValueError):
            uc.verify_upstream(self.root)

    def test_manifest_hook_is_wired_in_the_generator(self):
        self.assertEqual(uc.verify_manifest({"apps": []}), {"apps": []})
        text = (CODE / "desktop" / "make_icon_theme.py").read_text(encoding="utf-8")
        self.assertIn("verify_manifest(load_manifest(manifest_path))", text)


if __name__ == "__main__":
    unittest.main()
