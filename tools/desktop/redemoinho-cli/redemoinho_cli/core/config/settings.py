"""Generated settings of each profile: the gate hooks and deny rules plus the profile's `settings`."""
import copy
import importlib.util
import json
import os
import re
from pathlib import Path

from redemoinho_cli.base import paths
from redemoinho_cli.base.i18n import t
from redemoinho_cli.core.ai_env import render as ai_env_render
from redemoinho_cli.core.ai_env import rules as ai_env
from redemoinho_cli.core.config import profiles, store, tool_memory

BASE = Path(__file__).resolve().parents[3]   # CLI root


# --- workspace-generated settings -------------------------------------------------------------
# The workspace launches Claude Code with one generated settings file per profile: the gate hooks and
# deny rules from enforced.yaml (or the committed security/settings.json until the harness is
# installed), plus the profile's own `settings` map. Access keys never enter this file.

GATE_PY = BASE / "security" / "gate.py"
SECURITY_SETTINGS = BASE / "security" / "settings.json"

_SETTINGS_FLAG = re.compile(r"(?:^|\s)--settings(?:=|\s|$)")
_SECRET_ENV = re.compile(
    r"(?i)(?:^|_)(?:API_KEY|AUTH_TOKEN|ACCESS_TOKEN|SESSION_TOKEN|REFRESH_TOKEN|TOKEN"
    r"|SECRET(?:_ACCESS)?_KEY|CLIENT_SECRET|SECRET|PASSWORD)(?:$|_)")
_KEY_LITERAL = re.compile(r"\b(?:sk-ant-[A-Za-z0-9_-]{10,}|sk-or-v1-[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{24,})")


def settings_dir():
    """Directory of the generated per-profile settings, read at call time."""
    return paths.settings_dir()


def _has_settings_flag(command):
    """True when the command already passes `--settings` (a string profile that owns its file)."""
    return bool(_SETTINGS_FLAG.search(command))


def security_dir():
    """Installed mechanism directory: AT_SECURITY_DIR, the harness sibling, or the default."""
    return paths.security_dir()


def _security_module(path=None):
    """Load security/gate.py without importing the CLI package (the file is installed on its own)."""
    script = Path(path) if path is not None else GATE_PY
    spec = importlib.util.spec_from_file_location("ws_gate_render", script)
    if spec is None or spec.loader is None:
        raise store.SettingsError(t("settings.err.base", path=str(script), error="module not found"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _gate_hook_command(installed):
    """Script of the gate hook: the installed one when it exists, else this repo's copy."""
    script = security_dir() / "gate.py"
    return f'"${{WS_PYTHON:-python3}}" "{script if script.is_file() else GATE_PY}"'


def _set_hook_command(settings, command):
    """Every gate hook uses the same command; rewrite it to the script that actually exists."""
    hooks = settings.get("hooks")
    if not isinstance(hooks, dict):
        return settings
    for groups in hooks.values():
        if not isinstance(groups, list):
            continue
        for group in groups:
            if not isinstance(group, dict):
                continue
            entries = group.get("hooks")
            for hook in entries if isinstance(entries, list) else []:
                if isinstance(hook, dict) and hook.get("type") == "command":
                    hook["command"] = command
    return settings


def enforce_tool_memory(values, harness="claude"):
    """Force the tool's own memory off on a settings dict (decision har-202); a profile cannot turn it on."""
    values.update(tool_memory.memory_off(harness))
    return values


def security_base_settings():
    """Gate settings plus the AI environment rules (`docs/harness/environment.json` and
    `instance/harness/environment.json`), every tool's exceptions and permissions in one place. A source
    that cannot be read stops the render: a half-applied policy is worse than none."""
    settings = _gate_base_settings()
    try:
        rules = ai_env.effective_rules(ai_env.repo_root(), "claude")
        ai_env_render.merge_fragment(settings, ai_env_render.claude_fragment(rules))
    except ai_env.EnvError as error:
        raise store.SettingsError(str(error))
    return enforce_tool_memory(settings, "claude")


def _gate_base_settings():
    """Hooks + deny of the deterministic gate. The installed harness is used when it has a
    enforced.yaml; otherwise the committed security/settings.json is the explicit fallback."""
    installed = paths.harness_dir()
    command = _gate_hook_command(installed)
    if (installed / "enforced.yaml").is_file():
        try:
            script = security_dir() / "gate.py"
            module = _security_module(script if script.is_file() else GATE_PY)
            return _set_hook_command(module.build_settings(module.load_rules(installed)), command)
        except store.SettingsError:
            raise
        except Exception as error:
            raise store.SettingsError(t("settings.err.render_harness", path=str(installed), error=str(error)))
    try:
        base = json.loads(SECURITY_SETTINGS.read_text(encoding="utf-8"))
        if not isinstance(base, dict):
            raise ValueError("settings root is not a mapping")
        return _set_hook_command(base, command)
    except (OSError, ValueError) as error:
        raise store.SettingsError(t("settings.err.base", path=str(SECURITY_SETTINGS), error=str(error)))


def _merge_settings(base, profile):
    """Base first, profile on top. Harness hooks always win and `permissions.deny` is a union."""
    merged = copy.deepcopy(base)
    for key, value in profile.items():
        if key == "hooks":
            continue
        if key == "permissions" and isinstance(value, dict):
            permissions = merged.get("permissions")
            if not isinstance(permissions, dict):
                permissions = merged["permissions"] = {}
            for pkey, pvalue in value.items():
                if pkey == "deny":
                    if isinstance(pvalue, list):
                        deny = permissions.get("deny") if isinstance(permissions.get("deny"), list) else []
                        permissions["deny"] = deny + [item for item in pvalue if item not in deny]
                    continue
                if isinstance(pvalue, dict) and isinstance(permissions.get(pkey), dict):
                    permissions[pkey] = _merge_settings(permissions[pkey], pvalue)
                else:
                    permissions[pkey] = copy.deepcopy(pvalue)
        elif isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge_settings(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def _check_secrets(value, path="settings"):
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "env" and isinstance(item, dict):
                for name, val in item.items():
                    if isinstance(val, str) and val and _SECRET_ENV.search(str(name)):
                        raise store.SettingsError(t("settings.err.secret", name=f"{path}.env.{name}"))
            _check_secrets(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _check_secrets(item, f"{path}[{index}]")
    elif isinstance(value, str) and _KEY_LITERAL.search(value):
        raise store.SettingsError(t("settings.err.secret_value", path=path))


def validate_settings(settings, profile=""):
    """Refuse a generated settings that carries a literal access key (F08)."""
    _check_secrets(settings, f"settings[{profile}]" if profile else "settings")


def validate_command(command, profile=""):
    """Refuse a profile command that carries a literal access key instead of a vault helper."""
    if _KEY_LITERAL.search(command):
        path = f"profiles[{profile}].command" if profile else "command"
        raise store.SettingsError(t("settings.err.secret_value", path=path))


def _safe_profile_name(name):
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", str(name or "claude"))
    return "claude" if safe in ("", ".", "..") else safe


def expected_profile_settings(name=None):
    """The settings dict a profile must carry, or None when it has no generated settings.

    Writes nothing; `redemoinho harness update` compares it with the file."""
    name = name or profiles.agent_name()
    if not store.manage_enabled():
        return None
    if not profiles.is_claude_harness(name):
        return None
    if _has_settings_flag(profiles.profile_command(name)):
        return None
    settings = _merge_settings(security_base_settings(), profiles.profile_settings(name) or {})
    enforce_tool_memory(settings, profiles.profile_harness(name))
    validate_settings(settings, name)
    return settings


def profile_settings_path(name=None):
    """Where the generated settings of a profile live (it may not exist yet)."""
    return settings_dir() / f"{_safe_profile_name(name or profiles.agent_name())}.json"


def ensure_profile_settings(name=None):
    """Write the profile's generated settings and return its path. None means no generated settings."""
    name = name or profiles.agent_name()
    settings = expected_profile_settings(name)
    if settings is None:
        return None
    directory = settings_dir()
    path = profile_settings_path(name)
    try:
        directory.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        temporary.write_text(json.dumps(settings, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
                             encoding="utf-8")
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    except OSError as error:
        raise store.SettingsError(t("settings.err.write", path=str(path), error=str(error)))
    return path
