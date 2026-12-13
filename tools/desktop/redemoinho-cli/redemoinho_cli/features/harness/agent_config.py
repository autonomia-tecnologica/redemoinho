"""The agent part of config.yaml the installer seeds and migrates."""
from pathlib import Path

from redemoinho_cli.base import yaml_min
from redemoinho_cli.features.harness import common


PROVIDER_PROFILES = {"claude": "claude"}


def read_config_file(path):
    """Mapping of an existing config.yaml; raises on unreadable/invalid text so nothing is overwritten."""
    data = yaml_min.loads(Path(path).read_text(encoding="utf-8"))
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError("config root is not a mapping")
    return data


def example_config():
    """The example config without `profiles`: the installer seeds only the marked providers."""
    data = read_config_file(common.ROOT / "config" / "config.example.yaml")
    data.pop("profiles", None)
    return data


def is_opencode_profile(profile):
    """True for a profile that runs the retired OpenCode harness (mapping or command string)."""
    command = None
    if isinstance(profile, dict):
        harness = profile.get("harness")
        if isinstance(harness, str) and harness.strip() == "opencode":
            return True
        command = profile.get("command")
    else:
        command = profile
    if not isinstance(command, str):
        return False
    parts = command.strip().split(maxsplit=1)
    if not parts:
        return False
    return parts[0].rsplit("/", 1)[-1] == "opencode"


def migrate_legacy_profiles(profiles, agent):
    """Remove profiles of the retired OpenCode harness from an existing config, in place.

    Returns the removed names and the `agent` moved back to Claude when it pointed to one."""
    applied = {}
    if not isinstance(profiles, dict):
        return applied, agent
    for name in list(profiles):
        if is_opencode_profile(profiles[name]):
            del profiles[name]
            applied[name] = "removed"
    if isinstance(agent, str) and agent in applied:
        agent = "claude"
    return applied, agent
