"""`redemoinho publish` against GitHub (fake API): credential, pull request, warnings and checks."""
import os
import subprocess
import unittest

from support import GH_TOKEN, TOKEN, PublishCase

from publish_git import Auth, SAFE


class CredentialTest(PublishCase):
    def assert_no_token(self, *texts):
        everything = "".join(texts) + str(self.log())
        self.assertNotIn(TOKEN, everything)
        self.assertNotIn(GH_TOKEN, everything)

    def test_token_from_the_vault(self):
        self.use_github()
        code, out, err = self.publish()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.api.token, TOKEN)
        self.assert_no_token(out, err)

    def test_without_token_says_how_to_register_it(self):
        self.use_github(token=False)
        err = self.assert_refused("no_token")
        self.assertIn("redemoinho secrets request github_acme_token", err)
        self.assertIn("personal_credential_owners: [acme]", err)
        self.assertIsNone(self.api.token)

    def test_gh_login_only_when_declared_for_the_owner(self):
        self.use_github(token=False)
        self.policy("personal_credential_owners:\n  - other\n")
        self.assert_refused("no_token")
        self.policy("personal_credential_owners:\n  - Acme\n")
        code, out, err = self.publish()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.api.token, GH_TOKEN)
        self.assert_no_token(out, err)

    def test_vault_that_does_not_open_is_not_replaced_by_gh(self):
        self.use_github()
        self.policy("personal_credential_owners:\n  - acme\n")
        self.script("sops", "#!/bin/sh\nexit 1\n")
        self.assert_refused("vault_closed")

    def test_api_error_that_echoes_the_token_is_redacted(self):
        self.use_github()
        self.api.fail = ("/pulls", f"bad {TOKEN}")
        code, out, err = self.publish()
        self.assertEqual(code, 1)
        self.assertIn("bad ***", err)
        self.assert_no_token(out, err)

    def test_git_gets_the_token_only_for_github_and_never_in_argv(self):
        auth = Auth(self.context(), TOKEN)
        self.addCleanup(auth.close)
        self.assertNotIn(TOKEN, " ".join(auth.args) + str(auth.env))

        def fill(host):
            return subprocess.run(["/usr/bin/git", *SAFE, *auth.args, "credential", "fill"],
                                  input=f"protocol=https\nhost={host}\n\n", env=auth.env,
                                  pass_fds=auth.fds, capture_output=True, text=True, cwd=self.tmp).stdout

        self.assertIn(f"password={TOKEN}", fill("github.com"))
        self.assertIn(f"password={TOKEN}", fill("github.com"))
        self.assertNotIn(TOKEN, fill("evil.test"))


class PullRequestTest(PublishCase):
    def setUp(self):
        super().setUp()
        self.use_github()

    def test_creates_the_pull_against_the_default_branch(self):
        (self.work / "body.md").write_text("the body\nAI Generated\n")
        code, out, err = self.publish("--title", "My title", "--body-file", "body.md")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.api.created, [{"title": "My title", "head": "feature", "base": "main",
                                             "body": "the body\nAI Generated\n"}])
        self.assertIn("https://github.com/acme/demo/pull/7", out)
        self.assertEqual(self.log()[-1]["result"], "pushed, pr created")
        self.assertNotIn("proteção", err)

    def test_new_pull_needs_the_attribution_last_line(self):
        self.use_github()
        for text in (None, "Text\n", "AI Generated\nmore\n"):
            self.assert_refused("pr_attribution", body=text)
        self.assertEqual(self.api.created, [])

    def test_new_pull_refuses_tool_traces(self):
        self.use_github()
        for text in ("🤖 Generated with [Tool](https://example.test)\n\nAI Generated\n",
                     "Co-Authored-By: Bot <bot@example.test>\nAI Generated\n"):
            self.assert_refused("pr_trace", body=text)
        self.assertEqual(self.api.created, [])

    def test_title_defaults_to_the_last_subject(self):
        self.publish()
        self.assertEqual(self.api.created[0]["title"], "add the feature")

    def test_existing_pull_is_reported(self):
        self.api.pulls = [{"html_url": "https://github.com/acme/demo/pull/3"}]
        code, out, err = self.publish("--title", "other")
        self.assertEqual(code, 0, err)
        self.assertIn("pull/3", out)
        self.assertEqual(self.api.created, [])
        self.assertIn("não foram alterados", err)

    def test_dry_run_creates_nothing(self):
        code, out, err = self.publish("--dry-run")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.api.created, [])
        self.assertIn("abriria um PR contra main", out)
        self.assertNotIn("refs/heads/feature", self.remote_refs())

    def test_unprotected_main_is_warned(self):
        self.api.protected = False
        code, _, err = self.publish()
        self.assertEqual(code, 0, err)
        self.assertIn("sem proteção", err)

    def test_failure_after_the_push_is_logged_as_such(self):
        self.api.fail = ("/pulls", "nope")
        self.api.pulls = []
        original = self.api.request

        def only_post_fails(method, path, body=None):
            self.api.fail = ("/pulls", "nope") if method == "POST" else None
            return original(method, path, body)

        self.api.request = only_post_fails
        self.assertEqual(self.publish()[0], 1)
        self.assertEqual(self.log()[-1]["result"], "pushed, then error: api 422")

    def test_declared_main_needs_a_private_repo(self):
        self.git(self.work, "switch", "-q", "main")
        self.commit("m.txt", "m\n")
        self.policy("main_push:\n  - https://github.com/acme/demo.git\n")
        self.api.private = False
        self.assert_refused("public_main")
        self.api.private = True
        code, _, err = self.publish()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.api.created, [])
        self.assertEqual(self.remote_refs()["refs/heads/main"], self.head())

    def test_body_file_cannot_point_outside_the_repo_and_tmp(self):
        outside = "/etc/hostname" if os.path.exists("/etc/hostname") else "/etc/passwd"
        self.assert_refused("body_place", "--body-file", outside)
        (self.work / "link").symlink_to(outside)
        self.assert_refused("body_place", "--body-file", "link")
        self.assert_refused("body_read", "--body-file", "missing")


class ChecksTest(PublishCase):
    def setUp(self):
        super().setUp()
        self.use_github()
        self.api.pulls = [{"html_url": "https://github.com/acme/demo/pull/3", "head": {"sha": self.head()}}]

    def test_waits_until_every_check_passes(self):
        self.api.check_pages = [[("test", None)], [("test", "success"), ("lint", "skipped")]]
        code, out, err = self.publish("--checks")
        self.assertEqual(code, 0, err)
        self.assertIn("esperando  test", out)
        self.assertIn("todos os checks passaram", out)
        self.assertEqual(out.count("confirmando em 15s"), 1)
        self.assertEqual(self.log()[-1]["result"], "checks passed")
        self.assertNotIn("refs/heads/feature", self.remote_refs())

    def test_failure_sets_the_exit_code(self):
        self.api.check_pages = [[("test", "failure")]]
        self.assertEqual(self.publish("--checks")[0], 1)

    def test_commit_status_failure_counts(self):
        self.api.check_pages = [[("test", "success")]]
        self.api.statuses = [{"context": "ext", "state": "error"}]
        self.assertEqual(self.publish("--checks")[0], 1)

    def test_no_check_and_timeout_are_inconclusive(self):
        self.assertEqual(self.publish("--checks")[0], 3)
        self.api.check_pages = [[("test", None)]]
        self.assertEqual(self.publish("--checks", "--timeout", "30")[0], 3)

    def test_falls_back_to_workflow_runs(self):
        self.api.check_runs_status = 403
        self.api.check_pages = [[("ci", "success")]]
        self.assertEqual(self.publish("--checks")[0], 0)

    def test_without_pull(self):
        self.api.pulls = []
        self.assert_refused("no_pull", "--checks")


if __name__ == "__main__":
    unittest.main()
