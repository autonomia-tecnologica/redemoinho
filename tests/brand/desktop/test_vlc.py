"""Testes do install_vlc.py e do fragmento vlcrc do make_theme.py.

Rodar: python3 -m unittest discover -s tests/brand/desktop -p 'test_*.py'
"""
from __future__ import annotations

import copy
import pathlib
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CODE = ROOT / "apps" / "brand-generator"
sys.path.insert(0, str(CODE))

from desktop import install_vlc  # noqa: E402
from theme import make_theme as mt  # noqa: E402

SCRIPT = CODE / "desktop" / "install_vlc.py"
TOKENS = mt.load_tokens(ROOT / "brand/tokens.json")

FRAGMENT = """# Gerado por apps/brand-generator/theme/make_theme.py a partir de brand/tokens.json; não editar à mão.
# Aplicado por apps/brand-generator/desktop/install_vlc.py no vlcrc (~/.config/vlc/vlcrc).

[qt] # Qt interface
qt-dark-palette=0
qt-slider-colours=29;95;138;42;127;176;95;182;224;143;208;240
"""

CURRENT_NO_QT = """# vlcrc local
volume=512

[core]
metadata-network-access=0
"""

CURRENT_WITH_QT = """# vlcrc local
volume=512

[core]
metadata-network-access=0

[qt] # Qt interface
# comentário do usuário
qt-dark-palette=1
qt-slider-colours=255;0;0;255;0;0;255;0;0;255;0;0
qt-system-tray=1

[audio]
volume-step=5
"""


class GeneratorTests(unittest.TestCase):
    def test_slider_has_twelve_channels_from_four_stops(self):
        text = mt.vlc_config(TOKENS)
        self.assertIn("[qt] # Qt interface", text)
        self.assertIn("qt-dark-palette=0", text)
        self.assertIn(
            "qt-slider-colours=29;95;138;42;127;176;95;182;224;143;208;240",
            text,
        )
        stops = TOKENS["platform"]["vlc"]["slider"]
        self.assertEqual(len(stops), 4)
        self.assertEqual(
            [mt.hex_rgb(stop) for stop in stops],
            [(29, 95, 138), (42, 127, 176), (95, 182, 224), (143, 208, 240)],
        )

    def test_fragment_is_marked_generated(self):
        text = mt.vlc_config(TOKENS)
        self.assertIn(mt.HEADER, text)
        self.assertIn("install_vlc.py", text)

    def test_wrong_number_of_stops_fails(self):
        tokens = copy.deepcopy(TOKENS)
        tokens["platform"]["vlc"]["slider"] = tokens["platform"]["vlc"]["slider"][:3]
        with self.assertRaises(ValueError):
            mt.vlc_config(tokens)

    def test_non_hex_stop_fails(self):
        tokens = copy.deepcopy(TOKENS)
        tokens["platform"]["vlc"]["slider"][0] = "#12345"
        with self.assertRaises(ValueError):
            mt.vlc_config(tokens)


class MergeTests(unittest.TestCase):
    def test_without_qt_appends_the_section_and_preserves_the_rest(self):
        merged = install_vlc.merge(FRAGMENT, CURRENT_NO_QT)
        for chunk in ("# vlcrc local", "volume=512", "[core]",
                      "metadata-network-access=0"):
            with self.subTest(chunk=chunk):
                self.assertIn(chunk, merged)
        self.assertIn("[qt]\n", merged)
        self.assertIn("qt-dark-palette=0\n", merged)
        self.assertIn(
            "qt-slider-colours=29;95;138;42;127;176;95;182;224;143;208;240\n",
            merged,
        )

    def test_replaces_only_the_fragment_keys_inside_qt(self):
        merged = install_vlc.merge(FRAGMENT, CURRENT_WITH_QT)
        self.assertIn("qt-dark-palette=0\n", merged)
        self.assertIn(
            "qt-slider-colours=29;95;138;42;127;176;95;182;224;143;208;240\n",
            merged,
        )
        self.assertNotIn("qt-dark-palette=1", merged)
        self.assertNotIn("255;0;0;255;0;0;255;0;0;255;0;0", merged)
        # O resto da seção, as outras seções e os comentários ficam intactos.
        for chunk in ("# vlcrc local", "volume=512", "[core]",
                      "metadata-network-access=0", "[qt] # Qt interface",
                      "# comentário do usuário", "qt-system-tray=1",
                      "[audio]", "volume-step=5"):
            with self.subTest(chunk=chunk):
                self.assertIn(chunk, merged)

    def test_comment_key_does_not_count_as_active(self):
        current = "[qt] # Qt interface\n#qt-dark-palette=1\n"
        merged = install_vlc.merge(FRAGMENT, current)
        self.assertIn("#qt-dark-palette=1\n", merged)
        self.assertIn("\nqt-dark-palette=0\n", merged)

    def test_missing_key_is_inserted_at_the_end_of_the_section(self):
        current = "[qt] # Qt interface\nqt-system-tray=1\n\n[audio]\nvolume-step=5\n"
        merged = install_vlc.merge(FRAGMENT, current)
        self.assertIn(
            "qt-system-tray=1\n"
            "qt-dark-palette=0\n"
            "qt-slider-colours=29;95;138;42;127;176;95;182;224;143;208;240\n"
            "\n[audio]\n",
            merged,
        )

    def test_is_idempotent(self):
        for current in (CURRENT_NO_QT, CURRENT_WITH_QT):
            with self.subTest(current=current[:20]):
                once = install_vlc.merge(FRAGMENT, current)
                self.assertEqual(install_vlc.merge(FRAGMENT, once), once)

    def test_empty_current_keeps_only_the_fragment(self):
        merged = install_vlc.merge(FRAGMENT, "")
        self.assertTrue(merged.startswith("[qt]\n"))
        self.assertIn("qt-dark-palette=0\n", merged)
        self.assertIn("qt-slider-colours=29;95;138;", merged)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        self.fragment = self.dir / "fragment.conf"
        self.fragment.write_text(FRAGMENT, encoding="utf-8")
        self.target = self.dir / "vlc" / "vlcrc"

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--fragment", str(self.fragment),
             "--target", str(self.target), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_check_fails_when_missing_or_different(self):
        missing = self.run_cli("--check")
        self.assertEqual(missing.returncode, 1)
        self.assertIn("falta", missing.stderr)
        self.assertFalse(self.target.exists())

        self.target.parent.mkdir(parents=True)
        self.target.write_text(CURRENT_WITH_QT, encoding="utf-8")
        different = self.run_cli("--check")
        self.assertEqual(different.returncode, 1)
        self.assertIn("difere", different.stderr)

    def test_apply_creates_file_and_dir_then_becomes_idempotent(self):
        expected = install_vlc.merge(FRAGMENT, "")

        first = self.run_cli()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(self.target.read_text(encoding="utf-8"), expected)
        self.assertFalse(
            self.target.with_name(self.target.name + install_vlc.BACKUP_SUFFIX).exists()
        )
        self.assertEqual(self.run_cli("--check").returncode, 0)

        second = self.run_cli()
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn("já está atualizado", second.stdout)
        self.assertEqual(self.target.read_text(encoding="utf-8"), expected)

    def test_apply_writes_backup_and_preserves_the_original(self):
        self.target.parent.mkdir(parents=True)
        self.target.write_text(CURRENT_WITH_QT, encoding="utf-8")
        expected = install_vlc.merge(FRAGMENT, CURRENT_WITH_QT)

        first = self.run_cli()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(self.target.read_text(encoding="utf-8"), expected)
        backup = self.target.with_name(self.target.name + install_vlc.BACKUP_SUFFIX)
        self.assertEqual(backup.read_text(encoding="utf-8"), CURRENT_WITH_QT)
        self.assertEqual(self.run_cli("--check").returncode, 0)

    def test_dry_run_prints_and_does_not_write(self):
        dry = self.run_cli("--dry-run")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertEqual(dry.stdout, install_vlc.merge(FRAGMENT, ""))
        self.assertFalse(self.target.exists())


if __name__ == "__main__":
    unittest.main()
