"""Pure state rules (redemoinho_cli/features/backlog/state.py): what `--wait` reports for a state dict, no file and no clock."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"))
from redemoinho_cli.features.backlog import state as ps  # noqa: E402


def task(name, result=None, needs=None, danger=False, tolerate=False):
    return {"name": name, "needs": needs, "danger": danger, "tolerate_failure": tolerate,
            "blocked": False, "result": result}


def ok(at="2000-01-01T00:00:00Z"):
    return {"at": at, "exit": 0, "ok": True}


def bad(at="2000-01-01T00:00:00Z", code=3):
    return {"at": at, "exit": code, "ok": False}


def decision(key, answer=None, risk="normal"):
    return {"key": key, "answer": answer, "risk": risk}


def state(decisions=(), tasks=()):
    return {"decisions": list(decisions), "tasks": list(tasks)}


class SessionEventTest(unittest.TestCase):
    def test_nothing_happened_yet_is_none(self):
        s = state([decision("modo")], [task("eco")])
        self.assertIsNone(ps.session_event(s, {}))

    def test_a_failed_task_comes_first_and_names_the_task(self):
        s = state([decision("modo", "agora")], [task("eco", bad()), task("outra", ok())])
        self.assertEqual(ps.session_event(s, {}), ("failed", "eco"))

    def test_a_failed_task_wins_over_a_new_answer(self):
        s = state([decision("modo", "agora")], [task("eco", bad())])
        self.assertEqual(ps.session_event(s, {"modo": None}), ("failed", "eco"))

    def test_a_tolerated_failure_is_not_an_event_but_is_not_ok_either(self):
        s = state([], [task("eco", bad(), tolerate=True)])
        self.assertIsNone(ps.session_event(s, {}))

    def test_a_failed_task_that_was_discarded_is_not_reported(self):
        s = state([decision("destino", "nas")],
                  [task("para_nas", ok(), needs="destino=nas"),
                   task("para_github", bad(), needs="destino=github")])
        self.assertEqual(ps.session_event(s, {"destino": "nas"}), ("closed", None))

    def test_an_answer_that_was_not_there_at_the_start_is_reported(self):
        s = state([decision("modo", "agora")], [task("eco", ok())])
        self.assertEqual(ps.session_event(s, {}), ("answered", ("modo", "agora")))

    def test_an_answer_changed_during_the_wait_is_reported(self):
        s = state([decision("modo", "depois")], [])
        self.assertEqual(ps.session_event(s, {"modo": "agora"}), ("answered", ("modo", "depois")))

    def test_an_answer_already_there_is_not_new(self):
        s = state([decision("modo", "agora")], [task("eco", ok())])
        self.assertEqual(ps.session_event(s, {"modo": "agora"}), ("closed", None))

    def test_closed_needs_every_decision_answered_and_every_live_task_ok(self):
        s = state([decision("modo", "agora")], [task("eco", ok()), task("outra")])
        self.assertIsNone(ps.session_event(s, {"modo": "agora"}))
        s = state([decision("modo")], [task("eco", ok())])
        self.assertIsNone(ps.session_event(s, {}))

    def test_a_danger_task_does_not_keep_it_open(self):
        s = state([], [task("eco", ok()), task("apagar", danger=True)])
        self.assertEqual(ps.session_event(s, {}), ("closed", None))

    def test_a_discarded_alternative_does_not_keep_it_open(self):
        s = state([decision("destino", "nas")],
                  [task("para_nas", ok(), needs="destino=nas"),
                   task("para_github", needs="destino=github")])
        self.assertEqual(ps.session_event(s, {"destino": "nas"}), ("closed", None))

    def test_an_empty_session_is_closed_at_once(self):
        self.assertEqual(ps.session_event(state(), {}), ("closed", None))


if __name__ == "__main__":
    unittest.main()
