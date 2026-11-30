"""Config, profiles and generated settings of the workspace.

This is the nucleus left after the drawing, session and plugin layers moved away: it reads and
writes `config.yaml` (with a backup), resolves profile names to harness/command/settings, builds the
Claude settings from the installed harness (or the committed base) and refreshes the optional shim.

Stdlib only apart from the local readers. Nothing here opens a window, starts an agent or stores
session state: the external session tool owns tabs, resume and mode.
"""
import copy
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from i18n import t
import paths
import yaml_min

BASE = Path(__file__).resolve().parent.parent   # repo root
HOME = Path.home()

HARNESSES = ("claude", "opencode")
HARNESS_CLAUDE = "claude"
HARNESS_OPENCODE = "opencode"


def expand_path(p):
    return os.path.realpath(os.path.expanduser(p))


class ConfigError(ValueError):
    """The config file exists but cannot be read, so nothing may be written over it."""


class SettingsError(ValueError):
    """The workspace-generated settings for a profile cannot be built safely (literal key, bad shape, I/O)."""


def config_path():
    """Single config.yaml; lives outside the repo. AT_WS_CONFIG overrides the path."""
    return paths.config_path()


def legacy_path():
    """Old settings.json (JSON), read while config.yaml does not exist."""
    return paths.legacy_config_path()


CONFIG_ERROR = None   # (path, line or None) of the last failed read; None when it read fine


def _read_file(path):
    """dict from a config file: JSON when the path ends with .json, else YAML."""
    text = path.read_text(encoding="utf-8")
    data = json.loads(text) if path.suffix == ".json" else (yaml_min.loads(text) or {})
    if not isinstance(data, dict):
        raise ValueError("config root is not a mapping")
    return data


def read_config():
    """Config as a dict: config_path() when it exists; else the old settings.json; else {}.
    A read error gives {} and marks CONFIG_ERROR."""
    global CONFIG_ERROR
    CONFIG_ERROR = None
    try:
        if config_path().exists():
            return _read_file(config_path())
        if legacy_path().exists():
            return _read_file(legacy_path())
    except (OSError, ValueError) as e:
        CONFIG_ERROR = (str(config_path()), getattr(e, "line", None))
    return {}


def needs_migration():
    """True when only the old settings.json exists; migration is offered, never done on its own."""
    return config_path().suffix != ".json" and not config_path().exists() and legacy_path().exists()


def migrate_config():
    """Write config_path() as YAML from the old settings.json, after reading the YAML back and checking
    it is equal. Does not change or delete the JSON. Returns the written path."""
    data = _read_file(legacy_path())
    text = yaml_min.dumps(data)
    if yaml_min.loads(text) != data:
        raise ValueError("YAML does not read back to the same config")
    destination = config_path()
    if destination.exists():
        raise FileExistsError(str(destination))
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = destination.with_name(destination.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(destination)
    return destination


def manage_enabled():
    """False only when config.yaml sets `manage: false`: the workspace leaves the agent options alone."""
    return read_config().get("manage", True) is not False


def harness_managed():
    """Whether the workspace manages the installed harness/HARNESS.md (default true)."""
    return read_config().get("harness_managed", True) is not False


def agent_name():
    """Chosen agent (config.yaml "agent"); falls back to "claude" when unset or not a profile.

    `agent` is a legacy key: the config example no longer carries it, but an existing config still
    names its default profile this way."""
    profiles = read_config().get("profiles", {})
    name = read_config().get("agent", "claude")
    return name if name in profiles or name == "claude" else "claude"


def default_profile():
    """Default profile name: the configured agent (or `claude`)."""
    return agent_name()


def profile_names():
    """Profile names from config.yaml["profiles"], in file order, with `claude` always present."""
    profiles = read_config().get("profiles")
    if not isinstance(profiles, dict):
        return ["claude"]
    names = list(profiles.keys())
    if "claude" not in names:
        names.append("claude")
    return names


def _profile_value(name):
    """Raw value of a profile in config.yaml: a command string (legacy) or a mapping."""
    profiles = read_config().get("profiles", {})
    return profiles.get(name) if isinstance(profiles, dict) else None


def profile_harness(name=None):
    """Harness of a profile: "claude" (default) or "opencode"."""
    value = _profile_value(name or agent_name())
    if isinstance(value, dict):
        harness = value.get("harness")
        if isinstance(harness, str) and harness.strip() in HARNESSES:
            return harness.strip()
    return HARNESS_CLAUDE


def is_claude_harness(name=None):
    """True when the profile runs Claude Code (the surface that owns settings/hooks/transcripts)."""
    return profile_harness(name) == HARNESS_CLAUDE


def profile_command(name=None):
    """Command line of a profile. A mapping uses its `command`; a string is the command."""
    name = name or agent_name()
    default = "opencode" if profile_harness(name) == HARNESS_OPENCODE else "claude"
    value = _profile_value(name)
    if isinstance(value, dict):
        command = value.get("command")
        return command if isinstance(command, str) and command.strip() else default
    return value if isinstance(value, str) and value.strip() else default


def profile_config(name=None):
    """OpenCode config file declared by the profile (`config`), expanded; "" when not set."""
    value = _profile_value(name or agent_name())
    if isinstance(value, dict):
        config = value.get("config")
        if isinstance(config, str) and config.strip():
            return os.path.realpath(os.path.expanduser(config.strip()))
    return ""


def profile_settings(name=None):
    """Extra settings of a profile (the `settings` map of a mapping profile).

    None means a legacy string profile: its command owns `--settings`, so the workspace does not generate
    one. {} means a profile with no extra settings (the harness base is still generated)."""
    value = _profile_value(name or agent_name())
    if not isinstance(value, dict):
        return None
    settings = value.get("settings")
    if settings is None:
        return {}
    if not isinstance(settings, dict):
        raise SettingsError(t("settings.err.profile", profile=str(name or agent_name())))
    return settings


def profile_adapter(name=None):
    """Adapter of a profile (`src/agents`), chosen by the profile's harness.

    Imported lazily to keep `lib` free of an import cycle with the adapters."""
    import agents

    return agents.adapter_for(name or agent_name())


def adapter_for(profile=None):
    """Alias of `profile_adapter`, matching the `src/agents` entry point name."""
    return profile_adapter(profile)


# --- workspace-generated settings -------------------------------------------------------------
# The workspace launches Claude Code with one generated settings file per profile: the gate hooks and
# deny rules from forcado.yaml (or the committed security/settings.json until the harness is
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
    """True when the command already passes `--settings` (a legacy profile that owns its file)."""
    return bool(_SETTINGS_FLAG.search(command))


def security_dir():
    """Installed mechanism directory: AT_SECURITY_DIR, the harness sibling, or the default."""
    return paths.security_dir()


def _security_module(path=None):
    """Load security/gate.py without importing from src/ (the file is installed on its own)."""
    script = Path(path) if path is not None else GATE_PY
    spec = importlib.util.spec_from_file_location("ws_gate_render", script)
    if spec is None or spec.loader is None:
        raise SettingsError(t("settings.err.base", path=str(script), error="module not found"))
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


def security_base_settings():
    """Hooks + deny of the deterministic gate. The installed harness is used when it has a
    forcado.yaml; otherwise the committed security/settings.json is the explicit fallback."""
    installed = paths.harness_dir()
    command = _gate_hook_command(installed)
    if (installed / "forcado.yaml").is_file():
        try:
            script = security_dir() / "gate.py"
            module = _security_module(script if script.is_file() else GATE_PY)
            return _set_hook_command(module.build_settings(module.load_rules(installed)), command)
        except SettingsError:
            raise
        except Exception as error:
            raise SettingsError(t("settings.err.render_harness", path=str(installed), error=str(error)))
    try:
        base = json.loads(SECURITY_SETTINGS.read_text(encoding="utf-8"))
        if not isinstance(base, dict):
            raise ValueError("settings root is not a mapping")
        return _set_hook_command(base, command)
    except (OSError, ValueError) as error:
        raise SettingsError(t("settings.err.base", path=str(SECURITY_SETTINGS), error=str(error)))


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
                        raise SettingsError(t("settings.err.secret", name=f"{path}.env.{name}"))
            _check_secrets(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _check_secrets(item, f"{path}[{index}]")
    elif isinstance(value, str) and _KEY_LITERAL.search(value):
        raise SettingsError(t("settings.err.secret_value", path=path))


def validate_settings(settings, profile=""):
    """Refuse a generated settings that carries a literal access key (F08)."""
    _check_secrets(settings, f"settings[{profile}]" if profile else "settings")


def _safe_profile_name(name):
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", str(name or "claude"))
    return "claude" if safe in ("", ".", "..") else safe


def expected_profile_settings(name=None):
    """The settings dict a profile must carry, or None when it has no generated settings.

    Writes nothing; `workspace config update` compares it with the file."""
    name = name or agent_name()
    if not manage_enabled():
        return None
    if not is_claude_harness(name):
        return None
    if _has_settings_flag(profile_command(name)):
        return None
    settings = _merge_settings(security_base_settings(), profile_settings(name) or {})
    validate_settings(settings, name)
    return settings


def profile_settings_path(name=None):
    """Where the generated settings of a profile live (it may not exist yet)."""
    return settings_dir() / f"{_safe_profile_name(name or agent_name())}.json"


def write_config_text(text):
    """Replace config_path() with `text`, keeping a copy of the current file as
    `config.yaml.bak-<stamp>` (never overwritten). Returns the backup path, or None when there was no
    file."""
    path = config_path()
    backup = None
    if path.exists():
        stamp = time.strftime("%Y%m%d-%H%M%S")
        backup = path.with_name(f"{path.name}.bak-{stamp}")
        counter = 1
        while backup.exists():
            counter += 1
            backup = path.with_name(f"{path.name}.bak-{stamp}-{counter}")
        backup.write_bytes(path.read_bytes())
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
    return backup


def ensure_profile_settings(name=None):
    """Write the profile's generated settings and return its path. None means no generated settings."""
    name = name or agent_name()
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
        raise SettingsError(t("settings.err.write", path=str(path), error=str(error)))
    return path


def shim_refresh():
    """`reload` side of the Claude shim: the block install writes, only when `manage: false`."""
    if manage_enabled():
        return
    import installer
    try:
        installer.apply_shim()
    except installer.ShimError as error:
        print(installer.shim_broken_text(error), file=sys.stderr)
    except OSError as error:
        print(error, file=sys.stderr)


HOMEBREW_BIN_DIRS = ("/opt/homebrew/bin", "/opt/homebrew/sbin", "/usr/local/bin", "/usr/local/sbin")
AGENT_BIN_DIRS = ("~/.opencode/bin", "~/.local/bin", "~/bin", "~/.bun/bin") + HOMEBREW_BIN_DIRS


def _is_darwin():
    return sys.platform == "darwin"


def agent_path(path=None):
    """PATH (the current one by default) plus the existing AGENT_BIN_DIRS missing from it."""
    entries = (os.environ.get("PATH", "") if path is None else path).split(os.pathsep)
    seen = {os.path.normpath(entry) for entry in entries if entry}
    darwin = _is_darwin()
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


# --- git (worktrees) ----------------------------------------------------------------------------

def git_full(repo, *args, timeout=15, input=None):
    """(rc, stdout, stderr) of `git -C repo *args`; exceptions become rc 1 with the message in stderr."""
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", LC_ALL="C.UTF-8")
    try:
        r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True,
                           timeout=timeout, env=env, input=input)
        return r.returncode, r.stdout, r.stderr
    except Exception as e:
        return 1, str(e), str(e)


def git(repo, *args, timeout=15, input=None):
    rc, out, _ = git_full(repo, *args, timeout=timeout, input=input)
    return rc, out


def git_status(repo, untracked=True):
    """`git status` as {path: xy}, or None when it is not a repo."""
    rc, out = git(repo, "status", "--porcelain", "-z", "-uall" if untracked else "-uno")
    if rc != 0:
        return None
    res = {}
    fields = out.split("\0")
    i = 0
    while i < len(fields):
        field = fields[i]
        i += 1
        if len(field) < 4:
            continue
        xy = field[:2]
        res[field[3:]] = xy
        if xy[0] in "RC":
            i += 1
    return res


# --- command line (called by the CLI and by tests) ----------------------------------------------

def launch_command(profile=None):
    """Command line that starts a profile's agent, without running it."""
    name = profile or agent_name()
    command = profile_command(name)
    if _KEY_LITERAL.search(command):
        raise SettingsError(t("settings.err.secret_value", path=f"profiles[{name}].command"))
    return profile_adapter(name).launch(name)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print("usage: lib.py profile-cmd|profile-list|profile-names|default-profile|agent-harness|"
              "ensure-settings|prepare-profile|shim-refresh [profile]", file=sys.stderr)
        return 2
    command = argv[0]
    profile = argv[1] if len(argv) > 1 else ""
    if command == "profile-cmd":
        try:
            print(launch_command(profile or None))
        except SettingsError as error:
            print(error, file=sys.stderr)
            return 2
        return 0
    if command == "profile-list":
        print("\n".join(profile_names()))
        return 0
    if command == "profile-names":
        print("\n".join(profile_names()))
        return 0
    if command == "default-profile":
        print(default_profile())
        return 0
    if command == "agent-harness":
        print(profile_harness(profile or agent_name()))
        return 0
    if command == "ensure-settings":
        try:
            path = ensure_profile_settings(profile or agent_name())
        except SettingsError as error:
            print(error, file=sys.stderr)
            return 2
        if path:
            print(path)
        return 0
    if command == "prepare-profile":
        name = profile or agent_name()
        try:
            path = profile_adapter(name).prepare(name)
        except SettingsError as error:
            print(error, file=sys.stderr)
            return 2
        if path:
            print(path)
        return 0
    if command == "shim-refresh":
        shim_refresh()
        return 0
    print(f"lib.py: unknown command: {command}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
