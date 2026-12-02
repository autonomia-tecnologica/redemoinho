"""Testes do snapshot do Kvaesitso do A17.

Rodar: python3 -m unittest discover -s brand/android/tests -p 'test_*.py'
Sem aparelho, sem rede: só o arquivo versionado em brand/android/kvaesitso/.
"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import unittest
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ANDROID = ROOT / "brand" / "android"
SNAPSHOT = ANDROID / "kvaesitso" / "a17.kvaesitso"
sys.path.insert(0, str(ANDROID))

import kvaesitso_backup as kb  # noqa: E402

ICON_PACK = "stream.redemoinho.iconpack"
REQUIRED_ENTRIES = {
    "meta",
    "settings.json",
    "favorites.0000",
    "widgets2.0000",
    "searchactions.0000",
}
ICON_KEYS = ("iconsPack", "iconsPackThemed", "iconsThemed")


def read_json(archive: zipfile.ZipFile, name: str):
    return json.loads(archive.read(name).decode("utf-8"))


class SnapshotArchiveTests(unittest.TestCase):
    def test_snapshot_exists(self):
        self.assertTrue(SNAPSHOT.is_file(), f"snapshot ausente: {SNAPSHOT}")

    def test_zip_is_valid_and_complete(self):
        with zipfile.ZipFile(SNAPSHOT) as archive:
            self.assertIsNone(archive.testzip(), "entrada corrompida no snapshot")
            names = archive.namelist()
            self.assertEqual(len(names), len(set(names)), "entrada duplicada no snapshot")
            self.assertTrue(REQUIRED_ENTRIES <= set(names), sorted(names))
            for name in REQUIRED_ENTRIES - {"meta"}:
                with self.subTest(entry=name):
                    self.assertTrue(archive.read(name), f"entrada vazia: {name}")

    def test_settings_use_the_redemoinho_icon_pack(self):
        with zipfile.ZipFile(SNAPSHOT) as archive:
            settings = read_json(archive, "settings.json")
        self.assertIsInstance(settings, dict)
        self.assertEqual(settings["schemaVersion"], 6)
        self.assertEqual(settings["iconsPack"], ICON_PACK)
        self.assertIs(settings["iconsPackThemed"], True)
        self.assertIs(settings["iconsThemed"], True)

    def test_meta_names_the_device_and_launcher_version(self):
        with zipfile.ZipFile(SNAPSHOT) as archive:
            meta = read_json(archive, "meta")
        self.assertIsInstance(meta, dict)
        self.assertEqual(meta["device"], "SM-A175F")
        self.assertEqual(meta["format"], "1.9")
        self.assertTrue(meta["versionName"].startswith("1.41."))
        self.assertIsInstance(meta["timestamp"], int)
        self.assertGreater(meta["timestamp"], 0)

    def test_favorites_and_widgets_are_json_lists(self):
        with zipfile.ZipFile(SNAPSHOT) as archive:
            favorites = read_json(archive, "favorites.0000")
            widgets = read_json(archive, "widgets2.0000")
        self.assertIsInstance(favorites, list)
        self.assertIsInstance(widgets, list)
        self.assertGreater(len(favorites), 0, "snapshot sem favoritos")
        self.assertGreater(len(widgets), 0, "snapshot sem widgets")
        self.assertTrue(any(item.get("type") == "app" for item in favorites))


class SnapshotPatchTests(unittest.TestCase):
    def test_patch_changes_only_the_three_icon_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = pathlib.Path(tmp) / "patched.kvaesitso"
            kb.patch_backup(SNAPSHOT, output)

            with zipfile.ZipFile(SNAPSHOT) as original, \
                    zipfile.ZipFile(output) as patched:
                self.assertEqual(
                    [info.filename for info in patched.infolist()],
                    [info.filename for info in original.infolist()],
                )
                for info in original.infolist():
                    if info.filename == "settings.json":
                        continue
                    with self.subTest(entry=info.filename):
                        self.assertEqual(
                            patched.read(info.filename),
                            original.read(info.filename),
                        )

                before = read_json(original, "settings.json")
                after = read_json(patched, "settings.json")

        self.assertEqual(after["iconsPack"], ICON_PACK)
        self.assertIs(after["iconsPackThemed"], True)
        self.assertIs(after["iconsThemed"], True)
        for key in set(before) | set(after):
            if key in ICON_KEYS:
                continue
            with self.subTest(key=key):
                self.assertEqual(after.get(key), before.get(key))

    def test_patched_snapshot_is_a_noop_for_the_icon_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = pathlib.Path(tmp) / "patched.kvaesitso"
            kb.patch_backup(SNAPSHOT, output)
            with zipfile.ZipFile(output) as archive:
                patched = read_json(archive, "settings.json")
        with zipfile.ZipFile(SNAPSHOT) as archive:
            original = read_json(archive, "settings.json")
        for key in ICON_KEYS:
            with self.subTest(key=key):
                self.assertEqual(patched[key], original[key])


if __name__ == "__main__":
    unittest.main()
