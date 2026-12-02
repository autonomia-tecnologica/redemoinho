"""OpenCode adapter: the profile command and its `OPENCODE_CONFIG`.

The adapter knows only the OpenCode side of one launch: the profile command, the generated config
path exported as `OPENCODE_CONFIG`, the harness instructions, the `permission` map derived from the
same deny entries as the Claude settings and the user binary folders on `PATH`.
It never runs the agent and installs no plugin.
"""
import json
import os
import re
import shlex
import sys
from pathlib import Path

from .base import Adapter

HOMEBREW_BIN_DIRS = ("/opt/homebrew/bin", "/opt/homebrew/sbin", "/usr/local/bin", "/usr/local/sbin")
AGENT_BIN_DIRS = ("~/.opencode/bin", "~/.local/bin", "~/bin", "~/.bun/bin") + HOMEBREW_BIN_DIRS


def agent_path(path=None):
    """PATH (the current one by default) plus the existing AGENT_BIN_DIRS missing from it."""
    entries = (os.environ.get("PATH", "") if path is None else path).split(os.pathsep)
    seen = {os.path.normpath(entry) for entry in entries if entry}
    darwin = sys.platform == "darwin"
    for folder in AGENT_BIN_DIRS:
        if folder in HOMEBREW_BIN_DIRS and not darwin:
            continue
        full = os.path.expanduser(folder)
        key = os.path.normpath(full)
        if key in seen or not os.path.isdir(full):
            continue
        entries.append(full)
        seen.add(key)
    return os.pathsep.join(entries)


def _safe(profile):
    return re.sub(r"[^A-Za-z0-9._-]", "_", str(profile or "opencode")) or "opencode"


def generated_config_path(profile):
    """Generated OpenCode config of the profile: the declared keys plus the harness instructions."""
    import lib

    return lib.settings_dir() / f"opencode-{_safe(profile)}.json"


def _write(path, text, mode=0o600):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(text, encoding="utf-8")
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return path


def _add_harness_instructions(settings):
    """Adds the installed HARNESS.md to the config `instructions` (OpenCode's own rules-file key)."""
    import paths

    text = os.path.abspath(str(paths.harness_dir() / "HARNESS.md"))
    if not os.path.isfile(text):
        return settings
    instructions = settings.get("instructions")
    instructions = [str(item) for item in instructions] if isinstance(instructions, list) else []
    if text not in instructions:
        instructions.append(text)
    settings["instructions"] = instructions
    return settings


# Read-only shell commands that run without asking; every other bash command asks (`"*": "ask"`).
# Denies come last in each map because OpenCode applies the last matching rule.
BASH_ALLOW = ("git status *", "git diff *", "git log *", "git show *", "git branch *", "ls *", "cat *",
              "grep *", "rg *", "find *", "head *", "tail *", "wc *", "pwd", "which *")
_ENTRY = re.compile(r"^(Bash|Read|Edit)\((.*)\)$", re.S)


def permission_from_deny(entries):
    """OpenCode `permission` map from the Claude `permissions.deny` entries (the single policy source).

    `Bash(x:*)` -> bash `x` and `x *`; `Bash(glob)` -> bash `glob`; `Read(p)` -> read `p`;
    `Edit(p)` -> edit `p` (a leading `./` is dropped: OpenCode edit paths are project relative).
    An entry of another shape is an error: the policy never silently loses a deny (fails closed)."""
    bash = {"*": "ask", **{pattern: "allow" for pattern in BASH_ALLOW}}
    read = {"*": "allow"}
    edit = {"*": "allow"}
    for entry in entries:
        match = _ENTRY.match(str(entry))
        if not match:
            raise ValueError(f"deny entry without OpenCode equivalent: {entry}")
        kind, inner = match.groups()
        if kind == "Bash":
            if inner.endswith(":*"):
                command = inner[:-2]
                bash[command] = "deny"
                bash[f"{command} *"] = "deny"
            else:
                bash[inner] = "deny"
        elif kind == "Read":
            read[inner] = "deny"
        else:
            edit[inner[2:] if inner.startswith("./") else inner] = "deny"
    return {"bash": bash, "read": read, "edit": edit}


def _merge_permission(declared, generated):
    """Declared `permission` first, generated policy on top: the last matching rule wins, so a
    profile can add rules but never lifts a generated deny."""
    merged = {}
    for key in dict.fromkeys(list(declared) + list(generated)):
        rules = {}
        for source in (declared.get(key), generated.get(key)):
            if isinstance(source, str):
                source = {"*": source}
            if isinstance(source, dict):
                rules = {**{k: v for k, v in rules.items() if k not in source}, **source}
        merged[key] = rules
    return merged


def _standalone(command):
    """Adds `--standalone` to an OpenCode command once, so it reads this profile's config."""
    return command if "--standalone" in command.split() else f"{command} --standalone"


class OpenCodeAdapter(Adapter):
    """OpenCode: profile command + `OPENCODE_CONFIG`."""

    harness = "opencode"

    def prepare(self, profile=None):
        """Write the generated config (declared keys + HARNESS.md instructions) and return its path.

        A declared config that exists but is not plain JSON is kept as the launch config: the
        workspace does not rewrite a file it cannot read safely."""
        import lib

        profile = self.profile_name(profile)
        declared = lib.profile_config(profile)
        settings = {}
        if declared:
            try:
                settings = json.loads(Path(declared).read_text(encoding="utf-8"))
            except FileNotFoundError:
                settings = {}
            except (OSError, ValueError):
                return declared
        if not isinstance(settings, dict):
            return declared
        settings.pop("plugins", None)
        declared_permission = settings.get("permission")
        settings["permission"] = _merge_permission(
            declared_permission if isinstance(declared_permission, dict) else {},
            permission_from_deny(lib.security_base_settings()["permissions"]["deny"]))
        _add_harness_instructions(settings)
        return str(_write(generated_config_path(profile),
                          json.dumps(settings, indent=2, ensure_ascii=False, sort_keys=True) + "\n"))

    def launch(self, profile=None):
        """Interactive OpenCode command: the profile command under the generated config, with the
        user binary folders on PATH. `--standalone` runs a private server, so the generated config
        reaches OpenCode."""
        import lib

        profile = self.profile_name(profile)
        command = self.command_line(profile)
        current = os.environ.get("PATH", "")
        path = agent_path(current)
        exports = [f"PATH={shlex.quote(path)}"] if path != current else []
        config = self.prepare(profile)
        if config:
            exports.append(f"OPENCODE_CONFIG={shlex.quote(config)}")
        command = _standalone(command)
        return f"env {' '.join(exports)} {command}" if exports else command
