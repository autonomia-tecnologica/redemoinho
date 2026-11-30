"""Tests for src/worktrees.py: create/list/remove through a fake `herdr`, merge through git.

No real Herdr is called. The merge tests use a temporary git repository; worktree operations only
record the Herdr argv and answer with the JSON shape Herdr returns.
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

import worktrees  # noqa: E402

CLI = SRC / "cli.py"

FAKE = r'''#!/usr/bin/env python3
import json
import os
import sys

args = sys.argv[1:]
log = os.environ.get("FAKE_HERDR_LOG")
if log:
    with open(log, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(args) + "\n")

def emit(value):
    print(json.dumps(value))

def option(name):
    return args[args.index(name) + 1] if name in args else ""

if args[:2] == ["worktree", "create"]:
    branch = option("--branch")
    path = os.environ.get("FAKE_WORKTREE_PATH") or "/tmp/fake/" + branch
    emit({"result": {"type": "worktree_created",
                     "worktree": {"path": path, "branch": branch},
                     "workspace": {"workspace_id": "w9"}}})
elif args[:2] == ["worktree", "list"]:
    entries = json.loads(os.environ.get("FAKE_WORKTREES", "[]"))
    emit({"result": {"type": "worktree_list", "source": {}, "worktrees": entries}})
elif args[:2] == ["worktree", "remove"]:
    emit({"result": {"type": "worktree_removed", "workspace_id": "",
                     "path": os.environ.get("FAKE_REMOVED_PATH", ""),
                     "forced": "--force" in args}})
else:
    emit({"result": {}})
'''


class WorktreeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()
        self.home = self.root / "home"
        self.home.mkdir()
        self.fake = self.root / "herdr"
        self.fake.write_text(FAKE, encoding="utf-8")
        self.fake.chmod(0o755)
        self.log = self.root / "herdr.log"
        self.repo = self.root / "myrepo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")   # the default branch must not depend on init.defaultBranch
        hooks = self.root / "no-hooks"
        hooks.mkdir()
        self.git("config", "core.hooksPath", str(hooks))
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "commit.gpgsign", "false")
        self.write("README.md", "init\n")
        self.commit("init")

        names = ("HERDR_BIN_PATH", "FAKE_HERDR_LOG", "FAKE_WORKTREES", "FAKE_WORKTREE_PATH",
                 "FAKE_REMOVED_PATH", "AT_WS_CONFIG")
        old = {name: os.environ.get(name) for name in names}
        os.environ.update({"HERDR_BIN_PATH": str(self.fake), "FAKE_HERDR_LOG": str(self.log),
                           "AT_WS_CONFIG": str(self.root / "config.yaml")})
        os.environ.pop("FAKE_WORKTREES", None)
        os.environ.pop("FAKE_WORKTREE_PATH", None)
        os.environ.pop("FAKE_REMOVED_PATH", None)

        def restore():
            for name, value in old.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value

        self.addCleanup(restore)

    # helpers ---------------------------------------------------------------------------------
    def git(self, *args, cwd=None):
        return subprocess.run(["git", "-C", str(cwd or self.repo), *args],
                              capture_output=True, text=True, check=False)

    def git_ok(self, *args, cwd=None):
        run = self.git(*args, cwd=cwd)
        self.assertEqual(run.returncode, 0, run.stderr)
        return run.stdout.strip()

    def write(self, rel, text, repo=None):
        path = Path(repo or self.repo) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def commit(self, message="change", repo=None):
        self.git_ok("add", "-A", cwd=repo)
        self.git_ok("commit", "-q", "-m", message, cwd=repo)

    def entries(self):
        if not self.log.is_file():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()
                if line.strip()]

    def run_cli(self, *args, env=None):
        base = dict(os.environ)
        base.update(HOME=str(self.home), NO_COLOR="1")
        base.update(env or {})
        return subprocess.run([sys.executable, str(CLI), *args], env=base,
                              capture_output=True, text=True, check=False, timeout=60)

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = worktrees.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def list_entries(self, entries):
        os.environ["FAKE_WORKTREES"] = json.dumps(entries)

    # new -------------------------------------------------------------------------------------
    def test_new_delegates_to_herdr_and_prints_the_checkout(self):
        checkout = str(self.root / "checkout")
        os.environ["FAKE_WORKTREE_PATH"] = checkout
        result = self.run_cli("worktree", "new", str(self.repo), "feature")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), checkout)
        self.assertEqual(self.entries()[-1],
                         ["worktree", "create", "--cwd", str(self.repo), "--branch", "feature"])
        self.assertNotIn("--trust-repository", self.entries()[-1])

    def test_new_passes_the_explicit_base(self):
        checkout = str(self.root / "checkout")
        os.environ["FAKE_WORKTREE_PATH"] = checkout
        self.assertEqual(worktrees.new(self.repo, "feature", "origin/main"), Path(checkout))
        self.assertEqual(self.entries()[-1],
                         ["worktree", "create", "--cwd", str(self.repo), "--branch", "feature",
                          "--base", "origin/main"])

    def test_invalid_branch_is_refused_before_herdr(self):
        for branch in ("-x", "a b", "a..b", "", "a\tb", "/abs", "a//b", "a/./b", "a/.."):
            with self.subTest(branch=branch):
                with self.assertRaises(worktrees.WorktreeError):
                    worktrees.new(self.repo, branch)
        with self.assertRaises(worktrees.WorktreeError):
            worktrees.new(self.root / "not-a-repo", "feature")
        self.assertEqual(self.entries(), [])

    def test_without_herdr_new_fails_short(self):
        result = self.run_cli("worktree", "new", str(self.repo), "feature",
                              env={"HERDR_BIN_PATH": str(self.root / "absent")})
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("herdr.dev", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(self.entries(), [])

    # list ------------------------------------------------------------------------------------
    def test_list_delegates_to_herdr(self):
        self.list_entries([{"path": str(self.repo), "branch": "main"},
                           {"path": str(self.root / "checkout"), "branch": "feature"}])
        code, out, err = self.run_main("list", str(self.repo))
        self.assertEqual(code, 0, err)
        self.assertEqual(self.entries()[-1], ["worktree", "list", "--cwd", str(self.repo)])
        self.assertIn(f"main\t{self.repo}", out)
        self.assertIn(f"feature\t{self.root / 'checkout'}", out)

    # remove ----------------------------------------------------------------------------------
    def test_remove_delegates_to_herdr_by_workspace(self):
        path = str(self.root / "checkout")
        self.list_entries([{"path": path, "branch": "feature", "open_workspace_id": "w7"}])
        os.environ["FAKE_REMOVED_PATH"] = path
        code, out, err = self.run_main("remove", str(self.repo), "feature")
        self.assertEqual(code, 0, err)
        self.assertIn(path, out)
        self.assertEqual(self.entries()[-1],
                         ["worktree", "remove", "--workspace", "w7"])

    def test_remove_force_is_opt_in(self):
        path = str(self.root / "checkout")
        self.list_entries([{"path": path, "branch": "feature", "open_workspace_id": "w7"}])
        os.environ["FAKE_REMOVED_PATH"] = path
        code, _, err = self.run_main("remove", str(self.repo), "feature", "--force")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.entries()[-1],
                         ["worktree", "remove", "--workspace", "w7", "--force"])
        self.assertNotIn("--trust-repository", self.entries()[-1])

    def test_remove_without_an_open_workspace_is_refused(self):
        self.list_entries([{"path": str(self.root / "checkout"), "branch": "feature",
                            "open_workspace_id": None}])
        with self.assertRaises(worktrees.WorktreeError):
            worktrees.remove(self.repo, "feature")
        self.assertFalse([entry for entry in self.entries() if entry[:2] == ["worktree", "remove"]])

    def test_remove_unknown_branch_is_refused(self):
        self.list_entries([{"path": str(self.repo), "branch": "main"}])
        with self.assertRaises(worktrees.WorktreeError):
            worktrees.remove(self.repo, "missing")
        self.assertFalse([entry for entry in self.entries() if entry[:2] == ["worktree", "remove"]])

    # merge -----------------------------------------------------------------------------------
    def test_merge_brings_the_branch_into_the_main_checkout(self):
        self.git_ok("checkout", "-b", "feature")
        self.write("feature.txt", "from the branch\n")
        self.commit("feature work")
        self.git_ok("checkout", "main")
        worktrees.merge(self.repo, "feature")
        self.assertEqual((self.repo / "feature.txt").read_text(encoding="utf-8"), "from the branch\n")
        self.assertEqual(self.git_ok("rev-parse", "--abbrev-ref", "HEAD"), "main")
        self.assertTrue(self.git_ok("log", "-1", "--format=%s").startswith("Merge"))

    def test_conflict_stops_and_leaves_everything_in_place(self):
        self.git_ok("checkout", "-b", "conflict")
        self.write("README.md", "branch\n")
        self.commit("branch side")
        self.git_ok("checkout", "main")
        self.write("README.md", "main\n")
        self.commit("main side")

        with self.assertRaises(worktrees.MergeConflict) as caught:
            worktrees.merge(self.repo, "conflict")

        self.assertIn("CONFLICT", caught.exception.stderr)
        self.assertEqual(self.git("rev-parse", "-q", "--verify", "MERGE_HEAD").returncode, 0)

    # resolve ---------------------------------------------------------------------------------
    def test_resolve_repo_accepts_a_path_and_a_configured_name(self):
        self.assertEqual(worktrees.resolve_repo(str(self.repo)), str(self.repo))
        (self.root / "config.yaml").write_text(
            f"groups:\n  work:\n    - {self.repo}\n", encoding="utf-8")
        self.assertEqual(worktrees.resolve_repo("myrepo"), str(self.repo))
        with self.assertRaises(worktrees.WorktreeError):
            worktrees.resolve_repo("absent")


class CliTest(unittest.TestCase):
    def test_usage_without_arguments(self):
        for argv in ([], ["list"], ["remove", "repo"], ["remove", "repo", "branch", "extra"],
                     ["merge", "repo"], ["nope"]):
            with self.subTest(argv=argv):
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(worktrees.main(argv), 2)


if __name__ == "__main__":
    unittest.main()
