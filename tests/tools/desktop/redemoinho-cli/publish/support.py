"""Fixtures of the `redemoinho publish` tests: a temporary home, checkout and local bare remote.

Nothing here reaches the network or the person's credentials: gitleaks, sops and gh are fake scripts,
the GitHub API is a fake object, and a github.com URL is mapped to the local bare repo.
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[5] / "tools" / "desktop" / "redemoinho-cli"
sys.path[:0] = [str(CLI / "publish"), str(CLI)]

from publish_config import Context  # noqa: E402
from publish_flow import main  # noqa: E402
from publish_github import ApiError  # noqa: E402

GITHUB_URL = "https://github.com/acme/demo.git"
TOKEN = "ghp_FAKEtoken0123456789"
GH_TOKEN = "gho_FAKEpersonal987654"

# Finds the word LEAKME in exactly what it was asked to scan.
GITLEAKS = """#!/bin/sh
if [ "$1" = stdin ]; then
  if grep -q LEAKME; then echo "leak in text"; exit 1; fi
  exit 0
fi
for arg in "$@"; do
  case "$arg" in --log-opts=*) opts=${arg#--log-opts=} ;; esac
  repo=$arg
done
if git -C "$repo" log -p -U0 $opts | grep -q '^+.*LEAKME'; then echo "leak in diff"; exit 1; fi
exit 0
"""


class FakeAPI:
    def __init__(self):
        self.private, self.protected, self.pulls, self.created = True, True, [], []
        self.check_pages, self.statuses, self.calls = [], [], []
        self.token, self.fail, self.check_runs_status = None, None, 200

    def __call__(self, token):
        self.token = token
        return self

    def request(self, method, path, body=None):
        self.calls.append((method, path))
        if self.fail and self.fail[0] in path:
            raise ApiError(422, self.fail[1])
        if method == "POST":
            self.created.append(body)
            return {"html_url": "https://github.com/acme/demo/pull/7"}
        if "/check-runs" in path:
            if self.check_runs_status != 200:
                raise ApiError(self.check_runs_status, "no access")
            return {"check_runs": self._runs()}
        if "/actions/runs" in path:
            return {"workflow_runs": self._runs()}
        if "/status?" in path:
            return {"statuses": self.statuses}
        if "/rules/" in path:
            return []
        if "/branches/" in path:
            return {"protected": self.protected}
        if "/pulls?" in path:
            return self.pulls
        return {"default_branch": "main", "private": self.private}

    def _runs(self):
        if not self.check_pages:
            return []
        page = self.check_pages.pop(0) if len(self.check_pages) > 1 else self.check_pages[0]
        return [{"name": name, "status": "completed" if result else "in_progress",
                 "conclusion": result} for name, result in page]


class PublishCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.tmp = Path(temporary.name).resolve()
        self.home, self.checkout, self.fakes = self.tmp / "home", self.tmp / "checkout", self.tmp / "bin"
        for folder in (self.home, self.checkout / "instance" / "dotfiles", self.fakes):
            folder.mkdir(parents=True)
        self.script("gitleaks", GITLEAKS)
        self.script("sops", f"#!/bin/sh\necho {TOKEN}\n")
        self.script("gh", f"#!/bin/sh\necho {GH_TOKEN}\n")
        self.remote, self.work = self.tmp / "remote.git", self.tmp / "work"
        self.git(self.tmp, "init", "--bare", "-q", "-b", "main", str(self.remote))
        self.git(self.tmp, "init", "-q", "-b", "main", str(self.work))
        self.commit("base.txt", "base\n")
        self.git(self.work, "remote", "add", "origin", str(self.remote))
        self.git(self.work, "push", "-q", "origin", "main")
        self.git(self.work, "switch", "-q", "-c", "feature")
        self.commit("feature.txt", "new\n", "add the feature")
        self.api = FakeAPI()
        self.now = 0

    def script(self, name, text):
        path = self.fakes / name
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)
        return path

    def git(self, cwd, *args):
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.tmp), "GIT_CONFIG_GLOBAL": "/dev/null",
               "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.test",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.test"}
        return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True,
                              text=True).stdout.strip()

    def commit(self, name, text, message="commit"):
        (self.work / name).write_text(text, encoding="utf-8")
        self.git(self.work, "add", name)
        self.git(self.work, "commit", "-q", "-m", message)

    def remote_refs(self):
        listed = self.git(self.remote, "for-each-ref", "--format=%(refname) %(objectname)")
        return dict(line.split() for line in listed.splitlines())

    def head(self):
        return self.git(self.work, "rev-parse", "HEAD")

    def policy(self, text):
        (self.checkout / "instance" / "publish.yaml").write_text(text, encoding="utf-8")

    def vault(self, key="github_acme_token"):
        (self.checkout / "instance" / "dotfiles" / "secrets.enc.yaml").write_text(
            f"{key}: fake\n", encoding="utf-8")

    def use_github(self, url=GITHUB_URL, token=True):
        self.git(self.work, "remote", "set-url", "origin", url)
        if token:
            self.vault()

    def context(self, **changes):
        def tick(seconds):
            self.now += seconds

        values = dict(
            cwd=self.work, checkout=self.checkout, home=self.home,
            tool_dirs=(str(self.fakes), "/usr/bin", "/bin"), protocols="file", allow_local=True,
            transport=lambda url: str(self.remote), github=self.api, sleep=tick,
            clock=lambda: self.now, out=io.StringIO(), err=io.StringIO())
        values.update(changes)
        return Context(**values)

    def publish(self, *argv, body="AI Generated\n", **changes):
        if body is not None and not {"--body-file", "--checks"} & set(argv):
            (self.tmp / "default-body.md").write_text(body, encoding="utf-8")
            argv = (*argv, "--body-file", str(self.tmp / "default-body.md"))
        context = self.context(**changes)
        code = main(list(argv), context)
        return code, context.out.getvalue(), context.err.getvalue()

    def log(self):
        path = self.home / ".local" / "state" / "redemoinho" / "publish.log"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def assert_refused(self, code_name, *argv, **changes):
        before = self.remote_refs()
        code, _, err = self.publish(*argv, **changes)
        self.assertNotEqual(code, 0, err)
        self.assertEqual(self.log()[-1]["result"], f"refused: {code_name}", err)
        self.assertEqual(self.remote_refs(), before)
        return err


__all__ = ["CLI", "FakeAPI", "GH_TOKEN", "GITHUB_URL", "PublishCase", "TOKEN", "os"]
