"""O render das cenas é determinístico: relógio e sorteio do navegador são recusados."""
import importlib.util
import unittest
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
ANIM = ROOT / "tools/desktop/redemoinho-cli/teach/post/anim"
spec = importlib.util.spec_from_file_location("anim_render", ANIM / "render.py")
anim = importlib.util.module_from_spec(spec)
spec.loader.exec_module(anim)


class AnimTest(unittest.TestCase):
    def test_clock_and_luck_are_refused(self):
        for source in ("x = Math.random()", "Date.now()", "new Date()", "performance.now()"):
            with self.subTest(source), self.assertRaises(SystemExit):
                anim.check_scenes(source)

    def test_seeded_scene_passes(self):
        source = "const r = rnd(7); SCENES['a'] = { dur: 1, draw(t) { dot(r(), t, 2, C.gold); } };"
        self.assertEqual(anim.check_scenes(source), source)

    def test_engine_and_assets_are_deterministic_and_present(self):
        anim.check_scenes(anim.ENGINE.read_text(encoding="utf-8"))
        self.assertTrue(anim.FONT.is_file())
        self.assertTrue((ANIM.parents[1] / "assets/interlude-at-dark.png").is_file())


if __name__ == "__main__":
    unittest.main()
