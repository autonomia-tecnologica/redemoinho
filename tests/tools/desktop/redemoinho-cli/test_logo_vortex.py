"""The swirl of `redemoinho logo` leaves the logo exactly where it started."""

import sys
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[4] / "tools/desktop/redemoinho-cli"
sys.path.insert(0, str(CLI))

from redemoinho_cli.app import banner, vortex  # noqa: E402


class Vortex(unittest.TestCase):
    def test_starts_and_ends_on_the_logo(self):
        dots = vortex.dots(banner.logo_lines())
        for progress in (0.0, 1.0):
            art, deep = vortex.warp(banner.logo_lines(), progress)
            self.assertEqual(vortex.dots(art), dots)
            self.assertEqual(max(map(max, deep)), 0.0)

    def test_moves_in_between_inside_the_same_grid(self):
        lines = banner.logo_lines()
        art, _ = vortex.warp(lines, 0.5)
        self.assertNotEqual(vortex.dots(art), vortex.dots(lines))
        self.assertEqual(len(art), len(lines))


if __name__ == "__main__":
    unittest.main()
