"""Gate hooks in the person's Claude Code settings."""
import copy
import json
import os
import shlex
import shutil
from pathlib import Path

from redemoinho_cli.base import paths
from redemoinho_cli.base.i18n import t
from redemoinho_cli.core.config import settings as core_settings
from redemoinho_cli.core.config import tool_memory
from redemoinho_cli.features.harness import common


# --- Claude Code gate hooks ---------------------------------------------------------------------
# One owner: `redemoinho hooks install`, the installer step and `redemoinho harness update` all call
# `install_claude_hooks`. Only the gate is registered (no state hook, no status line).

def claude_settings_path():
    return common.HOME / ".claude" / "settings.json"


def _command_paths(command):
    """Absolute paths a hook command refers to, with variables and `~` expanded."""
    try:
        tokens = shlex.split(str(command or ""))
    except ValueError:
        tokens = str(command or "").split()
    paths = []
    for token in tokens:
        if token.startswith("-") or "://" in token:
            continue
        expanded = os.path.expandvars(os.path.expanduser(token))
        if "$" in expanded or not os.path.isabs(expanded):
            continue
        paths.append(expanded)
    return paths


def _stale_command(command):
    """True when the command points at a script that no longer exists."""
    paths = _command_paths(str(command or ""))
    return bool(paths) and not Path(paths[0]).exists()


def _stale_hook(hook):
    return (isinstance(hook, dict) and isinstance(hook.get("command"), str)
            and _stale_command(hook["command"]))


def _prune_stale_hooks(hooks):
    """Drop hooks (and groups left empty) whose command points at a missing script, in place.

    Returns the event names that changed. Hooks the person added and that still work are kept."""
    changed = set()
    for event in list(hooks):
        groups = hooks[event]
        if not isinstance(groups, list):
            continue
        kept_groups = []
        for group in groups:
            if not isinstance(group, dict):
                kept_groups.append(group)
                continue
            entries = group.get("hooks")
            if not isinstance(entries, list):
                kept_groups.append(group)
                continue
            kept = [hook for hook in entries if not _stale_hook(hook)]
            if len(kept) == len(entries):
                kept_groups.append(group)
                continue
            changed.add(event)
            if kept:
                replacement = copy.deepcopy(group)
                replacement["hooks"] = kept
                kept_groups.append(replacement)
        if event in changed:
            if kept_groups:
                hooks[event] = kept_groups
            else:
                del hooks[event]
    return changed


def _stale_status_line(config):
    """True when `statusLine` points at a script that no longer exists (and must be removed)."""
    status = config.get("statusLine")
    return (isinstance(status, dict) and isinstance(status.get("command"), str)
            and _stale_command(status["command"]))


LEGACY_NAMES = ("ai-workspace",)    # folders renamed to forced-harness; entries naming them are dead


def _drop_legacy_entries(node):
    """Remove, in place, every list entry that names a retired folder; True when something went."""
    removed = False
    if isinstance(node, dict):
        for value in node.values():
            removed = _drop_legacy_entries(value) or removed
    elif isinstance(node, list):
        kept = [item for item in node
                if not (isinstance(item, str) and any(name in item for name in LEGACY_NAMES))]
        removed = len(kept) != len(node)
        node[:] = kept
        for item in node:
            removed = _drop_legacy_entries(item) or removed
    return removed


def _merge_global_policy(config, base):
    """Bring the gate's `permissions.deny`/`allow` and `sandbox` into the person's global settings, in place.

    Deny and allow are unions (nothing the person has is removed). `sandbox` booleans are set to the gate's
    value; its lists are unions. True when `config` changed."""
    before = json.dumps(config, sort_keys=True)
    _drop_legacy_entries(config.get("permissions"))
    _drop_legacy_entries(config.get("sandbox"))
    for kind in ("deny", "allow"):
        wanted = (base.get("permissions") or {}).get(kind)
        if isinstance(wanted, list) and wanted:
            permissions = config.get("permissions")
            if not isinstance(permissions, dict):
                permissions = config["permissions"] = {}
            current = permissions.get(kind)
            current = current if isinstance(current, list) else []
            permissions[kind] = current + [entry for entry in wanted if entry not in current]
    sandbox = base.get("sandbox")
    if isinstance(sandbox, dict):
        target = config.get("sandbox")
        if not isinstance(target, dict):
            target = config["sandbox"] = {}
        _merge_sandbox(target, sandbox)
    config.update(tool_memory.memory_off("claude"))
    return json.dumps(config, sort_keys=True) != before


def _merge_sandbox(target, source):
    for key, value in source.items():
        if isinstance(value, dict):
            inner = target.get(key)
            if not isinstance(inner, dict):
                inner = target[key] = {}
            _merge_sandbox(inner, value)
        elif isinstance(value, list):
            current = target.get(key)
            current = current if isinstance(current, list) else []
            target[key] = current + [entry for entry in value if entry not in current]
        else:
            target[key] = value


def install_claude_hooks(settings_path=None):
    """Register the gate hooks in the person's Claude Code settings.

    Before adding, stale entries are removed: hooks whose command points at a script that no longer
    exists, and a `statusLine` in the same situation. Valid third-party hooks and statusLine are
    preserved. Returns
    {"changed": [events], "path": str, "backup": str|None}. The file is written atomically and the
    previous content is kept as `settings.json.bak-workspace`. Raises ValueError for an invalid JSON,
    and OSError when the file cannot be read or written."""
    path = Path(settings_path) if settings_path is not None else claude_settings_path()
    raw = path.read_text(encoding="utf-8") if path.exists() else ""
    if raw.strip():
        try:
            config = json.loads(raw)
        except json.JSONDecodeError as error:
            raise ValueError(t("hooks.invalid_json", error=error))
    else:
        config = {}
    if not isinstance(config, dict):
        raise ValueError(t("hooks.not_object"))
    hooks = config.get("hooks")
    changed = _prune_stale_hooks(hooks) if isinstance(hooks, dict) else set()
    if not isinstance(hooks, dict):
        hooks = config["hooks"] = {}
    if _stale_status_line(config):
        del config["statusLine"]
        changed.add("statusLine")
    base = core_settings.security_base_settings()
    if _merge_global_policy(config, base):
        changed.add("permissions/sandbox")
    gate = base.get("hooks")
    for event, groups in (gate.items() if isinstance(gate, dict) else ()):
        if not isinstance(groups, list):
            continue
        target = hooks.setdefault(event, [])
        if not isinstance(target, list):
            target = hooks[event] = []
        installed = {str(hook.get("command") or "")
                     for group in target if isinstance(group, dict)
                     for hook in (group.get("hooks") or []) if isinstance(hook, dict)}
        for group in groups:
            commands = [str(hook.get("command") or "") for hook in (group.get("hooks") or [])
                        if isinstance(hook, dict)] if isinstance(group, dict) else []
            if commands and any(command in installed for command in commands):
                continue
            target.append(copy.deepcopy(group))
            changed.add(event)
    backup = None
    if changed:
        if path.exists():
            backup = path.with_name(path.name + ".bak-workspace")
            shutil.copy(path, backup)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp-workspace")
        tmp.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if path.exists():
            shutil.copymode(path, tmp)
        os.replace(tmp, path)
    return {"changed": sorted(changed), "path": str(path), "backup": str(backup) if backup else None}


def hooks_summary_text(result):
    changed = result.get("changed") or []
    if not changed:
        return t("cli.hooks.unchanged", path=result.get("path", ""))
    rest = ""
    if result.get("backup"):
        rest += t("cli.hooks.backup", path=result["backup"])
    return t("cli.hooks.registered", events=len(changed), path=result.get("path", ""), rest=rest)
