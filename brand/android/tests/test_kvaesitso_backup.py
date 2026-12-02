"""Testes do patch do backup do Kvaesitso.

Rodar: python3 -m unittest discover -s brand/android/tests -p 'test_*.py'
"""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
import warnings
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ANDROID = ROOT / "brand" / "android"
sys.path.insert(0, str(ANDROID))

import kvaesitso_backup as kb  # noqa: E402

STAMP = (2026, 11, 30, 0, 0, 0)
SETTINGS = {
    "schemaVersion": 6,
    "iconsPack": None,
    "iconsPackThemed": False,
    "iconsThemed": False,
    "theme": "dark",
    "search": {"provider": "default", "showHistory": True},
    "grid": {"columns": 4, "rows": 6},
}
EXTRA_ENTRIES = (
    ("favorites.0000", b'{"items":["apps","alertas"]}'),
    ("widgets2.0000", b"\x00\x01widget-bytes\xff"),
    ("icons/", b""),
    ("icons/cache.bin", bytes(range(256))),
)


def write_backup(path: pathlib.Path, settings=SETTINGS, *,
                 settings_entries: int = 1, comment: bytes = b"kvaesitso",
                 extras=EXTRA_ENTRIES) -> pathlib.Path:
    """Cria um ZIP sintético no formato do backup exportado."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.comment = comment
        meta = zipfile.ZipInfo("meta", STAMP)
        archive.writestr(meta, b'{"schemaVersion":6,"generator":"teste"}')
        if settings is not None:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                for _ in range(settings_entries):
                    name = "settings.json"
                    info = zipfile.ZipInfo(name, STAMP)
                    info.compress_type = zipfile.ZIP_DEFLATED
                    archive.writestr(info, json.dumps(settings).encode("utf-8"))
        for name, data in extras:
            info = zipfile.ZipInfo(name, STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
    return path


def run_main(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = kb.main(list(args))
    return code, out.getvalue(), err.getvalue()


def settings_from(path: pathlib.Path) -> dict:
    with zipfile.ZipFile(path) as archive:
        return json.loads(archive.read("settings.json"))


class PatchSettingsTests(unittest.TestCase):
    def test_only_the_three_icon_keys_change(self):
        patched = kb.patch_settings(SETTINGS)
        self.assertEqual(patched["iconsPack"], kb.DEFAULT_ICON_PACK)
        self.assertTrue(patched["iconsPackThemed"])
        self.assertTrue(patched["iconsThemed"])
        for key, value in SETTINGS.items():
            with self.subTest(key=key):
                if key in ("iconsPack", "iconsPackThemed", "iconsThemed"):
                    continue
                self.assertEqual(patched[key], value)

    def test_does_not_mutate_the_input(self):
        before = json.loads(json.dumps(SETTINGS))
        kb.patch_settings(SETTINGS, icon_pack="x.y", themed=False)
        self.assertEqual(SETTINGS, before)

    def test_custom_pack_and_unthemed(self):
        patched = kb.patch_settings(SETTINGS, icon_pack="org.example.pack", themed=False)
        self.assertEqual(patched["iconsPack"], "org.example.pack")
        self.assertIs(patched["iconsPackThemed"], False)
        self.assertIs(patched["iconsThemed"], False)


class PatchBackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.source = write_backup(self.root / "entrada.kvaesitso")
        self.output = self.root / "saida.kvaesitso"

    def tearDown(self):
        self.tmp.cleanup()

    def test_preserves_entries_order_meta_and_favorites(self):
        kb.patch_backup(self.source, self.output)
        with zipfile.ZipFile(self.source) as original, zipfile.ZipFile(self.output) as patched:
            self.assertEqual(
                [info.filename for info in patched.infolist()],
                [info.filename for info in original.infolist()],
            )
            self.assertEqual(patched.comment, original.comment)
            for info in original.infolist():
                if info.filename == "settings.json":
                    continue
                with self.subTest(entry=info.filename):
                    self.assertEqual(
                        patched.read(info.filename),
                        original.read(info.filename),
                    )
        favorites = dict(EXTRA_ENTRIES)["favorites.0000"]
        with zipfile.ZipFile(self.output) as patched:
            self.assertEqual(patched.read("favorites.0000"), favorites)
            self.assertEqual(patched.read("meta"), b'{"schemaVersion":6,"generator":"teste"}')

    def test_settings_json_stays_valid_and_keeps_other_keys(self):
        kb.patch_backup(self.source, self.output)
        patched = settings_from(self.output)
        self.assertIsInstance(patched, dict)
        self.assertEqual(patched["schemaVersion"], 6)
        self.assertEqual(patched["iconsPack"], kb.DEFAULT_ICON_PACK)
        self.assertIs(patched["iconsPackThemed"], True)
        self.assertIs(patched["iconsThemed"], True)
        for key in ("theme", "search", "grid"):
            with self.subTest(key=key):
                self.assertEqual(patched[key], SETTINGS[key])

    def test_no_themed_turns_both_keys_off(self):
        kb.patch_backup(self.source, self.output, themed=False)
        patched = settings_from(self.output)
        self.assertIs(patched["iconsPackThemed"], False)
        self.assertIs(patched["iconsThemed"], False)
        self.assertEqual(patched["iconsPack"], kb.DEFAULT_ICON_PACK)

    def test_custom_icon_pack(self):
        kb.patch_backup(self.source, self.output, icon_pack="org.example.pack")
        self.assertEqual(settings_from(self.output)["iconsPack"], "org.example.pack")

    def test_is_idempotent(self):
        kb.patch_backup(self.source, self.output)
        again = self.root / "de-novo.kvaesitso"
        kb.patch_backup(self.output, again)
        self.assertEqual(self.output.read_bytes(), again.read_bytes())

    def test_patch_is_deterministic(self):
        another = self.root / "outro.kvaesitso"
        kb.patch_backup(self.source, self.output)
        kb.patch_backup(self.source, another)
        self.assertEqual(self.output.read_bytes(), another.read_bytes())

    def test_missing_settings_fails_and_writes_nothing(self):
        source = write_backup(self.root / "sem-settings.kvaesitso", settings=None)
        with self.assertRaises(kb.BackupError) as caught:
            kb.patch_backup(source, self.output)
        self.assertIn("settings.json", str(caught.exception))
        self.assertFalse(self.output.exists())

    def test_duplicate_settings_fails(self):
        source = write_backup(self.root / "duplicado.kvaesitso", settings_entries=2)
        with self.assertRaises(kb.BackupError) as caught:
            kb.patch_backup(source, self.output)
        self.assertIn("settings", str(caught.exception))
        self.assertFalse(self.output.exists())

    def test_refuses_to_overwrite_the_input(self):
        before = self.source.read_bytes()
        with self.assertRaises(kb.BackupError) as caught:
            kb.patch_backup(self.source, self.source)
        self.assertIn("sobrescrever", str(caught.exception))
        self.assertEqual(self.source.read_bytes(), before)

    def test_refuses_non_zip(self):
        source = self.root / "texto.kvaesitso"
        source.write_text("não é zip", encoding="utf-8")
        with self.assertRaises(kb.BackupError) as caught:
            kb.patch_backup(source, self.output)
        self.assertIn("ZIP", str(caught.exception))

    def test_refuses_non_object_settings(self):
        source = write_backup(self.root / "lista.kvaesitso", settings=["a", "b"])
        with self.assertRaises(kb.BackupError) as caught:
            kb.patch_backup(source, self.output)
        self.assertIn("objeto JSON", str(caught.exception))

    def test_refuses_invalid_json(self):
        source = self.root / "json.kvaesitso"
        with zipfile.ZipFile(source, "w") as archive:
            archive.writestr("settings.json", b"{ nao e json")
        with self.assertRaises(kb.BackupError) as caught:
            kb.patch_backup(source, self.output)
        self.assertIn("JSON", str(caught.exception))

    def test_missing_input(self):
        with self.assertRaises(kb.BackupError) as caught:
            kb.patch_backup(self.root / "nao-existe.kvaesitso", self.output)
        self.assertIn("não encontrada", str(caught.exception))


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.source = write_backup(self.root / "entrada.kvaesitso")
        self.output = self.root / "saida.kvaesitso"

    def tearDown(self):
        self.tmp.cleanup()

    def test_patch_default(self):
        code, out, err = run_main(str(self.source), str(self.output))
        self.assertEqual(code, 0, err)
        self.assertIn("backup corrigido", out)
        self.assertIn(kb.DEFAULT_ICON_PACK, out)
        patched = settings_from(self.output)
        self.assertEqual(patched["iconsPack"], kb.DEFAULT_ICON_PACK)
        self.assertIs(patched["iconsThemed"], True)

    def test_patch_no_themed(self):
        code, _, err = run_main(str(self.source), str(self.output), "--no-themed")
        self.assertEqual(code, 0, err)
        self.assertIs(settings_from(self.output)["iconsThemed"], False)

    def test_missing_settings_returns_nonzero_with_message(self):
        source = write_backup(self.root / "sem-settings.kvaesitso", settings=None)
        code, _, err = run_main(str(source), str(self.output))
        self.assertNotEqual(code, 0)
        self.assertIn("settings.json", err)
        self.assertFalse(self.output.exists())

    def test_same_path_returns_nonzero(self):
        code, _, err = run_main(str(self.source), str(self.source))
        self.assertNotEqual(code, 0)
        self.assertIn("sobrescrever", err)

    def test_help_exits_zero(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as caught:
            kb.main(["--help"])
        self.assertEqual(caught.exception.code, 0)
        self.assertIn("ENTRADA", out.getvalue().upper())

    def test_empty_icon_pack_is_a_usage_error(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as caught:
            kb.main([str(self.source), str(self.output), "--icon-pack", " "])
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("--icon-pack", err.getvalue())


if __name__ == "__main__":
    unittest.main()
