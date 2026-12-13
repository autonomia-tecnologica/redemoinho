"""`redemoinho harness config` and `redemoinho harness update`: keep what the CLI installed in line with this repo.

`redemoinho harness config` shows the effective config: the path of config.yaml and its text.

`redemoinho harness update` compares six things with what this checkout ships and shows each drift:
  1. config.yaml with config/config.example.yaml. Only what is missing is added, by exact text: a key,
     or an item of a list. Nothing the person has is changed or removed. The `profiles` block is
     personal and is never offered. Each change is identified by its
     kind, path and value; the identities already applied are kept in state/config-offered.json next
     to config.yaml, so a pattern the person removed does not come back.
  2. the installed harness (~/.local/share/ai-workspace/harness): drift.check() reports it and
     policy_files.overlay_harness writes harness_source() over it: this checkout's docs/harness (rules/ included),
     or the canonical source only when there is none. Only what the overlay installed before (state/
     harness-overlay.json) and the source no longer has is removed; enforced.yaml, source.json and extras stay.
  3. the installed security/ files (gate.py and its modules, paths.py, yaml_min.py, i18n/pt-BR.json):
     byte compare with this checkout, the same files that policy_files.install_policy_files writes.
     Applying copies them again, on its own, even when the harness itself has no drift. Missing files
     count as drift.
  4. the generated settings of each profile (settings.expected_profile_settings), when manage is on.
  5. the Claude Code hooks: the installer's own step (`redemoinho hooks install`), run against a
     temporary HOME, shows whether it would change ~/.claude/settings.json. Applying runs it for real.
  6. the shell completion shims (`completion.shim_files`): byte compare with this checkout and write
     them where zsh and bash read completions. The shim holds no command list; the tree is read from
     commands.json on each use.

With `--dry-run` it only shows. Without it, it prints the config diff, writes a backup of
config.yaml before changing it, and fixes the rest. A second run changes nothing.

Stdlib only. End-user text comes from i18n/pt-BR.json (`config.*` keys).
"""
import difflib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from redemoinho_cli.base import paths
from redemoinho_cli.base.i18n import t
from redemoinho_cli.core.config import merge as config_merge
from redemoinho_cli.core.config import profiles, settings, store
from redemoinho_cli.core.config.merge import identity, load_offered, plan_config, save_offered, state_path
from redemoinho_cli.core.harness import drift
from redemoinho_cli.features.harness import common, links
from redemoinho_cli.features.harness import policy as policy_files

STATE_FILE = config_merge.STATE_FILE
PERSONAL_KEYS = config_merge.PERSONAL_KEYS

ROOT = Path(__file__).resolve().parents[3]   # CLI root
REDEMOINHO = ROOT / "redemoinho"
EXAMPLE = ROOT / "config" / "config.example.yaml"


# --- description of a change -------------------------------------------------------------------

def _describe(change):
    value = json.dumps(change["value"], ensure_ascii=False)
    if len(value) > 90:
        value = value[:87] + "..."
    path = ".".join(change["path"])
    key = {"key": "config.update.key", "item": "config.update.item", "open": "config.update.open"}[change["kind"]]
    return t(key, path=path, value=value)


# --- the four steps -----------------------------------------------------------------------------

def _config_step(apply):
    """(exit status, remaining) for config.yaml against the example."""
    print(t("config.section.config"))
    path = store.config_path()
    if not path.is_file():
        print(t("config.update.no_file"))
        return 0, False
    user_text = path.read_text(encoding="utf-8")
    example_text = EXAMPLE.read_text(encoding="utf-8")
    try:
        offered = load_offered()
    except (OSError, ValueError) as error:
        print(t("config.update.state_error", path=str(state_path()), error=str(error)))
        return 1, False
    try:
        new_text, plan = plan_config(user_text, example_text, offered)
    except (OSError, ValueError) as error:
        print(t("config.update.not_written", error=str(error)))
        return 1, False
    for change in plan.changes:
        print(_describe(change))
    for manual in plan.manual:
        print(t("config.update.manual", path=manual))
    if plan.skipped:
        print(t("config.update.skipped", count=plan.skipped))
    if not plan.changes:
        print(t("config.update.none"))
        return 0, bool(plan.manual)
    if not apply:
        return 0, True
    print(t("config.update.diff"))
    sys.stdout.writelines(difflib.unified_diff(
        user_text.splitlines(keepends=True), new_text.splitlines(keepends=True),
        fromfile="config.yaml", tofile="config.yaml (novo)"))
    try:
        backup = store.write_config_text(new_text)
        save_offered(identity(change) for change in plan.changes)
    except OSError as error:
        print(t("config.update.not_written", error=str(error)))
        return 1, True
    print(t("config.update.applied", backup=str(backup) if backup else "-"))
    return 0, False


def _inside(path, root):
    """True when `path` is `root` or lies under it. The harness copy removes its target first, so a target
    inside the running code (AT_WS_INSTALL_DIR pointing at the clone) must never be copied over."""
    try:
        Path(path).resolve().relative_to(Path(root).resolve())
        return True
    except ValueError:
        return False


def harness_source():
    """Directory copied to the installed harness: this checkout's `docs/harness` (or `harness/`
    in a packaged install), or AT_HARNESS_SOURCE
    when the tests set it."""
    return common.harness_source()


def _source_changed(source, target):
    """True when the installed copy was taken from another source than `source` (drift.check compares
    the recorded source only, so a switch of source needs this extra check)."""
    record, error = drift.read_record(target)
    if error or record is None:
        return False
    recorded = record.get("source")
    return not isinstance(recorded, str) or Path(recorded).expanduser().resolve() != Path(source).resolve()


def _harness_step(apply):
    print(t("config.section.harness"))
    issues = drift.check()
    source = harness_source()
    if source is not None and _source_changed(source, drift.harness_dir()):
        issues.append(("drift", t("config.harness.source_changed", path=str(source))))
    if not issues:
        print(t("config.harness.none"))
        return 0, False
    for _level, message in issues:
        print(t("config.harness.issue", message=message))
    remaining = [level for level, _message in issues if level != "note"]
    if not remaining:
        return 0, False
    if not apply:
        return 0, True
    if source is None:
        print(t("config.harness.no_source"))
        return 1, True
    target = drift.harness_dir()
    if _inside(target, ROOT) or _inside(target.parent / "security", ROOT):
        print(t("config.harness.inside_code", path=str(target)))
        return 1, True
    try:
        warning = policy_files.overlay_harness(source, target)
    except OSError as error:
        print(t("config.harness.failed", error=str(error)))
        return 1, True
    if warning:
        print(t("installer.harness.render_failed",
                path=str(target.parent / "security" / "settings.json"), error=warning))
    still = [message for level, message in drift.check() if level != "note"]
    for message in still:
        print(t("config.harness.still", message=message))
    print(t("config.harness.applied", path=str(target)))
    return (1 if still else 0), bool(still)


def security_dir():
    """The installed security/ folder: next to the installed harness (overlay_harness writes it there)."""
    return drift.harness_dir().parent / "security"


def security_drift():
    """Destinations of the policy files (policy_files.POLICY_SOURCES) that differ from this checkout, or are
    missing in the installed security/. Only files this checkout ships are compared."""
    security = security_dir()
    drifted = []
    for folder, name, destination in policy_files.POLICY_SOURCES:
        source = ROOT / folder / name
        if not source.is_file():
            continue
        installed = security / destination
        if not installed.is_file() or installed.read_bytes() != source.read_bytes():
            drifted.append(destination)
    return drifted


def _security_step(apply):
    """(exit status, remaining) for the installed security/ files against this checkout."""
    print(t("config.section.security"))
    drifted = security_drift()
    if not drifted:
        print(t("config.security.none"))
        return 0, False
    for name in drifted:
        print(t("config.security.drift", name=name))
    if not apply:
        return 0, True
    security = security_dir()
    if _inside(security, ROOT):
        print(t("config.security.inside_code", path=str(security)))
        return 1, True
    try:
        policy_files.install_policy_files(security)
    except OSError as error:
        print(t("config.security.failed", error=str(error)))
        return 1, True
    still = security_drift()
    for name in still:
        print(t("config.security.still", name=name))
    print(t("config.security.applied", path=str(security)))
    return (1 if still else 0), bool(still)


def _read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _profiles_step(apply):
    print(t("config.section.profiles"))
    if not store.manage_enabled():
        print(t("config.profiles.skipped"))
        return 0, False
    status, drifted = 0, []
    for name in profiles.profile_names():
        try:
            expected = settings.expected_profile_settings(name)
        except store.SettingsError as error:
            print(t("config.profiles.error", name=name, error=str(error)))
            status = 1
            continue
        if expected is None:
            continue
        path = settings.profile_settings_path(name)
        if _read_json(path) != expected:
            drifted.append(name)
            print(t("config.profiles.drift", name=name, path=str(path)))
    if not drifted and status == 0:
        print(t("config.profiles.none"))
        return 0, False
    if not apply:
        return status, bool(drifted)
    for name in drifted:
        try:
            settings.ensure_profile_settings(name)
            print(t("config.profiles.applied", name=name))
        except store.SettingsError as error:
            print(t("config.profiles.error", name=name, error=str(error)))
            status = 1
    return status, False


def _run_hook_step(env=None, capture=True):
    # The check runs under a temporary HOME (see hooks_would_change), but the gate command must be
    # the installed one, or the comparison would always differ from the real settings.
    base = dict(os.environ if env is None else env)
    base.setdefault("AT_SECURITY_DIR", str(settings.security_dir()))
    base.setdefault("AT_HARNESS_DIR", str(paths.harness_dir()))
    return subprocess.run([sys.executable, str(REDEMOINHO), "hooks", "install"], env=base,
                          capture_output=capture, text=True)


def hooks_would_change():
    """True when the installer's hook step would change ~/.claude/settings.json. It runs on a copy in a
    temporary HOME, so the real file is never touched by the check."""
    real = Path.home() / ".claude" / "settings.json"
    original = real.read_bytes() if real.is_file() else None
    with tempfile.TemporaryDirectory() as scratch:
        copy = Path(scratch) / ".claude" / "settings.json"
        if original is not None:
            copy.parent.mkdir(parents=True)
            copy.write_bytes(original)
        result = _run_hook_step(env=dict(os.environ, HOME=scratch))
        after = copy.read_bytes() if copy.is_file() else None
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout or "").strip() or str(result.returncode))
    return after != original


def _hooks_step(apply):
    print(t("config.section.hooks"))
    if not store.manage_enabled():
        print(t("config.hooks.skipped"))
        return 0, False
    try:
        changed = hooks_would_change()
    except (OSError, RuntimeError) as error:
        print(t("config.hooks.failed", error=str(error)))
        return 1, False
    if not changed:
        print(t("config.hooks.none"))
        return 0, False
    print(t("config.hooks.drift"))
    if not apply:
        return 0, True
    result = _run_hook_step(capture=False)
    if result.returncode != 0:
        print(t("config.hooks.failed", error=str(result.returncode)))
        return 1, True
    print(t("config.hooks.applied"))
    return 0, False


def _completion_step(apply):
    """The completion shim each shell reads; it is small and its content comes from this checkout."""
    # Local import: features/ does not import app/ at load; the generator needs the whole catalog.
    from redemoinho_cli.app import completion
    print(t("config.section.completion"))
    drifted = []
    for path, content in completion.shim_files().items():
        try:
            current = path.read_text(encoding="utf-8")
        except OSError:
            current = None
        if current != content:
            drifted.append((path, content))
    if not drifted:
        print(t("config.completion.none"))
        return 0, False
    for path, _content in drifted:
        print(t("config.completion.drift", path=str(path)))
    if not apply:
        return 0, True
    for path, content in drifted:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        except OSError as error:
            print(t("config.completion.failed", path=str(path), error=str(error)))
            return 1, True
        print(t("config.completion.applied", path=str(path)))
    return 0, False


# --- commands -----------------------------------------------------------------------------------

def show():
    path = store.config_path()
    print(t("config.show.path", path=str(path)))
    if path.is_file():
        print(path.read_text(encoding="utf-8").rstrip("\n"))
    elif store.legacy_path().is_file():
        print(t("config.show.legacy", path=str(store.legacy_path())))
        print(store.legacy_path().read_text(encoding="utf-8").rstrip("\n"))
    else:
        print(t("config.show.missing"))
    store.read_config()
    if store.CONFIG_ERROR:
        print(t("config.show.error", error=str(store.CONFIG_ERROR)))
        return 1
    return 0


def update(apply):
    status, remaining = 0, False
    for step in (_config_step, _harness_step, _security_step, _profiles_step, _hooks_step,
                 _completion_step, links.step):
        code, step_remaining = step(apply)
        status = max(status, code)
        remaining = remaining or step_remaining
    if not apply and remaining:
        print(t("config.hint"))
    elif apply and status == 0:
        print(t("config.done"))
    return status


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        return show()
    if argv == ["update"]:
        return update(apply=True)
    if argv == ["update", "--dry-run"]:
        return update(apply=False)
    print(t("config.usage"), file=sys.stderr)
    return 2
