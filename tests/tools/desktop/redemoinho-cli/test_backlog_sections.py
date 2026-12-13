"""The two task tabs of `redemoinho backlog`: `## Refinadas` and `## A refinar`.

The split follows the file section, not the item's `Status:`: an item under `## A refinar` with
`Status: ready` is still unrefined.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from redemoinho_cli.features.backlog import view  # noqa: E402


class SplitTasksTest(unittest.TestCase):
    def test_splits_by_file_section_not_by_status(self):
        items = [
            {"id": 1, "section": "ready", "status": "ready"},
            {"id": 2, "section": "refine", "status": "ready"},
            {"id": 3, "section": "refine", "status": "blocked"},
        ]
        refined, unrefined = view.split_tasks(items)
        self.assertEqual([i["id"] for i in refined], [1])
        self.assertEqual([i["id"] for i in unrefined], [2, 3])

    def test_empty_has_two_empty_lists(self):
        self.assertEqual(view.split_tasks([]), ([], []))


if __name__ == "__main__":
    unittest.main()
