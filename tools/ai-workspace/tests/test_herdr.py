"""Adaptador `herdr` e opções globais: o fake registra argv e responde JSON.

A fixture (fake, repositório, estado e base de caso) está em `herdr_support.py`.
Os testes da CLI ficam em `test_herdr_cli.py`.
"""
import os
import unittest

from herdr_support import (
    EXPECTED_HERDR_ALLOWED,
    FAKE,
    HERDR,
    HERDR_ALLOWED,
    ROOT,
    HerdrCase,
    callers_of,
    herdr,
    herdr_references,
    pane_entry,
    public_functions,
    workspace_entry,
)


class HerdrAdapterTest(HerdrCase):
    def test_available_uses_the_configured_binary(self):
        self.assertTrue(herdr.available())
        os.environ["HERDR_BIN_PATH"] = str(self.root / "absent")
        self.assertFalse(herdr.available())

    def test_create_workspace_parses_the_result_and_keeps_cwd_and_label(self):
        result = herdr.create_workspace(self.repo, "demo")
        self.assertEqual(result, {"workspace_id": "w1", "tab_id": "t1", "pane_id": "w1:p1"})
        self.assertEqual(self.entries()[-1],
                         ["workspace", "create", "--cwd", str(self.repo), "--label", "demo",
                          "--focus"])

    def test_start_agent_passes_kind_pane_and_extra_arguments(self):
        herdr.start_agent("w1:p2", "claude", "claude", ["--settings", "/tmp/settings.json"])
        self.assertEqual(self.entries()[-1],
                         ["agent", "start", "claude", "--kind", "claude", "--pane", "w1:p2",
                          "--", "--settings", "/tmp/settings.json"])

    def test_report_tasks_accepts_an_empty_metadata_response(self):
        self.fake.write_text(
            FAKE.replace('emit({"result": {"ok": True}})', 'pass'),
            encoding="utf-8",
        )
        self.fake.chmod(0o755)
        result = herdr.report_tasks("w1", [{"id": 197}], 197)
        self.assertEqual(result, {"tasks": 1, "next": "197", "task": "", "desc": ""})

    def test_report_tasks_writes_the_four_backlog_tokens(self):
        herdr.report_tasks("w1", [{"id": 197}, {"id": 198}], 197,
                           task_title="Primeira tarefa", task_desc="fazer a primeira coisa")
        entry = self.entries()[-1]
        self.assertEqual(entry[:5], ["workspace", "report-metadata", "w1", "--source",
                                     "redemoinho.tasks"])
        self.assertEqual(entry[5:], ["--token", "tasks=2", "--token", "next=197",
                                     "--token", "task=Primeira tarefa",
                                     "--token", "desc=fazer a primeira coisa"])

    def test_report_tasks_publishes_only_the_backlog_tokens(self):
        herdr.report_tasks("w1", [{"id": 197}], None)
        entry = self.entries()[-1]
        tokens = [entry[index + 1] for index, item in enumerate(entry) if item == "--token"]
        self.assertEqual(tokens, ["tasks=1", "next=", "task=", "desc="])

    def test_report_tasks_truncates_the_description_token(self):
        result = herdr.report_tasks("w1", [{"id": 197}], 197, task_title="Tarefa",
                                    task_desc="palavra " * 40)
        self.assertEqual(len(result["desc"]), 120)
        self.assertTrue(result["desc"].startswith("palavra palavra"))

    def test_readme_documents_every_published_sidebar_token(self):
        herdr.report_tasks("w1", [], None)
        entry = self.entries()[-1]
        names = [entry[index + 1].split("=", 1)[0]
                 for index, item in enumerate(entry) if item == "--token"]
        readme = (ROOT.parent.parent / "docs" / "tools" / "ai-workspace" / "README.md").read_text(encoding="utf-8")
        self.assertIn("[ui.sidebar.spaces]", readme)
        for name in names:
            self.assertIn(f'"${name}"', readme)

    def test_worktree_create_passes_cwd_branch_and_base(self):
        result = herdr.worktree_create(self.repo, "feature", "origin/main")
        self.assertEqual(result, {"path": "/checkouts/feature", "branch": "feature",
                                  "workspace_id": "w9"})
        self.assertEqual(self.entries()[-1],
                         ["worktree", "create", "--cwd", str(self.repo), "--branch", "feature",
                          "--base", "origin/main"])
        self.assertNotIn("--trust-repository", self.entries()[-1])

    def test_worktree_list_returns_herdr_entries(self):
        entries = herdr.worktree_list(self.repo)
        self.assertEqual(entries, [{"path": "/repo", "branch": "main",
                                    "open_workspace_id": None}])
        self.assertEqual(self.entries()[-1], ["worktree", "list", "--cwd", str(self.repo)])

    def test_find_workspace_matches_the_pane_cwd_and_prefers_the_caller(self):
        other = self.root / "other"
        other.mkdir()
        missing = self.root / "missing"
        missing.mkdir()
        self.write_state(
            workspaces=[workspace_entry("w4", self.repo), workspace_entry("w6", self.repo),
                        workspace_entry("w5", other)],
            panes=[pane_entry("w4", self.repo), pane_entry("w6", self.repo),
                   pane_entry("w5", other)])
        self.assertEqual(herdr.find_workspace(self.repo), "w4")
        self.assertEqual(herdr.find_workspace(self.repo, prefer="w6"), "w6")
        self.assertEqual(herdr.find_workspace(other), "w5")
        self.assertEqual(herdr.find_workspace(missing), "")

    def test_focus_workspace_calls_herdr_with_the_id(self):
        self.assertEqual(herdr.focus_workspace("w6"), "w6")
        self.assertEqual(self.entries()[-1], ["workspace", "focus", "w6"])

    def test_agent_kind_returns_the_first_agent_pane_of_the_workspace(self):
        self.write_state(
            workspaces=[workspace_entry("w4", self.repo), workspace_entry("w5", self.repo)],
            panes=[pane_entry("w4", self.repo, "w4:p1"),
                   pane_entry("w4", self.repo, "w4:p2", agent="opencode"),
                   pane_entry("w5", self.repo, "w5:p1", agent="claude")])
        self.assertEqual(herdr.agent_kind("w4"), "opencode")
        self.assertEqual(herdr.agent_kind("w9"), "")
        self.assertEqual(self.entries()[-1], ["pane", "list"])

    def test_agent_kind_is_empty_when_the_workspace_has_no_agent(self):
        self.write_state(workspaces=[workspace_entry("w4", self.repo)],
                         panes=[pane_entry("w4", self.repo)])
        self.assertEqual(herdr.agent_kind("w4"), "")

    def test_idle_pane_returns_the_first_pane_without_an_agent(self):
        self.write_state(workspaces=[workspace_entry("w4", self.repo)],
                         panes=[pane_entry("w4", self.repo, "w4:p1"),
                                pane_entry("w4", self.repo, "w4:p2", agent="claude"),
                                pane_entry("w4", self.repo, "w4:p3")])
        self.assertEqual(herdr.idle_pane("w4"), "w4:p1")
        self.assertEqual(herdr.idle_pane("w9"), "")

    def test_agent_name_is_sanitized_and_free_among_live_agents(self):
        spaced = self.root / "My Repo!"
        spaced.mkdir()
        self.assertEqual(herdr.agent_name(spaced), "my-repo")
        numbered = self.root / "2026-tool"
        numbered.mkdir()
        self.assertEqual(herdr.agent_name(numbered), "repo-2026-tool")
        self.write_state(agents=[{"name": "repo"}, {"name": "claude"}])
        self.assertEqual(herdr.agent_name(self.repo), "repo-2")

    def test_worktree_remove_uses_force_only_when_asked(self):
        self.assertEqual(herdr.worktree_remove("w9"), {"path": "/checkouts/feature",
                                                       "forced": False})
        self.assertEqual(self.entries()[-1], ["worktree", "remove", "--workspace", "w9"])
        self.assertEqual(herdr.worktree_remove("w9", force=True), {"path": "/checkouts/feature",
                                                                   "forced": True})
        self.assertEqual(self.entries()[-1],
                         ["worktree", "remove", "--workspace", "w9", "--force"])
        self.assertNotIn("--trust-repository", self.entries()[-1])


class HerdrTargetTest(HerdrCase):
    def test_target_prefix_goes_before_the_subcommand_in_fixed_order(self):
        target = herdr.Target(remote="desktop@nas", session="work", machine="nas")
        herdr.create_workspace(self.repo, "demo", target=target)
        self.assertEqual(self.entries()[-1],
                         ["--machine", "nas", "--session", "work", "--remote", "desktop@nas",
                          "workspace", "create", "--cwd", str(self.repo), "--label", "demo",
                          "--focus"])

    def test_target_is_forwarded_by_every_herdr_call(self):
        target = herdr.Target(machine="nas")
        herdr.find_workspace(self.repo, target=target)
        herdr.focus_workspace("w1", target=target)
        herdr.agent_kind("w1", target=target)
        herdr.agent_name(self.repo, target=target)
        herdr.report_tasks("w1", [], None, target=target)
        herdr.start_agent("w1:p1", "claude", "repo", target=target)
        herdr.worktree_create(self.repo, "feature", target=target)
        herdr.worktree_list(self.repo, target=target)
        herdr.worktree_remove("w9", target=target)
        entries = self.entries()
        self.assertTrue(entries)
        for entry in entries:
            with self.subTest(entry=entry):
                self.assertEqual(entry[:2], ["--machine", "nas"])

    def test_target_omits_the_options_not_given(self):
        herdr.focus_workspace("w1", target=herdr.Target(session="work"))
        self.assertEqual(self.entries()[-1], ["--session", "work", "workspace", "focus", "w1"])
        self.assertNotIn("--machine", self.entries()[-1])
        self.assertNotIn("--remote", self.entries()[-1])

    def test_target_parse_accepts_space_and_equals_forms_anywhere(self):
        target, rest = herdr.Target.parse(
            ["repo", "--machine=nas", "--session", "work", "--remote", "desktop@nas"])
        self.assertEqual(rest, ["repo"])
        self.assertEqual(target.prefix(),
                         ["--machine", "nas", "--session", "work", "--remote", "desktop@nas"])
        empty, rest = herdr.Target.parse(["repo", "feature"])
        self.assertEqual(rest, ["repo", "feature"])
        self.assertEqual(empty.prefix(), [])

    def test_target_parse_refuses_a_missing_or_option_like_value(self):
        for argv in (["--machine"], ["--machine="], ["--session", "--remote", "host"],
                     ["--remote", ""], ["--remote", "-x"]):
            with self.subTest(argv=argv), self.assertRaises(ValueError):
                herdr.Target.parse(argv)


class HerdrBrakeTest(unittest.TestCase):
    """`src/herdr.py` is a minimal wrapper: a public function only lives with a real consumer."""

    def test_public_functions_are_the_top_level_defs_without_underscore(self):
        text = ("def available():\n    pass\n\ndef _private():\n    pass\n\n"
                "class C:\n    def method(self):\n        pass\n")
        self.assertEqual(public_functions(text), ["available"])

    def test_definition_import_and_string_are_not_callers(self):
        text = 'import herdr\nfrom herdr import version\n"herdr.available"\n'
        self.assertEqual(herdr_references(text), set())

    def test_attribute_and_from_import_count_as_callers(self):
        self.assertEqual(herdr_references("import herdr\nherdr.available()\n"), {"available"})
        self.assertEqual(herdr_references("from herdr import version\nversion()\n"), {"version"})
        self.assertEqual(herdr_references("import herdr as h\nh.worktree_list(1)\n"),
                         {"worktree_list"})

    def test_every_public_function_has_a_caller_outside_tests(self):
        names = public_functions(HERDR.read_text(encoding="utf-8"))
        referenced = callers_of(names)
        missing = sorted(name for name in names
                         if name not in referenced and name not in HERDR_ALLOWED)
        self.assertEqual(
            missing, [],
            "src/herdr.py is a minimal wrapper: every public function needs a caller in src/ or "
            "herdr-plugin/ (tests/ does not count); orphans: " + ", ".join(missing)
            + " (ARCH.md, Integração externa)",
        )

    def test_allowlist_is_exactly_empty(self):
        self.assertEqual(set(HERDR_ALLOWED), EXPECTED_HERDR_ALLOWED)

    def test_every_exception_has_a_reason(self):
        for name, reason in HERDR_ALLOWED.items():
            with self.subTest(function=name):
                self.assertTrue(reason.strip(), f"{name} needs a reason")


if __name__ == "__main__":
    unittest.main()
