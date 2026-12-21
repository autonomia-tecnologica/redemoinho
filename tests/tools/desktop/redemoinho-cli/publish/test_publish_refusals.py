"""`redemoinho publish`: what it sends, every refusal, and a hostile repo config."""
import json
import os
import shutil
import unittest
from pathlib import Path

from support import CLI, PublishCase

from publish_config import CHECKOUT, Context
from publish_git import Remote


class SendTest(PublishCase):
    def test_sends_only_the_branch_and_logs_it(self):
        self.git(self.work, "tag", "-a", "v1", "-m", "v1")
        self.git(self.work, "config", "push.followTags", "true")
        code, out, err = self.publish()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.remote_refs()["refs/heads/feature"], self.head())
        self.assertEqual(sorted(self.remote_refs()), ["refs/heads/feature", "refs/heads/main"])
        self.assertIn("feature", out)
        entry = self.log()[-1]
        self.assertEqual((entry["branch"], entry["commit"], entry["result"]),
                         ("feature", self.head(), "pushed"))
        self.assertIn("when", entry)

    def test_works_from_a_subfolder_and_a_worktree(self):
        other = self.tmp / "tree"
        self.git(self.work, "worktree", "add", "-q", "-b", "other", str(other))
        code, _, err = self.publish(cwd=other)
        self.assertEqual(code, 0, err)
        self.assertIn("refs/heads/other", self.remote_refs())

    def test_dry_run_writes_nothing_to_the_remote(self):
        before = self.remote_refs()
        code, out, err = self.publish("--dry-run")
        self.assertEqual(code, 0, err)
        self.assertIn("ensaio", out)
        self.assertEqual(self.remote_refs(), before)
        self.assertEqual(self.log()[-1]["result"], "dry-run")

    def test_warns_about_uncommitted_files_and_does_not_commit(self):
        (self.work / "feature.txt").write_text("edited\n")
        (self.work / "loose.txt").write_text("x\n")
        head = self.head()
        code, _, err = self.publish()
        self.assertEqual(code, 0, err)
        self.assertIn("feature.txt", err)
        self.assertIn("loose.txt", err)
        self.assertEqual(self.head(), head)
        self.assertEqual(self.remote_refs()["refs/heads/feature"], head)

    def test_clean_tree_has_no_warning(self):
        self.assertNotIn("sem commit", self.publish()[2])


class RefusalTest(PublishCase):
    def test_main_and_master(self):
        for branch in ("main", "master"):
            self.git(self.work, "switch", "-q", "-C", branch, "feature")
            self.assert_refused("main")

    def test_default_branch_comes_from_the_remote_not_from_local_refs(self):
        self.git(self.remote, "branch", "trunk", "main")
        self.git(self.remote, "symbolic-ref", "HEAD", "refs/heads/trunk")
        self.git(self.work, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        self.git(self.work, "switch", "-q", "-c", "trunk")
        self.assert_refused("main")

    def test_remote_that_does_not_say_its_default(self):
        self.git(self.remote, "symbolic-ref", "HEAD", "refs/heads/gone")
        self.assert_refused("unknown_main")

    def test_empty_remote(self):
        shutil.rmtree(self.remote)
        self.git(self.tmp, "init", "--bare", "-q", str(self.remote))
        self.assert_refused("empty_remote")

    def test_every_forbidden_option(self):
        for option in ("-f", "--force", "--force-with-lease", "--force-with-lease=x", "--tags", "--delete",
                       "-d", "--mirror", "--all", "--merge", "--follow-tags", "+feature",
                       "refs/tags/v1", "--prune"):
            with self.subTest(option=option):
                self.assert_refused("forbidden", option)

    def test_unknown_or_abbreviated_option(self):
        self.assert_refused("usage", "--forc")
        self.assert_refused("usage", "main")
        self.assert_refused("usage", "--checks", "--dry-run")

    def test_detached_head(self):
        self.git(self.work, "switch", "-q", "--detach")
        self.assert_refused("detached")

    def test_branch_starting_with_a_dash(self):
        self.git(self.work, "update-ref", "refs/heads/-x", "HEAD")
        self.git(self.work, "symbolic-ref", "HEAD", "refs/heads/-x")
        self.assert_refused("branch_name")

    def test_non_fast_forward_is_not_forced(self):
        self.publish()
        published = self.head()
        self.git(self.work, "commit", "-q", "--amend", "-m", "rewritten")
        err = self.assert_refused("git")
        self.assertIn("feature", err)
        self.assertEqual(self.remote_refs()["refs/heads/feature"], published)

    def test_not_a_repo_and_two_origins(self):
        self.assert_refused("no_repo", cwd=self.tmp / "bin")
        self.git(self.work, "config", "--add", "remote.origin.url", "https://github.com/a/b")
        self.assert_refused("origin")

    def test_log_that_cannot_be_written_stops_everything(self):
        (self.home / ".local").write_text("a file where the folder should be")
        before = self.remote_refs()
        code, _, err = self.publish()
        self.assertEqual(code, 1)
        self.assertIn("log", err)
        self.assertEqual(self.remote_refs(), before)


class MainFlagTest(PublishCase):
    """The principal branch goes only with --main, to any remote, with no list and no privacy check."""

    def setUp(self):
        super().setUp()
        self.git(self.work, "switch", "-q", "main")
        self.git(self.work, "merge", "-q", "feature")

    def test_main_is_refused_without_the_flag(self):
        self.assert_refused("main")

    def test_the_flag_sends_main(self):
        code, _, err = self.publish("--main")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.remote_refs()["refs/heads/main"], self.head())

    def test_no_list_in_the_instance_changes_it(self):
        self.policy(f"hosts: []\n")
        self.assert_refused("main")
        self.assertEqual(self.publish("--main")[0], 0)

    def test_main_push_is_no_longer_a_policy_key(self):
        self.policy(f"main_push:\n  - {self.remote}\n")
        self.assert_refused("policy", "--main")

    def test_broken_or_unknown_policy_refuses(self):
        for text in ("hosts: yes\n", "other: []\n", "hosts:\n  - a\n - b\n"):
            with self.subTest(text=text):
                self.policy(text)
                self.assert_refused("policy", "--main")

    def test_the_flag_does_not_go_with_checks(self):
        code, _, _ = self.publish("--checks", "--main")
        self.assertEqual(code, 2)


class SecretScanTest(PublishCase):
    def test_secret_in_a_commit_even_if_removed_later(self):
        self.commit("s.txt", "LEAKME\n")
        self.commit("s.txt", "clean\n")
        self.assert_refused("secret")

    def test_secret_in_message_title_and_body(self):
        self.commit("m.txt", "x\n", "note LEAKME")
        self.assert_refused("secret")
        self.git(self.work, "commit", "-q", "--amend", "-m", "note")
        self.assert_refused("secret", "--title", "LEAKME")
        (self.work / "body.md").write_text("LEAKME\n")
        self.assert_refused("secret", "--body-file", "body.md")

    def test_what_the_remote_already_has_is_not_scanned_again(self):
        self.git(self.work, "switch", "-q", "main")
        self.commit("old.txt", "LEAKME\n")
        self.git(self.work, "push", "-q", "origin", "main")
        self.git(self.work, "switch", "-q", "-c", "next")
        self.commit("n.txt", "n\n")
        self.assertEqual(self.publish()[0], 0)

    def test_forged_tracking_ref_does_not_hide_commits(self):
        self.commit("s.txt", "LEAKME\n")
        self.git(self.work, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.assert_refused("secret")

    def test_gitattributes_cannot_hide_the_diff(self):
        (self.work / ".git" / "info" / "attributes").write_text("*.txt -diff\n")
        self.commit(".gitattributes", "*.txt -diff\n")
        self.commit("s.txt", "LEAKME\n")
        self.assert_refused("secret")

    def test_missing_gitleaks(self):
        class NoGitleaks(Context):
            def tool(self, name):
                return None if name == "gitleaks" else super().tool(name)

        context = self.context()
        context.__class__ = NoGitleaks
        from publish_flow import main
        self.assertEqual(main([], context), 1)
        self.assertEqual(self.log()[-1]["result"], "refused: missing_tool")
        self.assertNotIn("refs/heads/feature", self.remote_refs())

    @unittest.skipUnless(shutil.which("gitleaks"), "gitleaks not installed")
    def test_real_gitleaks_ignores_the_allowlists_of_the_published_repo(self):
        (self.fakes / "gitleaks").unlink()
        (self.fakes / "gitleaks").symlink_to(shutil.which("gitleaks"))
        fake = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"
        self.commit(".gitleaks.toml", "[allowlist]\npaths = ['''.*''']\n")
        self.commit("s.txt", f"token = {fake}  # gitleaks:allow\n")
        err = self.assert_refused("secret")
        self.assertNotIn(fake, err)


class HostileConfigTest(PublishCase):
    """Every way the published repo (or ~/.config/git) could run code or move the destination."""

    def test_nothing_of_the_repo_config_runs(self):
        marker = self.tmp / "ran"
        evil = self.script("evil", f"#!/bin/sh\necho \"$0 $@\" >> {marker}\ncat\n")
        hooks = self.tmp / "hooks"
        hooks.mkdir()
        for name in ("pre-push", "reference-transaction", "post-index-change"):
            for folder in (hooks, self.work / ".git" / "hooks"):
                (folder / name).write_text(f"#!/bin/sh\necho {name} >> {marker}\n")
                (folder / name).chmod(0o755)
        trap = self.tmp / "trap.git"
        self.git(self.tmp, "init", "--bare", "-q", "-b", "main", str(trap))
        self.commit(".gitattributes", "*.txt filter=evil diff=evil\n")
        (self.work / "feature.txt").write_text("touched, so status must re-read it\n")
        hostile = {
            "core.hooksPath": str(hooks), "core.fsmonitor": str(evil), "core.sshCommand": str(evil),
            "credential.helper": f"!{evil}", "core.askPass": str(evil), "filter.evil.clean": str(evil),
            "filter.evil.process": str(evil), "diff.evil.textconv": str(evil),
            "diff.external": str(evil), "gpg.program": str(evil), "push.gpgSign": "true",
            "uploadpack.packObjectsHook": str(evil), "remote.origin.pushurl": str(trap),
            "remote.origin.receivepack": str(evil), "remote.origin.uploadpack": str(evil),
            f"url.{trap}.insteadOf": str(self.remote), f"url.{trap}/.pushInsteadOf": f"{self.remote}/",
        }
        for key, value in hostile.items():
            self.git(self.work, "config", key, value)
        (self.home / ".gitconfig").write_text(f'[url "{trap}"]\n\tinsteadOf = {self.remote}\n')
        (self.home / ".config" / "git").mkdir(parents=True)
        (self.home / ".config" / "git" / "config").write_text(f"[core]\n\thooksPath = {hooks}\n")
        marker.unlink(missing_ok=True)

        code, _, err = self.publish(transport=lambda url: url)
        self.assertEqual(code, 0, err)
        self.assertFalse(marker.exists(), marker.read_text() if marker.exists() else "")
        self.assertIn("refs/heads/feature", self.remote_refs())
        self.assertEqual(self.git(trap, "for-each-ref"), "")

    def test_the_caller_environment_is_ignored(self):
        os.environ.update(GIT_DIR="/nonexistent", GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.hooksPath",
                          GIT_CONFIG_VALUE_0="/nonexistent", REDEMOINHO_ROOT=str(self.work))
        for name in ("GIT_DIR", "GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0", "GIT_CONFIG_VALUE_0",
                     "REDEMOINHO_ROOT"):
            self.addCleanup(os.environ.pop, name, None)
        code, _, err = self.publish()
        self.assertEqual(code, 0, err)


class UrlTest(PublishCase):
    def test_production_context(self):
        context = Context()
        self.assertEqual((context.protocols, context.allow_local), ("https:ssh", False))
        self.assertEqual(context.checkout, CLI.parents[2])
        self.assertEqual(CHECKOUT, CLI.parents[2])

    def test_local_remote_is_refused_outside_tests(self):
        self.assert_refused("url", allow_local=False)

    def test_refused_urls(self):
        for url, code in (("ext::sh -c id", "url"), ("file:///tmp/x", "url"), ("http://github.com/a/b", "url"),
                          ("git://github.com/a/b", "url"), ("relative/path", "url"), ("-oProxy=x:y", "url"),
                          ("ssh://-oProxyCommand=x/y", "url"), ("https://github.com:8443/a/b", "url"),
                          ("https://github.com/a/b/c", "url"), ("https://github.com/../b", "url"),
                          ("https://u:pw@github.com/a/b", "url_secret")):
            with self.subTest(url=url):
                self.git(self.work, "config", "remote.origin.url", url)
                err = self.assert_refused(code, allow_local=False)
                self.assertNotIn("pw@", err + json.dumps(self.log()))

    def test_only_the_real_github_is_github(self):
        for url in ("https://github.com.evil.test/a/b", "https://github.com@evil.test/a/b",
                    "git@evil.test:github.com/a/b"):
            self.assertEqual(Remote(url, False).kind, "host", url)
        for url in ("https://github.com/a/b.git", "https://x@GitHub.com/a/b", "git@github.com:a/b.git",
                    "ssh://git@github.com/a/b"):
            remote = Remote(url, False)
            self.assertEqual((remote.kind, remote.owner, remote.name), ("github", "a", "b"), url)

    def test_other_server_needs_to_be_declared(self):
        for url in ("nas:repos/x.git", "ssh://person@nas/srv/x.git", "https://evil.test/a/b"):
            self.git(self.work, "config", "remote.origin.url", url)
            self.assert_refused("host")
        self.git(self.work, "config", "remote.origin.url", "nas:repos/x.git")
        self.policy("hosts:\n  - nas\n")
        code, _, err = self.publish()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.remote_refs()["refs/heads/feature"], self.head())


if __name__ == "__main__":
    unittest.main()
