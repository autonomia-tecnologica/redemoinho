"""Command-to-command links (`requires`): order, cycle, lock and the words shown on the screen."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import pending_core as core  # noqa: E402
import pending_tui_text as text  # noqa: E402
from test_pending_core import Folder, spec_of  # noqa: E402


def task(name, **extra):
    return dict({"name": name, "argv": ["true"]}, **extra)


class RequiresTest(Folder):
    def parsed(self, *tasks):
        return core.parse(spec_of(tasks=list(tasks)))

    def test_requirement_comes_first_even_when_written_last(self):
        spec = self.parsed(task("b", requires=["a"]), task("a"), task("c"))
        self.assertEqual([t["name"] for t in spec["tasks"]], ["a", "b", "c"])

    def test_written_order_is_kept_when_nothing_forces_a_change(self):
        spec = self.parsed(task("z"), task("a"), task("m", requires=["z"]))
        self.assertEqual([t["name"] for t in spec["tasks"]], ["z", "a", "m"])

    def test_unknown_name_cycle_and_self_reference_are_refused(self):
        for tasks in ([task("a", requires=["nope"])],
                      [task("a", requires=["b"]), task("b", requires=["a"])],
                      [task("a", requires=["a"])]):
            with self.assertRaises(core.SpecError):
                self.parsed(*tasks)

    def test_command_stays_blocked_until_the_requirement_ran_ok(self):
        spec = self.parsed(task("a"), task("b", requires=["a"]))
        self.quiet(core.run, spec, self.dir, "b")
        self.assertEqual(core.results(self.dir, "sess-1")["b"]["exit"], core.BLOCKED_CODE)
        before = core.state(spec, self.dir)["tasks"][1]
        self.assertTrue(before["blocked"])
        self.assertEqual(before["waiting_tasks"], ["a"])
        self.quiet(core.run, spec, self.dir, "a")
        after = core.state(spec, self.dir)["tasks"][1]
        self.assertFalse(after["blocked"])

    def test_tolerated_failure_releases_the_next_command(self):
        spec = self.parsed(task("a", argv=["false"], tolerate_failure=True), task("b", requires=["a"]))
        self.quiet(core.run, spec, self.dir, "a")
        self.assertFalse(core.state(spec, self.dir)["tasks"][1]["blocked"])

    def test_queue_never_shows_done_a_task_whose_decision_is_still_locked(self):
        # a `diff` that exits 1 is shown done by tolerate_failure, but a decision `after` it opens only on
        # an ok result: the queue must agree with the lock, never "done" above a decision that waits for it
        import pending_queue as queue
        for tolerate in (True, False):
            spec = core.parse(spec_of(
                tasks=[task("a", argv=["false"], tolerate_failure=tolerate)],
                decisions=[{"key": "d", "question": "ok?", "options": ["sim"], "after": ["a"]}]))
            self.quiet(core.run, spec, self.dir, "a")
            st = core.state(spec, self.dir)
            by_id = {e["id"]: e for e in queue.entries(st)}
            self.assertTrue(st["decisions"][0]["locked"])
            self.assertEqual(by_id["a"]["status"], "failed")
            self.assertEqual(by_id["d"]["status"], "waiting")

    def test_screen_says_what_it_runs_after_and_what_it_releases(self):
        spec = self.parsed(task("a", label="Primeiro"), task("b", label="Segundo", requires=["a"]))
        st = core.state(spec, self.dir)
        first = "".join(p[0] for p in text.task_parts(st["tasks"][0], st))
        second = "".join(p[0] for p in text.task_parts(st["tasks"][1], st))
        self.assertIn("libera: Segundo", first)
        self.assertIn("roda depois de: Primeiro", second)


class TypedAheadTest(Folder):
    def test_keys_typed_before_the_task_are_dropped_on_a_terminal(self):
        import unittest.mock as mock
        spec = core.parse(spec_of(tasks=[task("a")]))
        with mock.patch("os.isatty", return_value=True), \
                mock.patch("termios.tcflush") as flush:
            self.quiet(core.run, spec, self.dir, "a")
        flush.assert_called_once()

    def test_nothing_is_flushed_without_a_terminal(self):
        import unittest.mock as mock
        spec = core.parse(spec_of(tasks=[task("a")]))
        with mock.patch("os.isatty", return_value=False), \
                mock.patch("termios.tcflush") as flush:
            self.quiet(core.run, spec, self.dir, "a")
        flush.assert_not_called()


if __name__ == "__main__":
    unittest.main()


class ConditionalDependencyTest(Folder):
    """A command released only by one answer can vanish; nothing may wait forever for it."""

    DECISION = {"key": "d", "question": "q?", "options": ["sim", "nao"], "recommended": "sim"}

    def parsed(self, *tasks, decisions=()):
        return core.parse(spec_of(decisions=[dict(self.DECISION)] if decisions == () else list(decisions),
                                  tasks=list(tasks)))

    def test_command_requiring_a_conditional_one_must_carry_the_same_needs(self):
        with self.assertRaises(core.SpecError) as cm:
            self.parsed(task("a", needs="d=sim"), task("b", requires=["a"]))
        self.assertIn("b", str(cm.exception))
        self.assertIn("a", str(cm.exception))

    def test_command_with_another_answer_is_refused_too(self):
        with self.assertRaises(core.SpecError):
            self.parsed(task("a", needs="d=sim"), task("b", requires=["a"], needs="d=nao"))

    def test_decision_waiting_for_a_conditional_command_is_refused(self):
        waiting = {"key": "e", "question": "q?", "options": ["sim", "nao"], "recommended": "sim", "after": ["a"]}
        with self.assertRaises(core.SpecError):
            self.parsed(task("a", needs="d=sim"), decisions=[dict(self.DECISION), waiting])

    def test_same_needs_on_both_is_accepted(self):
        spec = self.parsed(task("a", needs="d=sim"), task("b", requires=["a"], needs="d=sim"))
        self.assertEqual([t["name"] for t in spec["tasks"]], ["a", "b"])

    def test_unconditional_requirement_is_still_accepted(self):
        spec = self.parsed(task("a"), task("b", requires=["a"], needs="d=sim"))
        self.assertEqual(len(spec["tasks"]), 2)
