"""AI environment rules (redemoinho_cli/core/ai_env/): the single source, its schema, proposals and the renderers."""
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[4]
CLI = REPO / "tools" / "desktop" / "redemoinho-cli"
sys.path.insert(0, str(CLI))

from redemoinho_cli.core.ai_env import rules as ai_env  # noqa: E402
from redemoinho_cli.features.harness import ai_env_command as ai_env_cmd  # noqa: E402
from redemoinho_cli.core.ai_env import render as ai_env_render  # noqa: E402

APPROVED = {"by": "person", "at": "2026-12-11", "via": "approve"}
CREDENTIAL_PATH = "~/.config/" + "ghcred"


def rule(**over):
    base = {"id": "ffmpeg", "kind": "sandbox_exclude", "pattern": "ffmpeg *", "category": "media",
            "owner": "teach", "reason": "placa", "decisions": ["sec-098"]}
    base.update(over)
    return base


class SourceTest(unittest.TestCase):
    def test_versioned_source_is_valid(self):
        rules = ai_env.effective_rules(REPO)
        self.assertTrue(rules)
        patterns = {r["pattern"] for r in rules}
        for expected in ("ffmpeg *", "gphoto2 *", "gh pr create *", "git push *", "redemoinho lab *"):
            self.assertIn(expected, patterns)

    def test_owner_is_an_area_not_a_person(self):
        for item in ai_env.effective_rules(REPO):
            self.assertRegex(item["owner"], r"^[a-z-]+$")


class SchemaTest(unittest.TestCase):
    def bad(self, **over):
        return ai_env.rule_problems(rule(approved=APPROVED, **over))

    def test_valid(self):
        self.assertEqual(self.bad(), [])

    def test_umbrella_and_compound_refused(self):
        self.assertTrue(self.bad(pattern="python3 *"))
        self.assertTrue(self.bad(pattern="*"))
        self.assertTrue(self.bad(pattern="cd x; ffmpeg *"))
        self.assertTrue(self.bad(pattern="ffmpeg * | head"))

    def test_credential_path_not_too_broad(self):
        ok = dict(kind="credential_read", category="credential", pattern=CREDENTIAL_PATH)
        self.assertEqual(self.bad(**ok), [])
        self.assertTrue(self.bad(**{**ok, "pattern": "~/"}))
        self.assertTrue(self.bad(**{**ok, "pattern": "~/.config/*"}))

    def test_needs_decision_and_person_approval(self):
        self.assertTrue(self.bad(decisions=[]))
        self.assertTrue(ai_env.rule_problems(rule()))
        self.assertTrue(ai_env.rule_problems(rule(approved={**APPROVED, "by": "agent"})))


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_proposal_is_inert_until_approved(self):
        ai_env.propose(self.root, rule())
        self.assertEqual(ai_env.effective_rules(self.root), [])
        self.assertEqual(len(ai_env.pending_rules(self.root)), 1)
        with self.assertRaises(ai_env.EnvError):
            ai_env.propose(self.root, rule())

    def test_approve_needs_a_terminal_and_the_typed_id(self):
        ai_env.propose(self.root, rule())
        out = io.StringIO()
        self.assertEqual(ai_env_cmd.cmd_approve(self.root, ["ffmpeg"], out, interactive=False), 3)
        self.assertEqual(ai_env_cmd.cmd_approve(self.root, ["ffmpeg"], out, interactive=True,
                                                reader=lambda _: "sim"), 1)
        self.assertEqual(ai_env.effective_rules(self.root), [])
        self.assertEqual(ai_env_cmd.cmd_approve(self.root, ["ffmpeg"], out, interactive=True,
                                                reader=lambda _: "ffmpeg"), 0)
        rules = ai_env.effective_rules(self.root)
        self.assertEqual(rules[0]["approved"]["by"], "person")
        self.assertEqual(ai_env.pending_rules(self.root), [])
        self.assertTrue((self.root / "instance/harness/generated/claude.json").is_file())


class InstanceSourceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo_document = {"schema": 1, "rules": [rule(approved=APPROVED)]}
        ai_env.save(ai_env.source_path(self.root), self.repo_document)

    def write_instance(self, *rules):
        ai_env.save(ai_env.instance_source_path(self.root),
                    {"schema": 1, "rules": list(rules)})

    def test_instance_rules_sum_with_the_repo_source_without_overriding_it(self):
        extra = rule(id="instance-tool", pattern="instance-tool *", approved=APPROVED)
        self.write_instance(extra)
        repo_before = ai_env.source_path(self.root).read_bytes()

        rules = ai_env.effective_rules(self.root)
        self.assertEqual([r["id"] for r in rules], ["ffmpeg", "instance-tool"])
        fragment = ai_env_render.claude_fragment(rules)
        self.assertEqual(fragment["sandbox"]["excludedCommands"], ["ffmpeg *", "instance-tool *"])

        out = io.StringIO()
        self.assertEqual(ai_env_cmd.cmd_render(self.root, [], out), 0)
        generated = json.loads((self.root / "instance/harness/generated/claude.json").read_text(encoding="utf-8"))
        self.assertIn("instance-tool *", generated["sandbox"]["excludedCommands"])
        self.assertIn("ffmpeg *", generated["sandbox"]["excludedCommands"])
        self.assertEqual(ai_env.source_path(self.root).read_bytes(), repo_before)

    def test_duplicate_id_across_sources_is_refused(self):
        self.write_instance(rule(id="ffmpeg", pattern="other *", approved=APPROVED))
        with self.assertRaises(ai_env.EnvError):
            ai_env.effective_rules(self.root)

    def write_instance_raw(self, *rules):
        path = ai_env.instance_source_path(self.root)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"schema": 1, "rules": list(rules)}), encoding="utf-8")

    def test_instance_rule_requires_person_approval(self):
        self.write_instance_raw(rule(id="instance-no-approval", pattern="unapproved *"))
        with self.assertRaises(ai_env.EnvError):
            ai_env.effective_rules(self.root)
        self.write_instance_raw(rule(id="instance-agent-approval", pattern="agent *",
                                     approved={**APPROVED, "by": "agent"}))
        with self.assertRaises(ai_env.EnvError):
            ai_env.effective_rules(self.root)

    def test_approve_instance_writes_only_the_instance_source(self):
        ai_env.propose(self.root, rule(id="instance-approved", pattern="instance-approved *"))
        repo_before = ai_env.source_path(self.root).read_bytes()
        out = io.StringIO()
        self.assertEqual(ai_env_cmd.cmd_approve(self.root, ["instance-approved", "--instance"], out,
                                                interactive=False), 3)
        self.assertFalse(ai_env.instance_source_path(self.root).exists())
        self.assertEqual(ai_env_cmd.cmd_approve(self.root, ["instance-approved", "--instance"], out,
                                                interactive=True, reader=lambda _: "instance-approved"), 0)
        self.assertEqual(ai_env.source_path(self.root).read_bytes(), repo_before)
        instance = ai_env.load(ai_env.instance_source_path(self.root))
        self.assertEqual(instance["rules"][0]["id"], "instance-approved")
        self.assertEqual(instance["rules"][0]["approved"]["by"], "person")
        self.assertEqual(ai_env.pending_rules(self.root), [])
        self.assertIn("instance/harness/environment.json", out.getvalue())
        self.assertEqual([r["id"] for r in ai_env.effective_rules(self.root)],
                         ["ffmpeg", "instance-approved"])


class SettingsIntegrationTest(unittest.TestCase):
    def test_security_base_settings_carries_instance_excludes(self):
        from redemoinho_cli.core.config import settings
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ai_env.save(ai_env.source_path(root), {"schema": 1, "rules": [rule(approved=APPROVED)]})
            ai_env.save(ai_env.instance_source_path(root), {
                "schema": 1,
                "rules": [rule(id="instance-tool", pattern="instance-tool *", approved=APPROVED)]})
            with mock.patch.dict(os.environ, {"REDEMOINHO_ROOT": str(root)}), \
                    mock.patch.object(settings, "_gate_base_settings",
                                      return_value={"permissions": {"deny": []}}):
                base = settings.security_base_settings()
        self.assertEqual(base["sandbox"]["excludedCommands"], ["ffmpeg *", "instance-tool *"])
        self.assertIn("Edit(./instance/harness/environment*.json)", base["permissions"]["deny"])


class RenderTest(unittest.TestCase):
    def test_claude_fragment(self):
        rules = [rule(approved=APPROVED),
                 rule(id="push-origin", kind="allow", pattern="git push origin *", category="network",
                      approved=APPROVED),
                 rule(id="cred", kind="credential_read", category="credential",
                      pattern=CREDENTIAL_PATH, approved=APPROVED)]
        fragment = ai_env_render.claude_fragment(rules)
        self.assertEqual(fragment["sandbox"]["excludedCommands"], ["ffmpeg *"])
        self.assertEqual(fragment["sandbox"]["filesystem"]["allowRead"], [CREDENTIAL_PATH])
        self.assertEqual(fragment["permissions"]["allow"], ["Bash(git push origin:*)"])
        for entry in ai_env_render.BUILTIN_DENY:
            self.assertIn(entry, fragment["permissions"]["deny"])

    def test_extension_point_does_not_change_the_source(self):
        ai_env_render.register("opencode", lambda rules: {"bash": [r["pattern"] for r in rules]})
        self.addCleanup(ai_env_render.RENDERERS.pop, "opencode")
        rules = [rule(approved=APPROVED), rule(id="only-claude", tools=["claude"], approved=APPROVED)]
        out = ai_env_render.render(rules)
        self.assertEqual(out["opencode"], {"bash": ["ffmpeg *"]})
        self.assertEqual(out["claude"]["sandbox"]["excludedCommands"], ["ffmpeg *"])

    def test_merge_is_a_union(self):
        base = {"sandbox": {"excludedCommands": ["a"]}}
        ai_env_render.merge_fragment(base, {"sandbox": {"excludedCommands": ["a", "b"]}})
        self.assertEqual(base["sandbox"]["excludedCommands"], ["a", "b"])


class ExplainTest(unittest.TestCase):
    rules = [rule(id="push", pattern="git push *", category="network", approved=APPROVED),
             rule(id="pr", pattern="gh pr create *", category="network", approved=APPROVED)]
    deny = ["Bash(git push:*)"]

    def layers(self, command):
        found = ai_env_render.explain(command, self.rules, self.deny)["findings"]
        return [(f["layer"], f["detail"]) for f in found]

    def test_permission_beats_sandbox_exception(self):
        self.assertEqual(self.layers("git push -u origin x")[0][0], "permission")

    def test_exception_only_when_alone(self):
        self.assertEqual(self.layers("gh pr create --base main"), [("outside", "")])
        self.assertEqual(self.layers("cd x && gh pr create --base main"), [("sandbox", "compound")])

    def test_hidden_credential_without_exception(self):
        self.assertEqual(self.layers("gh auth status"), [("sandbox", "hidden")])

    def test_bare_pattern_without_star_does_not_match_arguments(self):
        self.assertFalse(ai_env_render.matches("gh pr create", "gh pr create --base main"))
        self.assertTrue(ai_env_render.matches("gh pr create *", "gh pr create"))

    def test_git_push_with_global_options_is_still_blocked(self):
        for command in ("git push", "git push -u origin x", "git -C /r push",
                        "git -c user.name=x push", "cd /r && git push origin x"):
            with self.subTest(command=command):
                found = ai_env_render.explain(command, self.rules, self.deny)["findings"]
                blocked = [f for f in found if f["layer"] in ("permission", "sandbox")]
                self.assertTrue(blocked)
                self.assertTrue(all(ai_env_render.is_git_push(f["command"]) for f in blocked))

    def test_explain_names_publish_instead_of_the_person_push(self):
        for command in ("git push origin x", "git -C /r push origin x"):
            with self.subTest(command=command):
                out = io.StringIO()
                self.assertEqual(ai_env_cmd.cmd_explain(REPO, [command], out), 0)
                self.assertIn("redemoinho publish", out.getvalue())
                self.assertNotIn("Se for preciso", out.getvalue())


if __name__ == "__main__":
    unittest.main()
