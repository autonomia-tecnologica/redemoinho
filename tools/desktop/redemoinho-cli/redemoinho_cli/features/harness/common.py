"""Paths, exceptions and file helpers shared by the harness installer modules."""
import os
import shutil
from pathlib import Path

from redemoinho_cli.base import paths


ROOT = Path(__file__).resolve().parents[3]   # CLI root
HOME = Path(os.environ.get("HOME") or Path.home())
SOURCE_FILE = "source.json"


# The old manual harness text stays in the source tree only because canonical records cite it;
# the installer never copies it: HARNESS.md is generated from the JSONL state.
HISTORICAL_HARNESS = "harness.md"


CLI_DIR = Path(".local", "bin")


# Only Claude Code is a supported provider. `migrate_legacy_profiles` removes profiles of the
# retired OpenCode harness from an existing config; ACP will be the next agent surface.
PROVIDERS = ("claude",)


class Aborted(Exception):
    """The person declined, or there was no answer: stop without doing that step."""


class Skip(Exception):
    """A removal entry cannot be restored safely; leave it alone."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class ManifestError(Exception):
    pass


# --- paths -------------------------------------------------------------------------------------

def config_path():
    return paths.config_path()


def legacy_config_path():
    return paths.legacy_config_path()


def state_dir():
    override = os.environ.get("AT_WS_INSTALL_STATE")
    if override:
        return Path(override).expanduser()
    return paths.state_dir() / "installer"


def generated_settings_dir():
    """The workspace-generated per-profile settings: WS_STATE/settings, exactly as lib.py uses."""
    return paths.settings_dir()


def layout_root():
    """Root of the installed layout: the rule lives in `paths.layout_root()`."""
    return paths.layout_root()


def harness_candidates():
    override = os.environ.get("AT_HARNESS_SOURCE")
    if override:
        return [Path(override).expanduser()]
    return [ROOT.parent.parent.parent / "docs" / "harness", ROOT / "harness"]


def harness_source():
    """Directory with enforced.yaml, from the first candidate that has it."""
    for candidate in harness_candidates():
        for path in (candidate, candidate / "harness"):
            if (path / "enforced.yaml").is_file():
                return path
    return None


def display(path):
    text = str(path)
    home = str(HOME)
    if text == home:
        return "~"
    if text.startswith(home + os.sep):
        return "~" + text[len(home):]
    return text


def within(path, parent):
    try:
        Path(os.path.abspath(str(path))).relative_to(os.path.abspath(str(parent)))
        return True
    except ValueError:
        return False


def remove_path(path):
    path = Path(path)
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def is_root():
    return os.geteuid() == 0
