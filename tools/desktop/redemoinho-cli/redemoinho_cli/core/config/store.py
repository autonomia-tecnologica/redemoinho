"""`config.yaml`: where it lives, reading it, its top-level switches and writing it with a backup."""
import json
import time

from redemoinho_cli.base import paths, yaml_min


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


def manage_enabled():
    """False only when config.yaml sets `manage: false`: the workspace leaves the agent options alone."""
    return read_config().get("manage", True) is not False


def harness_managed():
    """Whether the workspace manages the installed harness/HARNESS.md (default true)."""
    return read_config().get("harness_managed", True) is not False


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
