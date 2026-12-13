"""The `basis` of a recommendation (redemoinho_cli/features/backlog/spec.py, model.py, tui/text.py).

A decision or review that recommends an option should say which founding document supports it and
which excerpt: `basis`. The field is optional, so session files written before it stay valid; `--check`
warns (it does not refuse yet) when a recommendation has no `basis`, and both the screen and `--plain`
show it next to the recommendation.
"""
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from redemoinho_cli.features.backlog import model as sessions  # noqa: E402
from redemoinho_cli.features.backlog import runner as core  # noqa: E402
from redemoinho_cli.features.backlog.tui import text  # noqa: E402
from session_fixtures import SessionFixture, write_spec  # noqa: E402


def decision(key, **extra):
    return dict({"kind": "decision", "key": key, "question": f"{key}?", "options": ["sim", "nao"]}, **extra)


def review(key, **extra):
    return dict({"kind": "review", "key": key, "question": f"Revisar {key}", "paths": ["src/"]}, **extra)


def spec3(*items):
    return {"schema": 3, "title": "Basis", "session": "basis-1", "queue": list(items)}


class BasisParseTest(unittest.TestCase):
    def test_decision_and_review_keep_their_basis(self):
        spec = core.parse(spec3(
            decision("modo", recommended="sim", basis="ARCH.md: decisão do dono."),
            review("diff", recommended="aprovar", basis="MANIFESTO.md: o dono aprova.")))
        self.assertEqual(spec["decisions"][0]["basis"], "ARCH.md: decisão do dono.")
        self.assertEqual(spec["decisions"][1]["basis"], "MANIFESTO.md: o dono aprova.")

    def test_basis_is_optional_so_old_files_stay_valid(self):
        spec = core.parse(spec3(decision("modo", recommended="sim")))
        self.assertEqual(spec["decisions"][0]["basis"], "")

    def test_basis_must_be_text(self):
        for value in (3, ["ARCH.md"], {"doc": "ARCH.md"}):
            with self.subTest(value=value), self.assertRaises(core.SpecError):
                core.parse(spec3(decision("modo", basis=value)))

    def test_schema_2_accepts_basis_too(self):
        spec = core.parse({"schema": 2, "title": "Antigo", "session": "antigo-1",
                           "decisions": [{"key": "modo", "question": "?", "recommended": "sim",
                                          "options": ["sim", "nao"], "basis": "README.md: o contrato."}]})
        self.assertEqual(spec["decisions"][0]["basis"], "README.md: o contrato.")


class BasisCheckTest(SessionFixture):
    def run_check(self, data):
        write_spec(self.path, data)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = sessions.check(self.path)
        return code, out.getvalue() + err.getvalue()

    def test_recommendation_without_basis_warns_but_the_file_is_valid(self):
        code, shown = self.run_check(spec3(
            decision("com_base", recommended="sim", basis="ARCH.md: o trecho."),
            decision("sem_base", recommended="nao")))
        self.assertEqual(code, 0)
        self.assertIn("Sessão válida", shown)
        self.assertNotIn("Aviso: com_base", shown)      # the one with basis raises no warning
        self.assertIn("Aviso: sem_base", shown)
        self.assertEqual(shown.count("sem `basis`"), 1)

    def test_review_recommendation_without_basis_warns_too(self):
        code, shown = self.run_check(spec3(review("diff", recommended="aprovar")))
        self.assertEqual(code, 0)
        self.assertIn("diff", shown)
        self.assertIn("sem `basis`", shown)

    def test_every_recommendation_with_basis_passes_without_warning(self):
        code, shown = self.run_check(spec3(
            decision("modo", recommended="sim", basis="ARCH.md: o trecho."),
            review("diff", recommended="aprovar", basis="MANIFESTO.md: o dono aprova.")))
        self.assertEqual(code, 0)
        self.assertNotIn("Aviso", shown)


class BasisScreenTest(SessionFixture):
    def state(self, *items):
        return core.state(core.parse(spec3(*items)), self.dir)

    def test_plain_shows_the_basis_next_to_the_recommendation(self):
        spec = core.parse(spec3(
            decision("modo", recommended="sim", basis="ARCH.md: o trecho que sustenta."),
            review("diff", recommended="aprovar", basis="MANIFESTO.md: o dono aprova."),
            decision("sem_base", recommended="nao")))
        entry = sessions.Entry(self.path, state=core.state(spec, self.dir))
        shown = sessions.plain_text([entry])
        self.assertIn("recomendado: sim · fundamento: ARCH.md: o trecho que sustenta.", shown)
        self.assertIn("recomendado: aprovar · fundamento: MANIFESTO.md: o dono aprova.", shown)
        self.assertIn("recomendado: nao", shown)
        self.assertEqual(shown.count("· fundamento:"), 2)

    def test_the_screen_text_shows_the_basis_under_the_recommendation(self):
        state = self.state(decision("modo", recommended="sim", basis="ARCH.md: o trecho."))
        item = next(d for d in state["decisions"] if d["key"] == "modo")
        shown = "".join(part[0] for part in text.decision_parts(item, state))
        self.assertIn("Recomendado: sim", shown)
        self.assertIn("Fundamento: ARCH.md: o trecho.", shown)

    def test_the_screen_text_omits_the_basis_when_there_is_none(self):
        state = self.state(decision("modo", recommended="sim"))
        item = next(d for d in state["decisions"] if d["key"] == "modo")
        shown = "".join(part[0] for part in text.decision_parts(item, state))
        self.assertIn("Recomendado: sim", shown)
        self.assertNotIn("Fundamento:", shown)


if __name__ == "__main__":
    unittest.main()
