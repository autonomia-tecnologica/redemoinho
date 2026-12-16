"""Render the AI environment rules into each tool's own configuration, and explain which layer blocks
a command.

`RENDERERS` is the extension point: a tool is a function from the approved rules that apply to it to a
settings fragment. Adding opencode means calling `register("opencode", function)`; the source of the
rules does not change, and a rule can narrow itself to some tools with its `tools` key.

Where each Claude Code field has to live to hold (docs: code.claude.com sandboxing, settings and
permissions pages, read on 2026-12-11):
  sandbox.excludedCommands        any scope; arrays merge. Skips the sandbox only; it grants no permission.
  sandbox.filesystem.allowRead    user settings (the documented place to re-allow a hidden credential path).
  permissions.allow               any scope; a project-level allow only counts after the folder is trusted.
  permissions.deny                any scope; applied at once; deny beats ask beats allow in every scope.
The generated per-profile `--settings` file and the person's `~/.claude/settings.json` both receive the
fragment (`core.config.settings.security_base_settings` and `features.harness.hooks.install_claude_hooks`).
"""
import re

from redemoinho_cli.base.i18n import t
from redemoinho_cli.core.ai_env.rules import COMPOUND, TOOL_NAME, EnvError

# Commands the tool refuses to let the agent run on its own, whatever the rules say: the person approves
# and edits the source of the rules, the session proposes.
BUILTIN_DENY = (
    "Bash(redemoinho harness approve:*)",
    "Bash(redemoinho harness reject:*)",
    "Edit(./docs/harness/environment.json)",
    "Edit(./instance/harness/environment*.json)",
)
# Hosts of credentials that the sandbox hides: a sandboxed run of these fails with "not logged in".
CREDENTIAL_GIT = ("push", "pull", "fetch", "clone", "ls-remote")
CREDENTIAL_TOOLS = ("gh", "sftp", "aws", "gcloud", "az", "vault", "terraform")
SPLIT = re.compile(r"\s*(?:&&|\|\||;|\|)\s*")


def _unique(values):
    return list(dict.fromkeys(values))


def bash_rule(pattern):
    """`git push *` → `Bash(git push:*)`, the form the repo's deny list already uses."""
    pattern = pattern.strip()
    return f"Bash({pattern[:-2]}:*)" if pattern.endswith(" *") else f"Bash({pattern})"


def claude_fragment(rules):
    """Settings fragment for Claude Code; always carries the built-in denies."""
    by_kind = {}
    for rule in rules:
        by_kind.setdefault(rule["kind"], []).append(rule["pattern"].strip())
    fragment = {"permissions": {"deny": _unique([*BUILTIN_DENY, *map(bash_rule, by_kind.get("deny", []))])}}
    if by_kind.get("allow"):
        fragment["permissions"]["allow"] = _unique(map(bash_rule, by_kind["allow"]))
    sandbox = {}
    if by_kind.get("sandbox_exclude"):
        sandbox["excludedCommands"] = _unique(by_kind["sandbox_exclude"])
    if by_kind.get("credential_read"):
        sandbox["filesystem"] = {"allowRead": _unique(by_kind["credential_read"])}
    if sandbox:
        fragment["sandbox"] = sandbox
    return fragment


RENDERERS = {"claude": claude_fragment}


def register(tool, renderer):
    """Add a tool. The renderer gets the approved rules for that tool and returns its settings fragment."""
    if not TOOL_NAME.match(str(tool)):
        raise EnvError(t("aienv.err.tool_name", tool=str(tool)))
    RENDERERS[tool] = renderer


def render(rules, tools=None):
    """{tool: fragment} for the registered tools (or the ones asked for)."""
    names = list(tools) if tools else sorted(RENDERERS)
    missing = [name for name in names if name not in RENDERERS]
    if missing:
        raise EnvError(t("aienv.err.unknown_tool", tool=missing[0], tools=", ".join(sorted(RENDERERS))))
    return {name: RENDERERS[name]([r for r in rules if name in (r.get("tools") or [name])]) for name in names}


def merge_fragment(base, fragment):
    """`base` with `fragment` merged in place: dicts recurse, lists are unions, nothing is removed."""
    for key, value in fragment.items():
        if isinstance(value, dict):
            inner = base.get(key)
            if not isinstance(inner, dict):
                inner = base[key] = {}
            merge_fragment(inner, value)
        elif isinstance(value, list):
            current = base.get(key)
            current = current if isinstance(current, list) else []
            base[key] = current + [entry for entry in value if entry not in current]
        else:
            base[key] = value
    return base


# --- which layer blocks a command -----------------------------------------------------------------

def _normal(pattern):
    pattern = pattern.strip()
    return pattern[:-2] + " *" if pattern.endswith(":*") else pattern


def matches(pattern, command):
    """True when a Claude-style command pattern covers the command (`*` is any text; a trailing ` *`
    also covers the bare command)."""
    pattern, command = _normal(pattern), command.strip()
    expression = "^" + ".*".join(re.escape(part) for part in pattern.split("*")) + "$"
    if re.match(expression, command):
        return True
    return pattern.endswith(" *") and command == pattern[:-2]


def _bash_patterns(entries):
    return [(entry, entry[5:-1]) for entry in entries if entry.startswith("Bash(") and entry.endswith(")")]


def denied_by(command, deny_entries):
    """First permissions.deny entry that covers the command, or None."""
    for entry, pattern in _bash_patterns(deny_entries):
        if matches(pattern, command):
            return entry
        if _normal(pattern).strip() in ("git push", "git push *") and is_git_push(command):
            return entry
    return None


_GIT_VALUE_OPTIONS = frozenset({"-C", "-c", "--git-dir", "--work-tree", "--namespace",
                                "--config-env", "--super-prefix"})


def git_subcommand(command):
    """Subcommand of a `git` command, skipping global options such as `-C /repo` before it."""
    words = command.split()
    if not words or words[0] != "git":
        return None
    index = 1
    while index < len(words):
        word = words[index]
        if word == "--":
            return words[index + 1] if index + 1 < len(words) else None
        if word in _GIT_VALUE_OPTIONS:
            index += 2
            continue
        if word.startswith("-"):
            index += 1
            continue
        return word
    return None


def is_git_push(command):
    return git_subcommand(command) == "push"


def _needs_host_credentials(command):
    words = command.split()
    if not words:
        return False
    if words[0] in CREDENTIAL_TOOLS:
        return True
    return git_subcommand(command) in CREDENTIAL_GIT


def explain(command, rules, deny_entries):
    """Findings for each simple command in `command`: which layer stops it and what the person runs.

    layer: `permission` (a deny rule; sandbox exclusions grant nothing), `sandbox` (hidden credential or
    device, or an exception that does not apply because the command is not alone), `outside` (excluded
    from the sandbox) or `free`."""
    excludes = [r["pattern"] for r in rules if r["kind"] == "sandbox_exclude"]
    compound = any(mark in command for mark in COMPOUND) or command.strip().startswith("cd ")
    findings = []
    for part in [p for p in SPLIT.split(command.strip()) if p]:
        if part.startswith("cd "):
            continue
        entry = denied_by(part, deny_entries)
        excluded = any(matches(p, part) for p in excludes)
        if entry:
            layer, detail = "permission", entry
        elif excluded and not compound:
            layer, detail = "outside", ""
        elif excluded or _needs_host_credentials(part):
            layer, detail = "sandbox", "compound" if excluded else "hidden"
        else:
            layer, detail = "free", ""
        findings.append({"command": part, "layer": layer, "detail": detail})
    return {"findings": findings, "run": f"! {command.strip()}"}


def shadowed_by(rule, deny_entries):
    """The deny entry that makes an allow or an exclusion useless, or None."""
    if rule["kind"] not in ("allow", "sandbox_exclude"):
        return None
    sample = rule["pattern"].strip()
    sample = sample[:-2] if sample.endswith(" *") else sample
    return denied_by(sample, deny_entries)
