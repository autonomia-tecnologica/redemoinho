"""Plano do render final em camadas: cortes do projeto, janelas de fundo e pedaços."""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
SCRIPT = ROOT / "tools/desktop/redemoinho-cli/teach/post/render_final.py"
spec = importlib.util.spec_from_file_location("render_final", SCRIPT)
final = importlib.util.module_from_spec(spec)
spec.loader.exec_module(final)

FPS = final.FPS
PROJECT = """<mlt>
  <chain id="vignette"><property name="resource">vinheta.mp4</property></chain>
  <chain id="take"><property name="resource">take.mp4</property></chain>
  <playlist id="playlist0">
    <entry producer="vignette" in="00:00:00.000" out="00:00:03.983"/>
    <entry producer="take" in="00:00:10.000" out="00:00:11.983"/>
    <entry producer="take" in="00:00:20.000" out="00:00:20.983"/>
  </playlist>
</mlt>"""


class RenderFinalTest(unittest.TestCase):
    def cuts(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "p.kdenlive"
            path.write_text(PROJECT, encoding="utf-8")
            return final.project_cuts(path)

    def test_cuts_follow_the_project(self):
        self.assertEqual(self.cuts(), [("vinheta.mp4", 0, 240), ("take.mp4", 600, 120), ("take.mp4", 1200, 60)])

    def test_pieces_cross_a_cut(self):
        self.assertEqual(final.pieces(self.cuts(), 300, 390), [("take.mp4", 660, 60), ("take.mp4", 1200, 30)])

    def test_touching_clips_share_the_backdrop(self):
        events = [{"start": 0, "end": 600, "backdrop": True}, {"start": 600, "end": 900, "backdrop": True},
                  {"start": 2000, "end": 2400, "backdrop": True}]
        self.assertEqual(final.backdrop_windows(events), [[0, 900], [2000, 2400]])

    def test_chunks_cover_the_timeline_without_gaps(self):
        events = [{"start": 600, "end": 1200, "backdrop": True}, {"start": 700, "end": 800},
                  {"start": 3000, "end": 3600}]
        chunks = final.plan_chunks(5000, events)
        self.assertEqual(chunks[0][0], 0)
        self.assertEqual(chunks[-1][1], 5000)
        self.assertEqual([c[0] for c in chunks[1:]], [c[1] for c in chunks[:-1]])
        self.assertEqual([c[2] for c in chunks if c[2]], [(600, 1200)])

    def test_overlapping_cards_are_refused(self):
        with self.assertRaises(SystemExit):
            final.plan_chunks(5000, [{"start": 100, "end": 700}, {"start": 500, "end": 900}])


if __name__ == "__main__":
    unittest.main()


class AnimationGuardTest(unittest.TestCase):
    def anim(self, tmp):
        anim = Path(tmp) / "anim"
        (anim / "clips").mkdir(parents=True)
        (anim / "clips/01-a.webm").write_bytes(b"")
        (anim / "edicao.json").write_text('[{"at": 1, "clip": "01-a"}]', encoding="utf-8")
        return anim

    def test_recusa_render_sem_as_animacoes_da_aula(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(SystemExit, "01-a"):
                final.check_animations(self.anim(tmp), [])

    def test_aceita_quando_todas_entram_ou_a_aula_nao_tem(self):
        with tempfile.TemporaryDirectory() as tmp:
            final.check_animations(self.anim(tmp), [{"clip": "01-a"}])
            final.check_animations(Path(tmp) / "sem-anim", [])


def test_clock_frames_aceita_relogio_e_quadros():
    assert final.clock_frames("00:00:03.983") == 239
    assert final.clock_frames("239") == 239


def test_timeline_seconds_pula_a_vinheta_e_os_cortes():
    import sys
    sys.path.insert(0, str(SCRIPT.parent / "anim"))
    import beats
    cuts = [("vinheta.mp4", 0, 240), ("take.mp4", 600, 120), ("take.mp4", 1200, 60)]  # 4 s + 2 s + 1 s
    assert beats.timeline_seconds(cuts, 10.0) == 4.0           # início do 1º trecho, depois da vinheta
    assert beats.timeline_seconds(cuts, 11.0) == 5.0
    assert beats.timeline_seconds(cuts, 20.5) == 6.5           # 2º trecho: 20 s da gravação
    assert beats.timeline_seconds(cuts, 15.0) is None          # parte cortada


class GradePresetTest(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(ROOT / "tools/desktop/redemoinho-cli/teach/post"))
        import grade
        self.grade = grade

    def test_lut_medida_e_valida(self):
        lines = [l for l in self.grade.lut_path().read_text(encoding="utf-8").splitlines() if not l.startswith("#")]
        size = int(lines[0].removeprefix("LUT_3D_SIZE "))
        values = [float(v) for line in lines[1:] for v in line.split()]
        self.assertEqual(len(values), 3 * size ** 3)
        self.assertTrue(all(0 <= v <= 1 for v in values))

    def test_cadeia_tem_os_filtros_do_preset(self):
        chain = self.grade.filter_chain()
        for part in ("format=gbrp16le", "lut3d=", "interp=tetrahedral", "d=error_diffusion", "unsharp"):
            self.assertIn(part, chain)
        self.assertTrue(chain.endswith(","))
