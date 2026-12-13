"""The agent part of config.yaml the installer seeds and updates."""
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
