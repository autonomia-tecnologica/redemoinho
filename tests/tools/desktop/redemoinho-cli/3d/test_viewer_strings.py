"""The viewer never shows a missing string: every key the page and the script use exists in i18n/pt-BR.json."""
import json
import re
import unittest
from pathlib import Path

VIEWER = Path(__file__).resolve().parents[5] / "tools" / "desktop" / "redemoinho-cli" / "3d" / "viewer"


class ViewerStringsTest(unittest.TestCase):
    def test_every_used_key_exists(self):
        strings = json.loads((VIEWER / "i18n" / "pt-BR.json").read_text(encoding="utf-8"))
        html = (VIEWER / "index.html").read_text(encoding="utf-8")
        script = (VIEWER / "viewer.js").read_text(encoding="utf-8")
        used = set(re.findall(r'data-t="(\w+)"', html))
        used |= set(re.findall(r"\bS\.(\w+)", script))
        used |= set(re.findall(r"fmt\('(\w+)'", script))
        self.assertTrue(used)
        self.assertEqual(sorted(used - set(strings)), [])

    def test_part_details_show_material_description_and_size(self):
        script = (VIEWER / "viewer.js").read_text(encoding="utf-8")
        for needle in ("userData.material", "userData.group", "userData.description", "S.material", "S.description", "S.size"):
            self.assertIn(needle, script)


if __name__ == "__main__":
    unittest.main()
