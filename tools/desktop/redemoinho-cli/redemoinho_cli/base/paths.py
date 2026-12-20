#!/usr/bin/env python3
"""Single owner of the workspace paths: config/state and the installed copy.

The layout keeps the person's data and the code apart:

    ~/.config/forced-harness/                 config.yaml, state/
    ~/.local/share/forced-harness/            app/, harness/, security/

`config_dir()` is the control plane: this module only locates it; who may write it is not decided here.
The environment keeps every override (`WS_STATE`, `AT_WS_CONFIG`, `AT_HARNESS_DIR`,
`AT_SECURITY_DIR`, `AT_WS_INSTALL_DIR`) ahead of the default.

This is foundation and runs early: stdlib only, no import from `lib`, and every function reads the
environment at call time (tests replace HOME/WS_STATE/AT_WS_CONFIG in the same process). A failure is
reported as one line on stderr; user-facing text belongs to i18n.
"""
import os
from pathlib import Path

CONFIG_DIRNAME = (".config", "forced-harness")
INSTALL_DIRNAME = (".local", "share", "forced-harness")


def _env_path(name):
    """Path from a non-empty environment variable, or None when the variable is absent/empty."""
    value = os.environ.get(name)
    if value is None or not value.strip():
        return None
    return Path(value).expanduser()


def home():
    return Path.home()


def config_dir():
    """Control plane: the folder of AT_WS_CONFIG, or ~/.config/forced-harness."""
    override = _env_path("AT_WS_CONFIG")
    if override is not None:
        return override.parent
    return home().joinpath(*CONFIG_DIRNAME)


def config_path():
    """The single config.yaml; AT_WS_CONFIG overrides the whole path."""
    override = _env_path("AT_WS_CONFIG")
    if override is not None:
        return override
    return config_dir() / "config.yaml"


def state_dir():
    """Runtime state: WS_STATE, or the `state/` folder of the control plane."""
    override = _env_path("WS_STATE")
    if override is not None:
        return override
    return config_dir() / "state"


def settings_dir():
    """Workspace-generated per-profile settings."""
    return state_dir() / "settings"


def layout_root():
    """Root of the installed layout (`app/`, `harness/`, `security/`), the one rule for it.

    AT_WS_INSTALL_DIR, or ~/.local/share/forced-harness. a standalone install pointed AT_WS_INSTALL_DIR at
    the clone (`.../app`), while the layout root is its parent: the harness and the mechanism are
    siblings of the clone, never inside it. `installer`, `drift` and the path helpers use this rule.
    """
    override = _env_path("AT_WS_INSTALL_DIR")
    if override is not None:
        return override.parent if override.name == "app" else override
    return home().joinpath(*INSTALL_DIRNAME)


def install_dir():
    """Installed layout root (see `layout_root`): the parent of `app/`, `harness/` and `security/`."""
    return layout_root()


def harness_dir():
    """Installed harness policy: AT_HARNESS_DIR, or `harness/` in the installed copy."""
    override = _env_path("AT_HARNESS_DIR")
    if override is not None:
        return override
    return install_dir() / "harness"


def security_dir():
    """Installed mechanism (`security/`): AT_SECURITY_DIR, the harness sibling, or the default."""
    override = _env_path("AT_SECURITY_DIR")
    if override is not None:
        return override
    installed = _env_path("AT_HARNESS_DIR")
    if installed is not None:
        return installed.parent / "security"
    return install_dir() / "security"


def _checkout_root():
    """The folder one level above the module's folder, as before the move into base/.

    In the checkout the module is redemoinho_cli/base/paths.py, so the root is two levels up
    from base/; installed flat (security/paths.py) it stays one level above security/.
    """
    here = Path(__file__).resolve()
    if here.parent.name == "base" and here.parent.parent.name == "redemoinho_cli":
        return here.parents[2]
    return here.parent.parent


def workspace_root():
    """The workspace's own code: `WS_DIR` when exported, else this checkout (the CLI folder)."""
    value = os.environ.get("WS_DIR")
    if isinstance(value, str) and value.strip():
        try:
            return os.path.realpath(os.path.normpath(
                os.path.abspath(os.path.expanduser(value.strip()))))
        except (OSError, ValueError):
            return None
    try:
        return os.path.realpath(str(_checkout_root()))
    except (OSError, RuntimeError):
        return None


def ensure_layout():
    """Create the control plane and state folders; the installed copy is the installer's job."""
    for directory in (config_dir(), state_dir()):
        directory.mkdir(parents=True, exist_ok=True)
