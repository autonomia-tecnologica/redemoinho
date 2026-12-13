"""`decisions_seal`: the idealizer's public seal and the switch that requires approval."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
sys.path.insert(0, str(ROOT))
from redemoinho_cli.features.decisions import records as core  # noqa: E402
from redemoinho_cli.features.decisions import seal  # noqa: E402


def decision(identifier, fingerprint="abc"):
    return core.Decision(identifier, "t", "harness", "rule", "decided", None, "texto", None, {},
                         None, None, None, "harness.jsonl", 1, fingerprint)


class SealTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.reviews = Path(folder.name) / "reviews.jsonl"

    def config(self, **values):
        (self.reviews.parent / "config.json").write_text(json.dumps(values), encoding="utf-8")

    def test_without_config_pending_still_counts_and_nothing_is_sealed(self):
        found = core.attach_reviews([decision("a")], {}, self.reviews)
        self.assertEqual(core.in_force(found), found)
        self.assertFalse(seal.sync(self.reviews, found[0], True))
        self.assertEqual(seal.seals(self.reviews), {})

    def test_required_approval_leaves_pending_and_changed_out(self):
        self.config(require_approval=True)
        reviews = {"b": core.Review(core.APPROVED, None, "abc"),
                   "c": core.Review(core.APPROVED, None, "old")}
        found = core.attach_reviews([decision(name) for name in "abc"], reviews, self.reviews)
        self.assertEqual([item.id for item in core.in_force(found)], ["b"])

    def test_the_seal_informs_without_approving_and_drops_on_change_or_rejection(self):
        self.config(idealizer=True, require_approval=True)
        self.assertTrue(seal.sync(self.reviews, decision("a"), True))
        found = core.attach_reviews([decision("a")], {}, self.reviews)
        self.assertTrue(found[0].endorsed)
        self.assertEqual(core.in_force(found), [])
        changed = core.attach_reviews([decision("a", "new")], {}, self.reviews)
        self.assertFalse(changed[0].endorsed)
        seal.sync(self.reviews, found[0], False)
        self.assertEqual(seal.seals(self.reviews), {})


if __name__ == "__main__":
    unittest.main()
