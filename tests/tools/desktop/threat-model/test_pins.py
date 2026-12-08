"""The deps file is the single pin: approved, fixed release URL, sha256 and one version."""

from __future__ import annotations

import unittest

from helpers import REPO, deps_text

from threatmodel.pins import PinError, load_pins, parse_pins

SHA = "a" * 64


class ParsePins(unittest.TestCase):
    def test_valid_file(self):
        pins = parse_pins(deps_text(SHA))
        self.assertEqual(len(pins), 1)
        self.assertEqual(pins[0].domain, "minimal-attack")
        self.assertEqual(pins[0].version, "v20.1")
        self.assertEqual(pins[0].sha256, SHA)

    def test_refuses_without_approval(self):
        with self.assertRaisesRegex(PinError, "aprovado"):
            parse_pins(deps_text(SHA, approved=False))

    def test_refuses_url_outside_the_release(self):
        text = deps_text(SHA).replace("releases/download/v20.1", "raw/master")
        with self.assertRaisesRegex(PinError, "URL"):
            parse_pins(text)

    def test_refuses_short_hash(self):
        with self.assertRaisesRegex(PinError, "formato"):
            parse_pins(deps_text("abc"))

    def test_refuses_mixed_versions(self):
        text = deps_text(SHA) + deps_text(SHA, version="v19.0", name="mobile-attack.json")
        with self.assertRaisesRegex(PinError, "mesma versão"):
            parse_pins(text)

    def test_refuses_duplicate(self):
        with self.assertRaisesRegex(PinError, "mais de uma vez"):
            parse_pins(deps_text(SHA) + deps_text(SHA))


class RepoPins(unittest.TestCase):
    def test_repo_deps_file_pins_both_matrices_at_the_decided_release(self):
        pins = load_pins(REPO / "deps" / "pins" / "mitre-attack.txt")
        self.assertEqual([p.name for p in pins], ["enterprise-attack.json", "mobile-attack.json"])
        self.assertEqual({p.version for p in pins}, {"v20.1"})


if __name__ == "__main__":
    unittest.main()
