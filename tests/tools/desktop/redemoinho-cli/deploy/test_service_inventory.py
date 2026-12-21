"""Inventory of points edited outside a service folder (arch-329): the count can only shrink.

A point is a hand-edited shared file that names the service. A service born with its folder
starts at zero (no baseline entry); moving a service to `service.yaml` removes its points, and
this test then asks to lower the baseline in `inventory_baseline.json`.
"""
import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
BASELINE = Path(__file__).with_name("inventory_baseline.json")
# Shared files where a service used to be declared by hand. Generated files are not listed.
SHARED = (
    "ansible/files/desktop/services.yaml",
    "ansible/files/nas/deploy.example.yaml",
    "ansible/files/nas/etc/nftables.conf",
    "ansible/roles/nas/defaults/main.yml",
    "ansible/roles/nas/tasks/credentials.yml",
    "ansible/roles/nas/tasks/stack.yml",
    "services/nas/authelia/configuration.yml",
    "services/nas/authelia/access_control.yml",
    "extras/media/services.yaml",
    "extras/media/deploy/nas.yaml",
)


def points(service: str) -> list[str]:
    """Shared files that mention `service` as a whole word, plus its docs page."""
    word = re.compile(rf"(?<![\w-]){re.escape(service)}(?![\w-])")
    found = []
    for rel in SHARED:
        path = REPO / rel
        if path.is_file() and word.search(path.read_text(encoding="utf-8", errors="replace")):
            found.append(rel)
    if (REPO / "docs" / "services" / f"{service}.md").is_file():
        found.append(f"docs/services/{service}.md")
    return found


def services() -> list[str]:
    return sorted(p.name for p in (REPO / "services" / "nas").iterdir() if p.is_dir())


def counts() -> dict[str, int]:
    return {name: len(points(name)) for name in services()}


class InventoryTest(unittest.TestCase):
    def test_edited_points_never_grow(self):
        baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
        grew = {n: (c, baseline.get(n, 0)) for n, c in counts().items() if c > baseline.get(n, 0)}
        self.assertEqual(grew, {}, "serviço passou a ser editado em mais lugares (atual, teto): "
                                   "declare no service.yaml da pasta")

    def test_baseline_is_lowered_when_points_shrink(self):
        baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
        now = counts()
        stale = {n: (now.get(n, 0), b) for n, b in baseline.items() if now.get(n, 0) < b}
        self.assertEqual(stale, {}, "baixe o teto em inventory_baseline.json (atual, teto)")


if __name__ == "__main__":
    print(json.dumps(counts(), indent=2, sort_keys=True))
