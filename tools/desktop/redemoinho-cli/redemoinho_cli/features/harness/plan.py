"""`redemoinho harness install|remove --dry-run`: show what would change, write nothing and ask nothing.

It only reads. The hooks preview runs the real hook step on a copy of the settings in a temporary folder.
"""
import shutil
import sys
import tempfile
from pathlib import Path

from redemoinho_cli.base import paths
from redemoinho_cli.base.i18n import t
from redemoinho_cli.features.harness import agent_config
from redemoinho_cli.features.harness import common
from redemoinho_cli.features.harness import hooks as claude_hooks
from redemoinho_cli.features.harness import manifest as manifests
from redemoinho_cli.features.harness import policy as policy_files
from redemoinho_cli.features.harness import shim as claude_shim


def _item(ui, action, path):
    ui.line(t("installer.plan.item", action=t("installer.plan.action." + action), path=common.display(path)))


def _same_bytes(path, content):
    return path.is_file() and path.read_bytes() == content


def _file_action(path, content):
    if not path.exists() and not path.is_symlink():
        return "create"
    return "keep" if not path.is_symlink() and _same_bytes(path, content) else "update"


def _config(ui):
    """Preview config.yaml; returns (manage, harness_managed) as the existing file has them."""
    ui.section(t("installer.config.title"))
    path = common.config_path()
    legacy = common.legacy_config_path()
    if not path.exists() and not path.is_symlink():
        if legacy.exists() or legacy.is_symlink():
            ui.warn(t("installer.config.legacy", legacy=common.display(legacy), config=common.display(path)))
        else:
            _item(ui, "create", path)
            ui.line(t("installer.plan.answers"))
        return True, True
    try:
        data = agent_config.read_config_file(path)
    except (OSError, ValueError) as error:
        ui.error(t("installer.config.read_failed", path=common.display(path), error=str(error)))
        return None
    _item(ui, "update", path)
    ui.line(t("installer.plan.answers"))
    profiles = data.get("profiles")
    removed, _agent = agent_config.migrate_legacy_profiles(dict(profiles) if isinstance(profiles, dict) else {},
                                                           data.get("agent"))
    if removed:
        ui.line(t("installer.plan.profiles_removed", names=", ".join(sorted(removed))))
    return data.get("manage") is not False, data.get("harness_managed") is not False


def _policy(ui, source):
    """Preview the installed `harness/` and `security/`: both trees are replaced by the install."""
    target = common.layout_root() / "harness"
    security = common.layout_root() / "security"
    wanted = {target / "enforced.yaml": (Path(source) / "enforced.yaml").read_bytes()}
    for folder, name, destination in policy_files.POLICY_SOURCES:
        origin = common.ROOT / folder / name
        if origin.is_file():
            wanted[security / destination] = origin.read_bytes()
    for path, content in wanted.items():
        _item(ui, _file_action(path, content), path)
    generated = (security / "settings.json", target / common.SOURCE_FILE)
    for path in generated:
        _item(ui, "update" if path.exists() else "create", path)
    for tree in (target, security):
        for path in sorted(tree.rglob("*")) if tree.is_dir() else ():
            if path.is_dir() or "__pycache__" in path.parts or path in wanted or path in generated:
                continue
            _item(ui, "delete", path)


def _shim(ui):
    path = claude_shim.shim_path()
    if path.is_file():
        existing = path.read_text(encoding="utf-8")
        if claude_shim.strip_shim(existing) != existing:
            ui.line(t("installer.plan.shim", path=common.display(path)))


def _hooks(ui):
    """Run the hook step on a copy of the settings; returns False when the real step would fail."""
    settings = common.HOME / ".claude" / "settings.json"
    try:
        with tempfile.TemporaryDirectory() as scratch:
            copy = Path(scratch) / "settings.json"
            if settings.exists():
                shutil.copyfile(settings, copy)
            changed = claude_hooks.install_claude_hooks(copy)["changed"]
    except (OSError, ValueError) as error:
        ui.error(t("installer.hooks.failed", code=1, output=str(error)))
        return False
    if not changed:
        _item(ui, "keep", settings)
        return True
    _item(ui, "update" if settings.exists() else "create", settings)
    ui.line(t("installer.plan.hooks", names=", ".join(changed)))
    if settings.exists():
        backup = settings.with_name(settings.name + ".bak-workspace")
        _item(ui, "update" if backup.exists() else "create", backup)
    return True


def install(ui):
    """What `harness install` would do; 1 when a step would abort it."""
    # Local import: features/ does not import app/ at load; the generator needs the whole catalog.
    from redemoinho_cli.app import completion
    sys.dont_write_bytecode = True      # the hook preview imports the installed gate
    code = 0
    ui.section(t("installer.plan.title"))

    ui.section(t("installer.plan.state"))
    for directory in (paths.config_dir(), paths.state_dir(), common.state_dir()):
        _item(ui, "keep" if directory.is_dir() else "create", directory)
    for legacy in (paths.legacy_config_dir(), paths.legacy_install_dir(), paths.legacy_state_dir()):
        if legacy.is_dir():
            ui.line(t("installer.plan.migrate", path=common.display(legacy)))

    ui.section(t("installer.cli.title"))
    link = common.HOME / common.CLI_DIR / "redemoinho"
    target = common.ROOT / "redemoinho"
    if link.is_dir() and not link.is_symlink():
        ui.error(t("installer.error", error=f"{common.display(link)} is a directory"))
        code = 1
    elif link.is_symlink() and link.readlink() == target:
        _item(ui, "keep", link)
    else:
        _item(ui, "update" if link.exists() or link.is_symlink() else "create", link)

    ui.section(t("installer.completion.title"))
    for path, content in completion.shim_files(common.HOME).items():
        _item(ui, _file_action(path, content.encode("utf-8")), path)

    managed = _config(ui)
    if managed is None:
        return 1
    manage, harness_managed = managed

    ui.section(t("installer.harness.title"))
    if harness_managed:
        source = common.harness_source()
        if source is None:
            ui.error(t("installer.harness.missing", path=common.display(common.harness_candidates()[0])))
            return 1
        _policy(ui, source)
    else:
        ui.line(t("installer.harness_managed.skipped"))
    _shim(ui)

    ui.section(t("installer.hooks.title"))
    if not manage:
        ui.line(t("installer.hooks.skipped"))
    elif not _hooks(ui):
        code = 1
    ui.line(t("installer.plan.done"))
    return code


def remove(ui):
    """What `harness remove` would restore or delete."""
    ui.section(t("installer.plan.title"))
    try:
        manifest = manifests.Manifest.load(common.state_dir())
    except common.ManifestError as error:
        ui.error(t("installer.error", error=str(error)))
        return 1
    entries = manifest.entries if manifest is not None else []
    for entry in reversed(entries):
        if not manifests.entry_allowed(entry):
            ui.warn(t("installer.remove.entry_skipped", path=common.display(entry["path"]),
                      reason=t("installer.remove.reason.outside")))
            continue
        ui.line(t("installer.remove.item", path=common.display(entry["path"]),
                  kind=t("installer.remove.kind." + entry["kind"])))
    settings = common.generated_settings_dir()
    has_settings = settings.exists() or settings.is_symlink()
    if has_settings:
        ui.line(t("installer.remove.item", path=common.display(settings),
                  kind=t("installer.remove.kind.settings")))
    if not entries and not has_settings:
        ui.line(t("installer.remove.nothing"))
    ui.line(t("installer.plan.done"))
    return 0
