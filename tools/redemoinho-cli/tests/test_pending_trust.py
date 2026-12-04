"""`redemoinho pending`: confiança do arquivo e da pasta (dono, modo, link, script antigo)."""

import io
import os
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pending_fixtures import (  # noqa: E402
    pending,
    PendingFixture,
)
import backlog_cmd  # noqa: E402


class TrustTest(PendingFixture):
    def test_own_file_is_trusted(self):
        self.assertTrue(pending.trusted(self.path))

    def test_writable_by_others_is_not_trusted(self):
        self.path.chmod(0o666)
        self.assertFalse(pending.trusted(self.path))
        self.assertEqual(pending.read_state(self.path).problem, "pending.problem.untrusted")

    def test_other_owner_is_not_trusted(self):
        self.assertFalse(pending.trusted(self.path, uid=os.getuid() + 1))

    def test_symlink_is_not_trusted(self):
        link = self.dir / "pendencia-link.json"
        link.symlink_to(self.path)
        self.assertFalse(pending.trusted(link))

    def test_a_script_from_the_old_format_is_shown_as_a_problem_and_never_run(self):
        legacy = self.dir / "pendencia-old.sh"
        legacy.write_text("#!/usr/bin/env bash\ntouch " + str(self.dir / "RAN") + "\n")
        legacy.chmod(0o600)
        entry = pending.read_state(legacy)
        self.assertEqual(entry.problem, "pending.problem.legacy")
        self.assertIn(".json", entry.why)
        self.assertEqual(pending.run_task(legacy, "x", caller=self.fail_runner), 126)
        self.assertEqual([e.path.name for e in pending.discover(self.dir)],
                         ["pendencia-demo-1.json", "pendencia-old.sh"])
        self.assertFalse((self.dir / "RAN").exists())

    def test_a_file_that_is_not_valid_says_what_is_wrong(self):
        bad = self.dir / "pendencia-bad.json"
        bad.write_text('{"schema": 2, "title": "x", "session": "a b", "tasks": []}')
        bad.chmod(0o600)
        entry = pending.read_state(bad)
        self.assertEqual(entry.problem, "pending.problem.invalid")
        self.assertIn("no spaces", entry.why)
        notjson = self.dir / "pendencia-notjson.json"
        notjson.write_text("isso não é json")
        notjson.chmod(0o600)
        self.assertIn("JSON", pending.read_state(notjson).why)

    def test_untrusted_file_is_not_run_nor_answered(self):
        self.path.chmod(0o666)
        self.assertEqual(pending.run_task(self.path, "eco", caller=self.fail_runner), 126)
        self.assertFalse(pending.record_answer(self.path, "modo", "agora"))


class FolderTest(PendingFixture):
    """`pending/` itself: mode 0700, the person's, no symlink; only files directly inside it."""

    def main_plain(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = backlog_cmd.main(["--plain"])
        return code, out.getvalue(), err.getvalue()

    def test_good_folder_has_no_problem(self):
        self.assertIsNone(pending.folder_problem())
        self.assertIsNone(pending.folder_problem(self.dir.parent / "missing"))   # created on demand
        self.assertEqual(pending.discover(self.dir.parent / "missing"), [])

    def test_wrong_mode_is_refused_and_says_how_to_fix(self):
        for mode in (0o755, 0o770, 0o750, 0o711):
            self.dir.chmod(mode)
            self.assertIn(f"chmod 700 {self.dir}", pending.folder_problem())
            self.assertFalse(pending.trusted(self.path))
            self.assertEqual(pending.discover(), [])
            self.assertEqual(pending.run_task(self.path, "eco", caller=self.fail_runner), 126)
            self.assertFalse(pending.record_answer(self.path, "modo", "agora"))
        code, out, err = self.main_plain()
        self.assertEqual((code, out), (1, ""))
        self.assertIn("0711", err)
        self.assertFalse(self.log.exists())
        self.dir.chmod(0o700)
        self.assertTrue(pending.trusted(self.path))

    def test_symlinked_folder_is_refused(self):
        link = self.dir.parent / "link"
        link.symlink_to(self.dir, target_is_directory=True)
        self.assertIn("symlink", pending.folder_problem(link))
        self.assertEqual(pending.discover(link), [])
        self.assertFalse(pending.trusted(link / self.path.name, base=link))
        pending.BASE = link
        self.assertEqual(self.main_plain()[0], 1)

    def test_symlink_higher_in_the_path_is_refused(self):
        real = self.dir.parent / "real"
        real.mkdir()
        (real / "pending").mkdir(mode=0o700)
        target = real / "pending" / self.path.name
        target.write_text(self.path.read_text(encoding="utf-8"), encoding="utf-8")
        target.chmod(0o600)
        hop = self.dir.parent / "hop"
        hop.symlink_to(real, target_is_directory=True)
        self.assertIsNotNone(pending.folder_problem(hop / "pending"))
        self.assertFalse(pending.trusted(hop / "pending" / self.path.name, base=hop / "pending"))

    def test_folder_of_another_owner_is_refused(self):
        problem = pending.folder_problem(uid=os.getuid() + 1)
        self.assertIn("não é sua", problem)
        self.assertFalse(pending.trusted(self.path, uid=os.getuid() + 1))

    def test_file_writable_by_group_or_others_is_refused(self):
        for mode in (0o620, 0o602, 0o666):
            self.path.chmod(mode)
            self.assertFalse(pending.trusted(self.path))
            self.assertEqual(pending.read_state(self.path).problem,
                             "pending.problem.untrusted")

    def test_file_outside_pending_is_never_read_nor_run(self):
        outside = self.dir.parent / self.path.name
        outside.write_text(self.path.read_text(encoding="utf-8"), encoding="utf-8")
        outside.chmod(0o600)
        self.assertFalse(pending.trusted(outside))
        self.assertEqual(pending.read_state(outside).problem,
                         "pending.problem.outside")
        self.assertEqual(pending.run_task(outside, "eco", caller=self.fail_runner), 126)
        self.assertFalse(pending.record_answer(outside, "modo", "agora"))
        nested = self.dir / "sub"
        nested.mkdir(mode=0o700)
        (nested / self.path.name).write_text("x", encoding="utf-8")
        self.assertFalse(pending.trusted(nested / self.path.name))
        self.assertEqual([e.path.name for e in pending.discover()], [self.path.name])

    def test_directory_named_like_a_pending_file_is_refused(self):
        fake = self.dir / "pendencia-fake.json"
        fake.mkdir(mode=0o700)
        self.assertFalse(pending.trusted(fake))

    def fail_runner(self, *_a, **_k):
        raise AssertionError("must not run the script")
