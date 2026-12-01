"""CLI do Herdr: `open`, `restart` e `worktree` com o fake registrando argv.

A fixture (fake, repositório, estado e base de caso) está em `herdr_support.py`.
Os testes do adaptador ficam em `test_herdr.py`.
"""
import subprocess
import unittest

from herdr_support import HerdrCase, pane_entry, workspace_entry


class HerdrCliTest(HerdrCase):
    def test_open_without_herdr_exits_one_with_the_install_hint(self):
        env = {key: value for key, value in self.env.items()
               if key not in ("HERDR_BIN_PATH", "FAKE_HERDR_LOG")}
        env["PATH"] = str(self.root / "empty-bin")
        result = self.run_cli("open", str(self.repo), env=env)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("herdr.dev", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_open_runs_workspace_agent_and_token_in_order(self):
        result = self.run_cli("open", str(self.repo), "--agent", "claude", "--label", "demo")
        self.assertEqual(result.returncode, 0, result.stderr)
        entries = self.entries()
        create = next(entry for entry in entries if entry[:2] == ["workspace", "create"])
        agent = next(entry for entry in entries if entry[:2] == ["agent", "start"])
        report = next(entry for entry in entries
                      if entry[:2] == ["workspace", "report-metadata"])
        self.assertEqual(create, ["workspace", "create", "--cwd", str(self.repo),
                                  "--label", "demo", "--focus"])
        self.assertFalse([entry for entry in entries if entry[:2] == ["pane", "split"]],
                         "the main agent owns the workspace root pane: no shell pane to split")
        self.assertEqual(agent[:7], ["agent", "start", "repo", "--kind", "claude",
                                     "--pane", "w1:p1"])
        self.assertEqual(agent[7], "--")
        self.assertIn("--settings", agent)
        self.assertEqual(report[5:], ["--token", "tasks=2", "--token", "next=197",
                                      "--token", "task=Primeira tarefa",
                                      "--token", "desc=fazer a primeira coisa"])
        self.assertFalse([entry for entry in entries if entry[:2] == ["pane", "report-metadata"]],
                         "Herdr already renders agent/title/state; no pane tokens without a consumer")
        self.assertIn("demo", result.stdout)

    def test_open_second_time_focuses_the_existing_workspace(self):
        self.write_state(workspaces=[workspace_entry("w1", self.repo)],
                         panes=[pane_entry("w1", self.repo)])
        result = self.run_cli("open", str(self.repo), "--agent", "claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        entries = self.entries()
        self.assertIn(["workspace", "focus", "w1"], entries)
        for command in (["workspace", "create"], ["pane", "split"], ["agent", "start"]):
            self.assertFalse([entry for entry in entries if entry[:2] == command], command)
        report = next(entry for entry in entries if entry[:2] == ["workspace", "report-metadata"])
        self.assertEqual(report[2], "w1")
        self.assertIn("já estava aberto", result.stdout)

    def test_open_ensure_agent_starts_the_agent_and_publishes_tokens_when_missing(self):
        self.write_state(workspaces=[workspace_entry("w1", self.repo)],
                         panes=[pane_entry("w1", self.repo)])
        result = self.run_cli("open", str(self.repo), "--ensure-agent")
        self.assertEqual(result.returncode, 0, result.stderr)
        entries = self.entries()
        self.assertIn(["workspace", "focus", "w1"], entries)
        self.assertFalse([entry for entry in entries if entry[:2] == ["workspace", "create"]])
        self.assertFalse([entry for entry in entries if entry[:2] == ["pane", "split"]])
        agent = next(entry for entry in entries if entry[:2] == ["agent", "start"])
        self.assertEqual(agent[:6], ["agent", "start", "repo", "--kind", "claude", "--pane"])
        self.assertEqual(agent[6], "w1:p1")
        report = next(entry for entry in entries
                      if entry[:2] == ["workspace", "report-metadata"])
        self.assertEqual(report[5:], ["--token", "tasks=2", "--token", "next=197",
                                      "--token", "task=Primeira tarefa",
                                      "--token", "desc=fazer a primeira coisa"])

    def test_open_ensure_agent_skips_when_an_agent_is_already_live(self):
        self.write_state(workspaces=[workspace_entry("w1", self.repo)],
                         panes=[pane_entry("w1", self.repo, agent="claude")])
        result = self.run_cli("open", str(self.repo), "--ensure-agent")
        self.assertEqual(result.returncode, 0, result.stderr)
        entries = self.entries()
        self.assertFalse([entry for entry in entries if entry[:2] == ["agent", "start"]],
                         "no duplicate agent when one is already live")
        report = next(entry for entry in entries
                      if entry[:2] == ["workspace", "report-metadata"])
        self.assertEqual(report[2], "w1")

    def test_open_prefers_the_callers_workspace_when_the_cwd_matches(self):
        self.write_state(
            workspaces=[workspace_entry("w4", self.repo), workspace_entry("w6", self.repo)],
            panes=[pane_entry("w4", self.repo), pane_entry("w6", self.repo)])
        env = dict(self.env, HERDR_WORKSPACE_ID="w6")
        result = self.run_cli("open", ".", env=env, cwd=self.repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        focus = [entry for entry in self.entries() if entry[:2] == ["workspace", "focus"]]
        self.assertEqual(focus, [["workspace", "focus", "w6"]])

    def test_open_uses_a_free_agent_name_when_the_profile_name_is_live(self):
        self.write_state(agents=[{"name": "claude", "workspace_id": "w5",
                                  "pane_id": "w5:p2"}])
        result = self.run_cli("open", str(self.repo), "--agent", "claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        agent = next(entry for entry in self.entries() if entry[:2] == ["agent", "start"])
        self.assertNotEqual(agent[2], "claude")
        self.assertRegex(agent[2], r"^[a-z][a-z0-9_-]{0,31}$")

    def test_open_agent_name_gets_a_suffix_when_the_repo_base_is_live(self):
        self.write_state(agents=[{"name": "repo"}])
        result = self.run_cli("open", str(self.repo), "--agent", "claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        agent = next(entry for entry in self.entries() if entry[:2] == ["agent", "start"])
        self.assertEqual(agent[2], "repo-2")

    def test_open_other_repo_still_creates_a_workspace(self):
        other = self.root / "other"
        other.mkdir()
        self.write_state(workspaces=[workspace_entry("w4", other)],
                         panes=[pane_entry("w4", other)])
        result = self.run_cli("open", str(self.repo), "--agent", "claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        entries = self.entries()
        self.assertTrue([entry for entry in entries if entry[:2] == ["workspace", "create"]])
        self.assertFalse([entry for entry in entries if entry[:2] == ["workspace", "focus"]])

    def test_tasks_without_herdr_still_lists_the_backlog(self):
        env = {key: value for key, value in self.env.items()
               if key not in ("HERDR_BIN_PATH", "FAKE_HERDR_LOG")}
        env.update(PATH=str(self.root / "empty-bin"), HERDR_WORKSPACE_ID="w1")
        result = self.run_cli("tasks", env=env, cwd=self.repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Primeira tarefa", result.stdout)
        self.assertFalse(self.log.exists())

    def test_open_opencode_sets_the_generated_config_on_the_workspace(self):
        result = self.run_cli("open", str(self.repo), "--agent", "opencode")
        self.assertEqual(result.returncode, 0, result.stderr)
        entries = self.entries()
        create = next(entry for entry in entries if entry[:2] == ["workspace", "create"])
        self.assertIn("OPENCODE_CONFIG=", " ".join(create))
        self.assertFalse([entry for entry in entries if entry[:2] == ["pane", "split"]])
        agent = next(entry for entry in entries if entry[:2] == ["agent", "start"])
        self.assertEqual(agent[6], "w1:p1")
        self.assertIn("--standalone", agent)

    def test_open_accepts_a_worktree_checkout(self):
        checkout = self.root / "worktrees" / "feature"
        checkout.mkdir(parents=True)
        self.write_state(workspaces=[workspace_entry("w4", self.repo)],
                         panes=[pane_entry("w4", self.repo)])
        result = self.run_cli("open", str(checkout), "--agent", "claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        create = next(entry for entry in self.entries() if entry[:2] == ["workspace", "create"])
        self.assertEqual(create[:4], ["workspace", "create", "--cwd", str(checkout)])


    def test_restart_detached_closes_and_recreates_the_agent_space(self):
        self.write_state(workspaces=[workspace_entry("w4", self.repo)],
                         panes=[pane_entry("w4", self.repo)])
        result = self.run_cli("restart", "--detach", str(self.repo), "--session", "work")
        self.assertEqual(result.returncode, 0, result.stderr)
        entries = self.entries()
        close = entries.index(["--session", "work", "workspace", "close", "w4"])
        create = next(index for index, entry in enumerate(entries)
                      if entry[2:4] == ["workspace", "create"])
        agent = next(index for index, entry in enumerate(entries)
                     if entry[2:4] == ["agent", "start"])
        report = next(index for index, entry in enumerate(entries)
                      if entry[2:4] == ["workspace", "report-metadata"])
        self.assertLess(close, create, "close before recreating the space")
        self.assertLess(create, agent, "the new space exists before the agent starts")
        self.assertLess(agent, report, "the tokens are published after the agent")
        for entry in entries:
            with self.subTest(entry=entry):
                self.assertEqual(entry[:2], ["--session", "work"])

    def test_restart_detached_server_stops_and_starts_with_the_target(self):
        prefix = ["--machine", "nas", "--session", "work", "--remote", "desktop@nas"]
        result = self.run_cli("restart", "--detach", "--server", *prefix)
        self.assertEqual(result.returncode, 0, result.stderr)
        entries = self.entries()
        self.assertIn(prefix + ["status", "server", "--json"], entries)
        self.assertIn(prefix + ["server", "stop"], entries)
        self.assertTrue(self.wait_for_entry(prefix + ["server"]),
                        "the headless server starts after the stop")
        for entry in entries:
            with self.subTest(entry=entry):
                self.assertEqual(entry[:len(prefix)], prefix)

    def test_restart_server_refuses_a_stopped_server_without_effect(self):
        self.write_state(server_running=False)
        result = self.run_cli("restart", "--server", "--session", "work")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("nada a reiniciar", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        commands = [entry[2:] for entry in self.entries()]
        self.assertEqual(commands, [["status", "server", "--json"]])

    def test_restart_visible_without_a_workspace_does_nothing(self):
        result = self.run_cli("restart", str(self.repo), "--session", "work")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("nenhum workspace", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        commands = [entry[2:] for entry in self.entries()]
        self.assertNotIn(["workspace", "close", "w4"], commands)
        self.assertFalse([command for command in commands if command[:2] == ["workspace", "create"]])


    def test_open_forwards_the_global_options_to_every_herdr_call(self):
        result = self.run_cli("open", str(self.repo), "--agent", "claude",
                              "--machine", "nas", "--session", "work",
                              "--remote", "desktop@nas")
        self.assertEqual(result.returncode, 0, result.stderr)
        prefix = ["--machine", "nas", "--session", "work", "--remote", "desktop@nas"]
        entries = self.entries()
        self.assertTrue(entries)
        for entry in entries:
            with self.subTest(entry=entry):
                self.assertEqual(entry[:len(prefix)], prefix)

    def test_open_sends_only_the_global_options_given(self):
        result = self.run_cli("open", str(self.repo), "--agent", "claude",
                              "--session", "work")
        self.assertEqual(result.returncode, 0, result.stderr)
        for entry in self.entries():
            with self.subTest(entry=entry):
                self.assertEqual(entry[:2], ["--session", "work"])
                self.assertNotIn("--machine", entry)
                self.assertNotIn("--remote", entry)

    def test_open_refuses_an_invalid_global_option_before_herdr(self):
        for args in (["--machine"], ["--machine="], ["--remote", "-x"]):
            with self.subTest(args=args):
                result = self.run_cli("open", str(self.repo), *args)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertFalse(self.log.exists(), "no Herdr call for an invalid option")

    def test_open_connection_failure_is_one_line_without_retry(self):
        env = dict(self.env, FAKE_HERDR_FAIL="workspace list")
        result = self.run_cli("open", str(self.repo), "--machine", "nas", env=env)
        self.assertEqual(result.returncode, 1, result.stderr)
        lines = [line for line in result.stderr.splitlines() if line.strip()]
        self.assertEqual(len(lines), 1, result.stderr)
        self.assertIn("workspace list", lines[0])
        self.assertNotIn("Traceback", result.stderr)
        attempts = [entry for entry in self.entries() if entry[-2:] == ["workspace", "list"]]
        self.assertEqual(len(attempts), 1, "no blind retry after a connection failure")

    def test_worktree_new_forwards_the_global_options(self):
        subprocess.run(["git", "-C", str(self.repo), "init", "-q", "-b", "main"], check=True)
        result = self.run_cli("worktree", "new", str(self.repo), "feature",
                              "--machine", "nas", "--session", "work",
                              "--remote", "desktop@nas")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.entries()[-1],
                         ["--machine", "nas", "--session", "work", "--remote", "desktop@nas",
                          "worktree", "create", "--cwd", str(self.repo), "--branch", "feature"])

    def test_worktree_list_forwards_only_the_options_given(self):
        subprocess.run(["git", "-C", str(self.repo), "init", "-q", "-b", "main"], check=True)
        result = self.run_cli("worktree", "list", str(self.repo), "--session", "work")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.entries()[-1],
                         ["--session", "work", "worktree", "list", "--cwd", str(self.repo)])

    def test_worktree_connection_failure_is_one_line_without_retry(self):
        subprocess.run(["git", "-C", str(self.repo), "init", "-q", "-b", "main"], check=True)
        env = dict(self.env, FAKE_HERDR_FAIL="worktree create")
        result = self.run_cli("worktree", "new", str(self.repo), "feature",
                              "--machine", "nas", env=env)
        self.assertEqual(result.returncode, 1, result.stderr)
        lines = [line for line in result.stderr.splitlines() if line.strip()]
        self.assertEqual(len(lines), 1, result.stderr)
        self.assertIn("worktree create", lines[0])
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(len(self.entries()), 1, "no blind retry after a connection failure")

    def test_tasks_does_not_accept_the_global_options(self):
        result = self.run_cli("tasks", "--machine", "nas", cwd=self.repo)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertFalse(self.log.exists())

    def test_help_lists_the_global_options(self):
        result = self.run_cli("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        for option in ("--machine", "--session", "--remote"):
            self.assertIn(option, result.stdout)


if __name__ == "__main__":
    unittest.main()
