#!/usr/bin/env python3
"""Single owner of the workspace paths: config/state and the installed copy.

The layout keeps the person's data and the code apart:

    ~/.config/ai-workspace/                 config.yaml, state/
    ~/.local/share/ai-workspace/            app/, harness/, security/

`config_dir()` is the control plane: this module only locates it; who may write it is not decided here.
The environment keeps every historical override (`WS_STATE`, `AT_WS_CONFIG`, `AT_HARNESS_DIR`,
`AT_SECURITY_DIR`, `AT_WS_INSTALL_DIR`) ahead of the default.

The old layout's folders are read for compatibility and migrated once, non-destructively,
by `migrate_layout()`: a destination that already exists is never overwritten. The old clone in
`app/` is never moved or removed.

This is foundation and runs early: stdlib only, no import from `lib`, and every function reads the
environment at call time (tests replace HOME/WS_STATE/AT_WS_CONFIG in the same process). A failure is
reported as one line on stderr; user-facing text belongs to i18n.
"""
import errno
import os
import re
import shutil
import sys
from pathlib import Path

CONFIG_DIRNAME = (".config", "ai-workspace")
INSTALL_DIRNAME = (".local", "share", "ai-workspace")
LEGACY_CONFIG_DIRNAME = (".config", "ai-tmux-workspace")  # legacy path, read only
LEGACY_INSTALL_DIRNAME = (".local", "share", "ai-tmux-workspace")  # legacy path, read only


def _env_path(name):
    """Path from a non-empty environment variable, or None when the variable is absent/empty."""
    value = os.environ.get(name)
    if value is None or not value.strip():
        return None
    return Path(value).expanduser()


def home():
    return Path.home()


def config_dir():
    """Control plane: the folder of AT_WS_CONFIG, or ~/.config/ai-workspace."""
    override = _env_path("AT_WS_CONFIG")
    if override is not None:
        return override.parent
    return home().joinpath(*CONFIG_DIRNAME)


def legacy_config_dir():
    """Control plane of the old layout."""
    return home().joinpath(*LEGACY_CONFIG_DIRNAME)


def config_path():
    """The single config.yaml; AT_WS_CONFIG overrides the whole path."""
    override = _env_path("AT_WS_CONFIG")
    if override is not None:
        return override
    return config_dir() / "config.yaml"


def legacy_config_path():
    """Old settings.json, read while config.yaml does not exist (same rule as `lib.legacy_path`)."""
    if "AT_WS_CONFIG" in os.environ:
        return config_path().with_suffix(".json")
    return config_dir() / "settings.json"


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

    AT_WS_INSTALL_DIR, or ~/.local/share/ai-workspace. a standalone install pointed AT_WS_INSTALL_DIR at
    the clone (`.../app`), while the layout root is its parent: the harness and the mechanism are
    siblings of the clone, never inside it. `installer`, `drift` and the path helpers use this rule.
    """
    override = _env_path("AT_WS_INSTALL_DIR")
    if override is not None:
        return override.parent if override.name == "app" else override
    return home().joinpath(*INSTALL_DIRNAME)


def legacy_install_dir():
    """Installed layout root of the old layout."""
    return home().joinpath(*LEGACY_INSTALL_DIRNAME)


def install_dir():
    """Installed layout root (see `layout_root`): the parent of `app/`, `harness/` and `security/`."""
    return layout_root()


def harness_dir():
    """Installed harness text: AT_HARNESS_DIR, or `harness/` in the installed copy."""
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
    """The workspace's own code: `WS_DIR` when exported, else the parent of `src/` (the clone)."""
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


def legacy_state_dir():
    """State of the old layout, migrated once into `state_dir()`."""
    return home() / ".cache" / "workspace"


def _absolute(path):
    return os.path.realpath(os.path.abspath(os.path.expanduser(str(path))))


def _same_or_inside(path, root):
    try:
        left, right = _absolute(path), _absolute(root)
        return os.path.commonpath([left, right]) == right
    except (OSError, ValueError):
        return False


def _same_path(left, right):
    try:
        return _absolute(left) == _absolute(right)
    except (OSError, ValueError):
        return False


def _move_missing(source, target):
    """Move `source` to `target` only when `target` does not exist. Returns True when it migrated.

    A cross-device rename (`EXDEV`) copies instead and leaves the old entry in place: the migration
    never destroys the person's data. Any other OSError propagates so the caller can warn.
    """
    if target.exists() or target.is_symlink():
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.rename(source, target)
    except OSError as error:
        if error.errno != errno.EXDEV:
            raise
        if source.is_dir() and not source.is_symlink():
            shutil.copytree(source, target, symlinks=True)
        else:
            shutil.copy2(source, target, follow_symlinks=False)
    return True


_DECISIONS_LINE = re.compile(r"^(\s*decisions\s*:\s*)(.*?)(\s+#.*)?$")


def _decisions_line(line, legacy_root, target_root):
    """The same `decisions:` line with the legacy folder replaced, or None when it must stay.

    Only the `decisions:` key is considered, and only when its value is a plain (optionally quoted)
    path inside the legacy folder: a path the person chose elsewhere is never touched. Textual on
    purpose: the config keeps its comments and layout.
    """
    match = _DECISIONS_LINE.match(line)
    if match is None:
        return None
    prefix, raw, comment = match.group(1), match.group(2), match.group(3) or ""
    value = raw.strip()
    if not value:
        return None
    quote = ""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        quote = value[0]
        value = value[1:-1]
    if not _same_or_inside(value, legacy_root):
        return None
    target = Path(_absolute(target_root)) / os.path.relpath(_absolute(value), _absolute(legacy_root))
    return f"{prefix}{quote}{_tilde(target)}{quote}{comment}"


def _tilde(path):
    """The path with `~` when it is inside the home folder (the style of the default config)."""
    text = str(path)
    home_text = os.path.abspath(os.path.expanduser("~"))
    if text == home_text:
        return "~"
    if text.startswith(home_text + os.sep):
        return "~" + text[len(home_text):]
    return text


def _rewrite_decisions_line(path, legacy_root, target_root):
    """Rewrite the legacy `decisions:` path in the config at `path`, if there is one. True when written."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return False
    changed = False
    lines = []
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        rewritten = _decisions_line(body, legacy_root, target_root)
        if rewritten is None:
            lines.append(line)
        else:
            lines.append(rewritten + line[len(body):])
            changed = True
    if not changed:
        return False
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text("".join(lines), encoding="utf-8")
    temporary.replace(path)
    return True


def migrate_layout():
    """Move the old layout into the new one; return the migrated names.

    Idempotent and non-destructive: an explicit AT_WS_CONFIG/WS_STATE (and the install overrides)
    disable the matching migration, an entry already present at the destination is left where it is,
    and `app/` is never moved. `os.rename` is used; on a different device the entry is copied and the
    old one stays. `decisions.md` (person data referenced by the config) follows the config, and a
    `decisions:` line still pointing at the legacy folder is rewritten in place, including when the
    config had already been migrated by an earlier run.
    """
    moved = []
    if _env_path("AT_WS_CONFIG") is None:
        source_config = legacy_config_dir()
        target_config = config_dir()
        if not _same_path(source_config, target_config):
            if source_config.is_dir():
                entries = ["config.yaml", "decisions.md"]
                if _env_path("WS_STATE") is None:
                    entries.append("state")
                for name in entries:
                    source = source_config / name
                    if not (source.exists() or source.is_symlink()):
                        continue
                    if _move_missing(source, target_config / name):
                        moved.append(name)
            _rewrite_decisions_line(target_config / "config.yaml", source_config, target_config)
    if _env_path("AT_WS_INSTALL_DIR") is None:
        source_install = legacy_install_dir()
        target_install = install_dir()
        if source_install.is_dir() and not _same_path(source_install, target_install):
            entries = (("harness", "AT_HARNESS_DIR"), ("security", "AT_SECURITY_DIR"),
                       ("worktrees", None), ("completions", None))
            for name, override in entries:
                if override is not None and _env_path(override) is not None:
                    continue
                source = source_install / name
                if not (source.exists() or source.is_symlink()):
                    continue
                if _move_missing(source, target_install / name):
                    moved.append(name)
    return moved


def migrate_state():
    """Move the old `~/.cache/workspace` children into `state_dir()`; return the moved names.

    Idempotent and non-destructive: a declared WS_STATE disables the migration (the person chose
    the state folder), a child already present at the destination is left where it is, and nothing
    is ever moved into the legacy folder itself. An OSError propagates so the caller can warn.
    """
    if _env_path("WS_STATE") is not None:
        return []
    legacy = legacy_state_dir()
    destination = state_dir()
    if not legacy.is_dir() or _same_or_inside(destination, legacy):
        return []
    try:
        destination.mkdir(parents=True, exist_ok=True)
        children = sorted(legacy.iterdir(), key=lambda path: path.name)
        moved = []
        for child in children:
            target = destination / child.name
            if target.exists() or target.is_symlink():
                continue
            shutil.move(str(child), str(target))
            moved.append(child.name)
        return moved
    except OSError as error:
        raise OSError(f"cannot migrate {legacy} to {destination}: {error}") from error


def ensure_layout(migrate=True):
    """Create the control plane and state folders; migrate the old layout and state.

    `migrate_layout()` always runs (it only moves missing entries). The `migrate` flag controls the
    old `~/.cache/workspace` migration. The installed copy is not created here: that is the
    installer's job. Returns the names moved by `migrate_state()` (empty when nothing moved).
    """
    migrate_layout()
    for directory in (config_dir(), state_dir()):
        directory.mkdir(parents=True, exist_ok=True)
    return migrate_state() if migrate else []


USAGE = "usage: paths.py migrate"


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ("-h", "--help"):
        print(USAGE)
        return 0
    if argv != ["migrate"]:
        print(USAGE, file=sys.stderr)
        return 2
    try:
        ensure_layout()
    except OSError as error:
        print(f"paths: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
