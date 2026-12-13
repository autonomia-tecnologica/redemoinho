"""Profiles of `config.yaml`: names, harness, command and extra settings of each one."""
from redemoinho_cli.base.i18n import t
from redemoinho_cli.core.config import store

HARNESSES = ("claude",)
HARNESS_CLAUDE = "claude"


def agent_name():
    """Chosen agent (config.yaml "agent"); falls back to "claude" when unset or not a profile.

    `agent` is a legacy key: the config example no longer carries it, but an existing config still
    names its default profile this way."""
    profiles = store.read_config().get("profiles", {})
    name = store.read_config().get("agent", "claude")
    return name if name in profiles or name == "claude" else "claude"


def default_profile():
    """Default profile name: the configured agent (or `claude`)."""
    return agent_name()


def profile_names():
    """Profile names from config.yaml["profiles"], in file order, with `claude` always present."""
    profiles = store.read_config().get("profiles")
    if not isinstance(profiles, dict):
        return ["claude"]
    names = list(profiles.keys())
    if "claude" not in names:
        names.append("claude")
    return names


def _profile_value(name):
    """Raw value of a profile in config.yaml: a command string (legacy) or a mapping."""
    profiles = store.read_config().get("profiles", {})
    return profiles.get(name) if isinstance(profiles, dict) else None


def profile_harness(name=None):
    """Harness of a profile: always "claude" while only Claude Code is supported."""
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
    default = HARNESS_CLAUDE
    value = _profile_value(name)
    if isinstance(value, dict):
        declared = value.get("harness")
        if isinstance(declared, str) and declared.strip() and declared.strip() not in HARNESSES:
            return default
        command = value.get("command")
        return command if isinstance(command, str) and command.strip() else default
    return value if isinstance(value, str) and value.strip() else default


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
        raise store.SettingsError(t("settings.err.profile", profile=str(name or agent_name())))
    return settings
