"""Tests for the forced harness mechanism: the Claude Code hook and the settings renderer.

Every test builds a fixture harness (enforced.yaml, CLAUDE.md and rules/*.md) in a temporary
directory and points AT_HARNESS_DIR and AT_HARNESS_STATE at it, so neither the development harness
nor the real cache is read or written. The hook is exercised as a child process with simulated
stdin, the same way Claude Code invokes it."""
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
HARNESS = ROOT / "security" / "gate.py"
REPO_SETTINGS = ROOT / "security" / "settings.json"
PRODUCTION_COMMAND = '"${WS_PYTHON:-python3}" "$HOME/.local/share/ai-workspace/security/gate.py"'

CLAUDE_MD = "# Harness entry\n\nRead the rules before working.\n"
AGENTS_MD = "# Agents\n\nOne slice at a time.\n"

HARNESS_POLICY = """\
versao: 1
itens:
  - id: F03
    regra: "Root uses pkexec, never sudo"
    texto: rules/conversation.md
    tipo: deny
    alvo: Bash
    padrao: "sudo *"

  - id: F05
    regra: "No plaintext secret in the repo"
    texto: rules/secrets.md
    tipo: deny
    alvo: "Write|Edit"
    padrao:
      - "**/.env"
      - "**/*.pem"

  - id: F07
    regra: "Read the harness before writing"
    texto: rules/agents.md
    tipo: lembrete
    alvo: "Write|Edit|NotebookEdit"
    failure: "open"

  - id: F15
    regra: "Dispatch a subagent only for a refined and reserved backlog item"
    texto: HARNESS.md
    tipo: hook
    alvo: "Task|Agent"
    falha: "fechar"
"""
HARNESS_POLICY_NO_F07 = """\
versao: 1
itens:
  - id: F03
    regra: "Root uses pkexec, never sudo"
    tipo: deny
    alvo: Bash
    padrao: "sudo *"
"""
HARNESS_POLICY_OTHER_RULE = """\
versao: 1
itens:
  - id: F03
    regra: "Root uses doas, never sudo"
    tipo: deny
    alvo: Bash
    padrao: "doas *"

  - id: F07
    regra: "Read the harness before writing"
    texto: rules/agents.md
    tipo: lembrete
    alvo: "Write|Edit|NotebookEdit"
"""


SECRETS = (".ssh", ".config/sops/age", ".config/painel", ".config/gh", ".config/sunshine/credentials")
BRAKES = (".config/git/hooks", ".config/ai-workspace/state", ".config/systemd/user")
FIXTURE_LISTS = """
listas:
  segredos:
    - "~/.ssh/**"
    - "~/.config/sops/age/**"
    - "~/.config/painel/**"
    - "~/.config/gh/**"
    - "~/.config/sunshine/credentials/**"
  freios:
    - "~/.config/git/hooks/**"
    - "~/.config/ai-workspace/state/**"
    - "~/.config/ai-workspace/config.yaml"
    - "~/.config/systemd/user/**"
"""


class HarnessTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()
        self.home = self.root / "home"
        self.harness = self.root / "harness"
        self.state = self.root / "state"
        self.outside = self.root / "outside"
        self.repo = self.root / "repo"
        for folder in (self.home, self.harness / "regras", self.state, self.outside, self.repo):
            folder.mkdir(parents=True)
        # The dispatch gate stops at the git root: the repo has one, the free folder has another
        # one without a backlog/backlog.jsonl, so it must pass.
        (self.root / ".git").mkdir()
        (self.repo / ".git").mkdir()
        (self.harness / "CLAUDE.md").write_text(CLAUDE_MD, encoding="utf-8")
        (self.harness / "regras" / "agents.md").write_text(AGENTS_MD, encoding="utf-8")
        (self.harness / "regras" / "conversation.md").write_text("# Conversation\n", encoding="utf-8")
        self.write_harness(HARNESS_POLICY)

    def write_harness(self, text):
        if "listas:" not in text:
            text += FIXTURE_LISTS
        (self.harness / "enforced.yaml").write_text(text, encoding="utf-8")

    def env(self):
        env = dict(os.environ, HOME=str(self.home), AT_HARNESS_DIR=str(self.harness),
                   AT_HARNESS_STATE=str(self.state), REDEMOINHO_SESSION="sess-a")
        env.pop("WS_PYTHON", None)   # the launcher exports it; a set value changes the rendered hook command
        return env

    def run_hook(self, payload, raw=None):
        data = raw if raw is not None else json.dumps(payload)
        return subprocess.run([sys.executable, str(HARNESS)], input=data, env=self.env(),
                              capture_output=True, text=True, check=False)

    def hook_output(self, payload, raw=None):
        proc = self.run_hook(payload, raw)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc, json.loads(proc.stdout) if proc.stdout.strip() else None

    def render(self, *args):
        return subprocess.run([sys.executable, str(HARNESS), "render", *args], env=self.env(),
                              capture_output=True, text=True, check=False)

    def session_start(self, session_id="sess-1"):
        return {"hook_event_name": "SessionStart", "session_id": session_id, "source": "startup"}

    def prompt(self, session_id="sess-1"):
        return {"hook_event_name": "UserPromptSubmit", "session_id": session_id, "prompt": "hi"}

    def read(self, path, session_id="sess-1"):
        return {"hook_event_name": "PostToolUse", "session_id": session_id, "tool_name": "Read",
                "tool_input": {"file_path": str(path)}}

    def write(self, session_id="sess-1", tool="Write", **extra):
        payload = {"hook_event_name": "PreToolUse", "session_id": session_id, "tool_name": tool,
                   "tool_input": {"file_path": str(self.outside / "file.txt")}}
        payload.update(extra)
        return payload

    def backlog_item(self, item_id=7, status="ready", session="sess-a"):
        fields = {"Descrição": "uma tarefa", "Categoria": "HARNESS.md", "Tipo": "feature",
                  "Pilar": "harness", "Prioridade": "P0", "Status": status}
        if session:
            fields["Sessão"] = session
        return {"record": "task", "id": item_id, "title": "Tarefa",
                "section": "refinadas", "fields": fields}

    def write_backlog(self, *items):
        folder = self.repo / "backlog"
        folder.mkdir(exist_ok=True)
        rows = [{"record": "meta", "schema": 1, "next_id": 99}, *items]
        (folder / "backlog.jsonl").write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")

    def task(self, prompt, subagent_type="general-purpose", tool="Task", cwd=None):
        return {"hook_event_name": "PreToolUse", "session_id": "sess-1", "tool_name": tool,
                "cwd": str(cwd or self.repo),
                "tool_input": {"description": "tarefa", "prompt": prompt,
                               "subagent_type": subagent_type}}

    def decision(self, payload):
        _, output = self.hook_output(payload)
        return (output or {}).get("hookSpecificOutput", {})

    # 1 ---------------------------------------------------------------------------------------
    def test_session_start_injects_installed_harness_texts(self):
        _, output = self.hook_output(self.session_start())
        specific = output["hookSpecificOutput"]
        self.assertEqual(specific["hookEventName"], "SessionStart")
        context = specific["additionalContext"]
        self.assertIn("Harness entry", context)
        self.assertIn("Read the rules before working.", context)
        self.assertIn("One slice at a time.", context)
        self.assertIn("## CLAUDE.md", context)
        self.assertIn("## regras/agents.md", context)

    def test_session_start_prefers_harness_md(self):
        (self.harness / "HARNESS.md").write_text("# HARNESS.md\n\nSingle file rule.\n",
                                                 encoding="utf-8")
        _, output = self.hook_output(self.session_start())
        context = output["hookSpecificOutput"]["additionalContext"]
        self.assertIn("## HARNESS.md", context)
        self.assertIn("Single file rule.", context)
        self.assertNotIn("## CLAUDE.md", context)
        self.assertNotIn("## rules/agents.md", context)

    # 2 ---------------------------------------------------------------------------------------
    def test_user_prompt_submit_injects_reminder_from_f07(self):
        _, output = self.hook_output(self.prompt())
        specific = output["hookSpecificOutput"]
        self.assertEqual(specific["hookEventName"], "UserPromptSubmit")
        context = specific["additionalContext"]
        self.assertIn("Read the harness before writing", context)
        self.assertIn("rules/agents.md", context)
        self.assertIn("not read", context)

    def test_user_prompt_submit_reports_read_session(self):
        self.run_hook(self.read(self.harness / "CLAUDE.md"))
        _, output = self.hook_output(self.prompt())
        self.assertIn("read in this session", output["hookSpecificOutput"]["additionalContext"])

    # 3 ---------------------------------------------------------------------------------------
    def test_write_is_denied_before_reading_the_harness(self):
        for tool in ("Write", "Edit", "NotebookEdit"):
            with self.subTest(tool=tool):
                specific = self.decision(self.write(tool=tool))
                self.assertEqual(specific.get("permissionDecision"), "deny")
                self.assertIn("Read", specific.get("permissionDecisionReason", ""))

    # 4 ---------------------------------------------------------------------------------------
    def test_reading_a_harness_file_unlocks_the_next_write(self):
        proc, _ = self.hook_output(self.read(self.harness / "regras" / "agents.md"))
        self.assertEqual(proc.stdout.strip(), "")
        proc, output = self.hook_output(self.write())
        self.assertEqual(proc.stdout.strip(), "")
        self.assertIsNone(output)

    # 5 ---------------------------------------------------------------------------------------
    def test_reading_outside_the_harness_does_not_mark(self):
        target = self.outside / "note.md"
        target.write_text("not the harness\n", encoding="utf-8")
        self.run_hook(self.read(target))
        specific = self.decision(self.write())
        self.assertEqual(specific.get("permissionDecision"), "deny")

    def test_subagent_is_exempt_from_the_gate(self):
        specific = self.decision(self.write(agent_id="agent-1"))
        self.assertEqual(specific, {})

    # 5a: dispatch gate (F15) --------------------------------------------------------------------
    def test_dispatch_without_an_item_is_denied(self):
        self.write_backlog(self.backlog_item())
        specific = self.decision(self.task("Implemente a tarefa."))
        self.assertEqual(specific.get("permissionDecision"), "deny")
        self.assertIn("não cita item", specific.get("permissionDecisionReason", ""))

    def test_dispatch_of_an_unrefined_item_is_denied(self):
        self.write_backlog(self.backlog_item(status="blocked: decisão X"))
        specific = self.decision(self.task("Implemente o item #7."))
        self.assertEqual(specific.get("permissionDecision"), "deny")
        self.assertIn("#7", specific.get("permissionDecisionReason", ""))
        self.assertIn("não está refinado", specific.get("permissionDecisionReason", ""))

    def test_dispatch_of_another_sessions_item_is_denied(self):
        self.write_backlog(self.backlog_item(session="sess-b"))
        specific = self.decision(self.task("item 7"))
        self.assertEqual(specific.get("permissionDecision"), "deny")
        self.assertIn("sess-b", specific.get("permissionDecisionReason", ""))

    def test_dispatch_of_an_unreserved_item_is_denied(self):
        self.write_backlog(self.backlog_item(session=""))
        specific = self.decision(self.task("#7"))
        self.assertEqual(specific.get("permissionDecision"), "deny")
        self.assertIn("não está reservado", specific.get("permissionDecisionReason", ""))

    def test_dispatch_of_a_missing_item_is_denied(self):
        self.write_backlog(self.backlog_item())
        specific = self.decision(self.task("#99"))
        self.assertEqual(specific.get("permissionDecision"), "deny")
        self.assertIn("#99", specific.get("permissionDecisionReason", ""))

    def test_dispatch_of_a_ready_reserved_item_passes(self):
        self.write_backlog(self.backlog_item())
        for prompt in ("#7", "item 7", "item #7"):
            with self.subTest(prompt=prompt):
                self.assertEqual(self.decision(self.task(prompt)), {})

    def test_dispatch_gates_the_agent_tool_too(self):
        self.write_backlog(self.backlog_item())
        specific = self.decision(self.task("Implemente.", tool="Agent"))
        self.assertEqual(specific.get("permissionDecision"), "deny")

    def test_read_only_subagents_are_exempt(self):
        self.write_backlog(self.backlog_item())
        for subagent_type in ("Explore", "Plan"):
            with self.subTest(subagent_type=subagent_type):
                self.assertEqual(self.decision(self.task("Busque onde fica X.",
                                                          subagent_type=subagent_type)), {})

    def test_dispatch_without_a_backlog_passes(self):
        self.assertEqual(self.decision(self.task("Busque X.", cwd=self.outside)), {})

    def test_removing_f15_disables_the_dispatch_gate(self):
        self.write_backlog(self.backlog_item())
        self.write_harness(HARNESS_POLICY_NO_F07)
        self.assertEqual(self.decision(self.task("Implemente.")), {})

    def test_dispatch_gate_fails_closed_on_unreadable_rules(self):
        self.write_backlog(self.backlog_item())
        (self.harness / "enforced.yaml").unlink()
        specific = self.decision(self.task("Implemente."))
        self.assertEqual(specific.get("permissionDecision"), "deny")
        self.assertIn("falha fechada", specific.get("permissionDecisionReason", ""))

    # 5b --------------------------------------------------------------------------------------
    def test_harness_md_path_is_in_reminder_and_denial(self):
        entry = self.harness / "HARNESS.md"
        entry.write_text("# HARNESS.md\n\nSingle file rule.\n", encoding="utf-8")
        _, output = self.hook_output(self.prompt())
        self.assertIn(str(entry), output["hookSpecificOutput"]["additionalContext"])
        specific = self.decision(self.write())
        self.assertEqual(specific.get("permissionDecision"), "deny")
        self.assertIn(str(entry), specific.get("permissionDecisionReason", ""))

    def test_reading_harness_md_unlocks_the_write(self):
        entry = self.harness / "HARNESS.md"
        entry.write_text("# HARNESS.md\n\nSingle file rule.\n", encoding="utf-8")
        self.run_hook(self.read(entry))
        self.assertEqual(self.decision(self.write()), {})

    def test_missing_harness_md_does_not_block_writes(self):
        (self.harness / "CLAUDE.md").unlink()
        missing = self.harness / "HARNESS.md"
        self.assertEqual(self.decision(self.write()), {})
        self.assertEqual(self.decision(self.write(tool="Edit")), {})
        self.assertEqual(self.decision(self.write(tool="NotebookEdit")), {})
        _, output = self.hook_output(self.prompt())
        context = output["hookSpecificOutput"]["additionalContext"]
        self.assertIn(f"does not exist at {missing}", context)
        self.assertIn("redemoinho harness update", context)
        self.assertNotIn("blocked until", context)

    def test_legacy_claude_md_is_still_the_entry(self):
        _, output = self.hook_output(self.prompt())
        self.assertIn(str(self.harness / "CLAUDE.md"), output["hookSpecificOutput"]["additionalContext"])
        specific = self.decision(self.write())
        self.assertEqual(specific.get("permissionDecision"), "deny")
        self.assertIn(str(self.harness / "CLAUDE.md"), specific.get("permissionDecisionReason", ""))

    # 6 ---------------------------------------------------------------------------------------
    def test_removing_f07_in_yaml_disables_the_gate_and_reminder(self):
        self.write_harness(HARNESS_POLICY_NO_F07)
        proc, output = self.hook_output(self.prompt())
        self.assertEqual(proc.stdout.strip(), "")
        self.assertIsNone(output)
        proc, output = self.hook_output(self.write())
        self.assertEqual(proc.stdout.strip(), "")
        self.assertIsNone(output)

    def test_changing_f03_in_yaml_changes_the_rendered_deny(self):
        self.write_harness(HARNESS_POLICY_OTHER_RULE)
        target = self.root / "settings.json"
        proc = self.render("--out", str(target))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        deny = json.loads(target.read_text(encoding="utf-8"))["permissions"]["deny"]
        self.assertIn("Bash(doas:*)", deny)
        self.assertNotIn("Bash(sudo:*)", deny)

    # 7 ---------------------------------------------------------------------------------------
    def test_invalid_input_fails_open(self):
        """The reminders (not the security part) stay open on junk that is valid JSON."""
        cases = [
            "[]",
            json.dumps({"hook_event_name": "PreToolUse", "session_id": "../escape",
                        "tool_name": "Write", "tool_input": {"file_path": str(self.outside / "f")}}),
            json.dumps({"hook_event_name": "Nope", "session_id": "sess-1"}),
        ]
        for raw in cases:
            with self.subTest(raw=raw):
                proc = self.run_hook(None, raw=raw)
                self.assertEqual(proc.returncode, 0)
                self.assertEqual(proc.stdout.strip(), "")

    # security gate: fails closed ----------------------------------------------------------------
    def denied(self, payload):
        proc, output = self.hook_output(payload)
        specific = (output or {}).get("hookSpecificOutput", {})
        return specific.get("permissionDecision") == "deny", specific.get("permissionDecisionReason", "")

    def test_unparseable_stdin_is_refused(self):
        for raw in ("not json", ""):
            with self.subTest(raw=raw):
                proc = self.run_hook(None, raw=raw)
                self.assertEqual(proc.returncode, 2)
                self.assertIn("falha fechada", proc.stderr)

    def test_missing_rules_deny_a_security_tool(self):
        (self.harness / "enforced.yaml").unlink()
        ok, reason = self.denied(self.write())
        self.assertTrue(ok)
        self.assertIn("falha fechada", reason)

    def test_missing_lists_deny_a_security_tool(self):
        (self.harness / "enforced.yaml").write_text(HARNESS_POLICY_OTHER_RULE, encoding="utf-8")
        ok, reason = self.denied(self.write())
        self.assertTrue(ok)
        self.assertIn("listas.segredos", reason)

    def test_security_tool_without_tool_input_is_denied(self):
        payload = {"hook_event_name": "PreToolUse", "session_id": "s", "tool_name": "Bash"}
        self.assertTrue(self.denied(payload)[0])

    def test_non_security_events_stay_open_without_rules(self):
        (self.harness / "enforced.yaml").unlink()
        for payload in (self.prompt(), self.session_start(), self.read(self.outside / "f")):
            with self.subTest(event=payload["hook_event_name"]):
                proc = self.run_hook(payload)
                self.assertEqual(proc.returncode, 0)

    def test_security_denial_ignores_session_id_and_subagent_exemption(self):
        target = str(self.home / ".config" / "git" / "hooks" / "x")
        for extra in ({}, {"agent_id": "sub-1"}, {"session_id": "../bad"}):
            payload = {"hook_event_name": "PreToolUse", "session_id": "sess-1", "tool_name": "Write",
                       "tool_input": {"file_path": target}}
            payload.update(extra)
            with self.subTest(extra=extra):
                self.assertTrue(self.denied(payload)[0])

    # security gate: one test per list entry of the Aceite --------------------------------------
    def test_every_secret_is_denied_to_every_reading_tool(self):
        for entry in SECRETS:
            base = str(self.home / entry)
            for tool, key in (("Read", "file_path"), ("Glob", "path"), ("Grep", "path")):
                with self.subTest(entry=entry, tool=tool):
                    payload = {"hook_event_name": "PreToolUse", "session_id": "s", "tool_name": tool,
                               "tool_input": {key: base + "/file"}}
                    self.assertTrue(self.denied(payload)[0])
            for command in (f"cat ~/{entry}/file", f"cat $HOME/{entry}/file",
                            f"cat ${{HOME}}/{entry}/file", f"cat {base}/file", f"cd ~/{entry} && ls"):
                with self.subTest(entry=entry, command=command):
                    payload = {"hook_event_name": "PreToolUse", "session_id": "s", "tool_name": "Bash",
                               "tool_input": {"command": command}}
                    self.assertTrue(self.denied(payload)[0])

    def test_every_brake_is_denied_to_writes(self):
        for entry in BRAKES:
            base = str(self.home / entry)
            for tool in ("Write", "Edit", "NotebookEdit"):
                key = "notebook_path" if tool == "NotebookEdit" else "file_path"
                with self.subTest(entry=entry, tool=tool):
                    payload = {"hook_event_name": "PreToolUse", "session_id": "s", "tool_name": tool,
                               "tool_input": {key: base + "/x"}}
                    self.assertTrue(self.denied(payload)[0])
            for command in (f"echo x > ~/{entry}/x", f"tee $HOME/{entry}/x", f"rm {base}/x"):
                with self.subTest(entry=entry, command=command):
                    payload = {"hook_event_name": "PreToolUse", "session_id": "s", "tool_name": "Bash",
                               "tool_input": {"command": command}}
                    self.assertTrue(self.denied(payload)[0])

    def test_symlink_into_a_secret_is_denied(self):
        (self.home / ".ssh").mkdir()
        link = self.outside / "innocent"
        link.symlink_to(self.home / ".ssh")
        payload = {"hook_event_name": "PreToolUse", "session_id": "s", "tool_name": "Read",
                   "tool_input": {"file_path": str(link / "id_ed25519")}}
        self.assertTrue(self.denied(payload)[0])

    def test_ordinary_use_is_not_denied(self):
        for payload in (
            {"tool_name": "Read", "tool_input": {"file_path": str(self.outside / "a.txt")}},
            {"tool_name": "Read", "tool_input": {"file_path": str(self.home / ".config" / "ghostty" / "c")}},
            {"tool_name": "Bash", "tool_input": {"command": "ls ~/.config/git"}},
            {"tool_name": "Bash", "tool_input": {"command": "cat ~/.config/git/hooks/pre-commit"}},
            {"tool_name": "Bash", "tool_input": {"command": "ls ~/.sshfoo"}},
        ):
            with self.subTest(payload=payload):
                payload = dict(payload, hook_event_name="PreToolUse", session_id="s")
                self.assertFalse(self.denied(payload)[0])

    # 8 ---------------------------------------------------------------------------------------
    def test_render_registers_hooks_and_every_deny(self):
        target = self.root / "settings.json"
        proc = self.render("--out", str(target))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        settings = json.loads(target.read_text(encoding="utf-8"))

        hooks = settings["hooks"]
        self.assertEqual(set(hooks), {"SessionStart", "UserPromptSubmit", "PostToolUse", "PreToolUse"})
        for event in ("SessionStart", "UserPromptSubmit"):
            self.assertEqual(hooks[event][0]["hooks"][0]["command"], PRODUCTION_COMMAND)
        self.assertEqual(hooks["PostToolUse"][0]["matcher"], "Read")
        self.assertEqual(hooks["PreToolUse"][0]["matcher"],
                         "Write|Edit|NotebookEdit|Read|Glob|Grep|Bash|Task|Agent")
        self.assertEqual(hooks["PostToolUse"][0]["hooks"][0]["command"], PRODUCTION_COMMAND)
        self.assertEqual(hooks["PreToolUse"][0]["hooks"][0]["command"], PRODUCTION_COMMAND)

        deny = settings["permissions"]["deny"]
        for entry in ("Bash(sudo:*)", "Edit(./**/.env)", "Edit(./**/*.pem)"):
            self.assertIn(entry, deny)
        self.assertFalse(any(entry.startswith("Write(") for entry in deny))
        self.assertFalse(any(".example" in entry for entry in deny))

    def test_render_is_deterministic(self):
        first, second = self.root / "a.json", self.root / "b.json"
        self.assertEqual(self.render("--out", str(first)).returncode, 0)
        self.assertEqual(self.render("--out", str(second)).returncode, 0)
        self.assertEqual(first.read_bytes(), second.read_bytes())

    # 9 ---------------------------------------------------------------------------------------
    def test_artifacts_have_no_fixed_machine_path(self):
        for path in (HARNESS, REPO_SETTINGS):
            with self.subTest(path=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("/home/", text)
                self.assertNotIn("/mnt/", text)

    def test_repository_settings_is_the_rendered_production_harness(self):
        """The committed settings.json must be reproducible from the installed enforced.yaml."""
        self.assertTrue(REPO_SETTINGS.is_file())
        settings = json.loads(REPO_SETTINGS.read_text(encoding="utf-8"))
        self.assertIn("Bash(sudo:*)", settings["permissions"]["deny"])
        self.assertIn("Edit(./**/.env)", settings["permissions"]["deny"])
        self.assertEqual(settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"], PRODUCTION_COMMAND)


class YamlSubsetTest(unittest.TestCase):
    def test_harness_fixture_parses(self):
        sys.path.insert(0, str(ROOT / "security"))
        try:
            import gate
        finally:
            sys.path.pop(0)
        document = gate.yaml_loads(textwrap.dedent(HARNESS_POLICY))
        self.assertEqual(document["versao"], 1)
        self.assertEqual([item["id"] for item in document["itens"]], ["F03", "F05", "F07", "F15"])
        self.assertEqual(document["itens"][1]["padrao"], ["**/.env", "**/*.pem"])
        self.assertEqual(document["itens"][2]["alvo"], "Write|Edit|NotebookEdit")


class HarnessRulesTest(unittest.TestCase):
    """The written harness must state the new default: the AI writes code and tests together.

    HARNESS.md is not versioned: it is generated from the canonical JSONL state
    (`decisions.harness_digest`, see installer.py). The test renders that text from the module, in
    memory, instead of reading a tracked file or the harness installed on the machine. The budget is
    lifted only here so the full decision text is visible: the installed digest shortens each line
    to fit.
    """

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT))
        try:
            from redemoinho_cli.features.decisions import records as decisions
        finally:
            sys.path.pop(0)
        cls.text = decisions.render_harness(decisions.load_decisions(), max_bytes=10 ** 9)

    def rule_text(self):
        return re.sub(r"\s+", " ", self.text).casefold()

    def test_tests_start_with_the_code(self):
        text = self.rule_text()
        self.assertIn("escreve junto com o código", text)
        self.assertIn("não é opcional", text)
        self.assertIn("roda a validação e devolve números", text)
        self.assertIn("exceção ou pr", text)

    def test_little_assistance_is_the_default(self):
        text = self.rule_text()
        self.assertIn("pouca intervenção", text)
        self.assertIn("decide a implementação", text)
        self.assertIn("só pergunta à pessoa em três casos", text)
        self.assertIn("bypasspermissions", text)

    def test_harness_requires_headless_tests(self):
        text = self.rule_text()
        self.assertIn("roda headless", text)
        self.assertIn("chromium headless", text)
        self.assertIn("desktop da pessoa", text)

    def test_sessions_live_in_backlog_not_tmp_nor_home(self):
        text = self.rule_text()
        self.assertIn("backlog/sessao-<slug>.json", text)
        self.assertIn("backlog/sessoes.log", text)
        self.assertNotIn("/tmp/pendencia", text)
        self.assertNotIn("pendencias/", text)
        self.assertNotIn("~/.pendencia", text)
        self.assertNotIn("xdg_state_home", text)


if __name__ == "__main__":
    unittest.main()
