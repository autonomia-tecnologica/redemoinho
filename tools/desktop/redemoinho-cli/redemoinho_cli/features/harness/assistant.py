"""Plain-text installer of the harness and hooks, and its killswitch.

`redemoinho harness install` runs this assistant; `redemoinho harness remove` runs it with `--remove`.
With `--dry-run` neither asks nor writes anything (`plan.py`). Unknown arguments stop it.
The assistant is a step-by-step text mode: every step asks for explicit confirmation before
anything is written. Every path it touches is recorded in a manifest with a backup, and system
commands are only shown: the installer never runs an administrative command or installs packages.
The person runs what is shown with the elevation they use.

Stdlib only. All end-user text comes from i18n/pt-BR.json (`installer.*` keys).

Path overrides (also used by the tests): HOME, AT_WS_CONFIG, WS_STATE,
AT_HARNESS_SOURCE (disables the default harness search when set), AT_WS_INSTALL_STATE, SHELL,
AT_WS_PLATFORM (tests only: pretend to be another OS for the macOS hints) and
AT_WS_INSTALL_DIR.
"""
import copy
import os
import shutil
import sys
from pathlib import Path

from redemoinho_cli.base import paths, yaml_min
from redemoinho_cli.base.i18n import t
from redemoinho_cli.features.harness import agent_config
from redemoinho_cli.features.harness import common
from redemoinho_cli.features.harness import dependencies as deps
from redemoinho_cli.features.harness import hooks as claude_hooks
from redemoinho_cli.features.harness import manifest as manifests
from redemoinho_cli.features.harness import plan
from redemoinho_cli.features.harness import policy as policy_files
from redemoinho_cli.features.harness import prompt
from redemoinho_cli.features.harness import shim as claude_shim


# --- installer ---------------------------------------------------------------------------------

class Assistant:
    def __init__(self, ui):
        self.ui = ui
        self.manifest = None
        self.manage = True      # `manage: false` only when the person says the workspace does not manage
        self.harness_managed = True     # separate switch, asked whatever `manage` says
        self.dependency_warnings = []   # labels repeated by finish() so success is never silent

    def manifest_for(self):
        if self.manifest is None:
            self.manifest = manifests.Manifest.create(common.state_dir())
        return self.manifest

    def ensure_dir(self, path):
        path = Path(path)
        missing, probe = [], path
        while not probe.exists() and not probe.is_symlink():
            missing.append(probe)
            if probe.parent == probe:
                break
            probe = probe.parent
        for directory in reversed(missing):
            self.manifest_for().record(directory)
            directory.mkdir(exist_ok=True)

    def write(self, path, content, mode=0o644):
        path = Path(path)
        self.ensure_dir(path.parent)
        self.manifest_for().record(path)
        if path.is_dir() and not path.is_symlink():
            raise OSError(f"{path} is a directory")
        common.remove_path(path)
        path.write_text(content, encoding="utf-8")
        os.chmod(path, mode)

    def install(self):
        if common.is_root():
            self.ui.error(t("installer.root.refused"))
            return 1
        self.ui.section(t("installer.title"))
        self.ui.line(t("installer.install.intro", bin=common.display(common.HOME / common.CLI_DIR / "redemoinho"),
                       harness=common.display(common.layout_root() / "harness")))
        try:
            self.ui.confirm("installer.install.confirm")
            self.prepare_layout()
            self.dependencies()
            self.install_cli()
            self.install_completion()
            self.install_config()
            self.install_harness()
            self.install_hooks()
        except common.Aborted:
            if self.manifest is not None and self.manifest.entries:
                self.ui.line(t("installer.abort.partial"))
            return 1
        except (common.ManifestError, OSError) as error:
            self.ui.error(t("installer.error", error=str(error)))
            return 1
        self.finish()
        return 0

    def prepare_layout(self):
        """Create the control plane and state folders and migrate the old state.

        The folders are not manifest entries: `remove` only removes them when they end up empty, so
        migrated state (the person's data) is never deleted by the killswitch. The installed copy
        (`app/`, `harness/`, `security/`) is not touched here; `install_harness` owns it.
        """
        planned = (paths.state_dir(), paths.config_dir())
        created = set()
        for directory in planned:
            probe = directory
            while not probe.exists() and not probe.is_symlink():
                created.add(str(probe))
                if probe.parent == probe:
                    break
                probe = probe.parent
        try:
            paths.ensure_layout(migrate=False)
            moved = paths.migrate_state()
        except OSError as error:
            self.ui.warn(t("installer.migrate.failed", error=str(error)))
            moved = []
        manifest = self.manifest_for()
        # Deepest first, so `remove` can rmdir from the leaves up. Directories that end up with the
        # person's migrated state stay where they are (rmdir fails silently in cleanup).
        for directory in sorted(created, key=lambda name: len(Path(name).parts), reverse=True):
            if directory not in manifest.state_dirs_created:
                manifest.state_dirs_created.append(directory)
        manifest.save()
        if moved:
            self.ui.line(t("installer.migrate.moved", names=", ".join(moved),
                           path=common.display(paths.state_dir())))

    def dependency_status(self):
        """(found labels, unmet (name, label) pairs) with the version probes the tests fake."""
        found, unmet = [], []
        for name in deps.REQUIRED:
            path = shutil.which(name)
            if not path:
                unmet.append((name, name))
                continue
            version = deps.tool_version(name, path)
            minimum = deps.MIN_VERSIONS.get(name)
            if minimum and version and version < minimum:
                # Language-neutral label; the surrounding text comes from i18n.
                unmet.append((name, f"{name} {deps.format_version(version)} < {deps.format_version(minimum)}"))
            else:
                found.append(f"{name} {deps.format_version(version)}" if version else name)
        bash_version = deps.tool_version("bash", deps.BASH)
        minimum = deps.MIN_VERSIONS["bash"]
        if bash_version and bash_version < minimum:
            unmet.append(("bash", f"bash {deps.format_version(bash_version)} < {deps.format_version(minimum)}"))
        else:
            found.append(f"bash {deps.format_version(bash_version)}" if bash_version else f"bash ({deps.BASH})")
        return found, unmet

    def dependencies(self):
        self.ui.section(t("installer.deps.title"))
        found, unmet = self.dependency_status()
        self.dependency_warnings = [label for _name, label in unmet]
        optional_missing = [name for name in deps.OPTIONAL if not shutil.which(name)]
        if found:
            self.ui.line(t("installer.deps.found", names=", ".join(found)))
        manager = deps.package_manager()
        if unmet:
            self.ui.warn(t("installer.deps.missing_required",
                           names=", ".join(label for _name, label in unmet)))
            # A fresh Mac has no package manager: show Homebrew first, never an elevated command.
            if deps.platform_name() == "darwin" and manager is None:
                self.ui.line(t("installer.deps.command", name="Homebrew",
                               command=deps.HOMEBREW_BOOTSTRAP))
                self.ui.line(t("installer.deps.command", name="bash python",
                               command="brew install bash python"))
            for name, _label in unmet:
                command = deps.install_command(name, manager)
                if command:
                    self.ui.line(t("installer.deps.command", name=name, command=command))
                else:
                    self.ui.line(t("installer.deps.unknown_manager", name=name))
            self.ui.line(t("installer.deps.no_privilege"))
            self.ui.confirm("installer.deps.confirm")
        if optional_missing:
            self.ui.line(t("installer.deps.optional", names=", ".join(optional_missing)))
            for name in optional_missing:
                command = deps.install_command(name, manager)
                if command:
                    self.ui.line(t("installer.deps.optional_command", name=name, command=command))

    def install_cli(self):
        self.ui.section(t("installer.cli.title"))
        link = common.HOME / common.CLI_DIR / "redemoinho"
        target = common.ROOT / "redemoinho"
        self.ui.line(t("installer.cli.plan", link=common.display(link), target=str(target)))
        self.ui.confirm("installer.cli.confirm")
        self.ensure_dir(link.parent)
        self.manifest_for().record(link)
        if link.is_dir() and not link.is_symlink():
            self.ui.error(t("installer.error", error=f"{common.display(link)} is a directory"))
            raise common.Aborted()
        common.remove_path(link)
        os.symlink(str(target), str(link))
        self.ui.ok(t("installer.cli.ok", link=common.display(link), target=str(target)))
        if str(link.parent) not in os.environ.get("PATH", "").split(os.pathsep):
            self.ui.warn(t("installer.cli.path_warning", dir=common.display(link.parent)))

    def install_completion(self):
        """The shim each shell reads; the command tree stays in `commands.json`, never copied here."""
        # Local import: features/ does not import app/ at load; the generator needs the whole catalog.
        from redemoinho_cli.app import completion
        self.ui.section(t("installer.completion.title"))
        files = completion.shim_files(common.HOME)
        for path in files:
            self.ui.line(t("installer.completion.plan", file=common.display(path)))
        self.ui.confirm("installer.completion.confirm")
        for path, content in files.items():
            self.write(path, content)
            self.ui.ok(t("installer.completion.ok", file=common.display(path)))

    def install_config(self):
        """Ask the item 93/107 questions and seed/update only what was chosen.

        Before writing anything: whether the workspace manages the agent options (`manage`), which
        providers to include, and which marked profile is the default. An existing config keeps
        every other key and every profile it already had; the known legacy names are migrated and
        the marked profiles are added or updated. The install never seeds the whole example, so
        unmarked providers are not written."""
        self.ui.section(t("installer.config.title"))
        path = common.config_path()
        legacy = common.legacy_config_path()
        existing = path.exists() or path.is_symlink()
        if not existing and (legacy.exists() or legacy.is_symlink()):
            self.ui.warn(t("installer.config.legacy", legacy=common.display(legacy), config=common.display(path)))
            return
        self.manage = self.ui.yes_no("installer.manage.question")
        self.harness_managed = self.ui.yes_no("installer.harness_managed.question")
        selected = self.ui.providers("installer.providers.question")
        default = (self.ui.default_profile("installer.default.question", selected)
                   if selected else None)
        if existing:
            try:
                data = agent_config.read_config_file(path)
            except (OSError, ValueError) as error:
                self.ui.error(t("installer.config.read_failed", path=common.display(path), error=str(error)))
                raise common.Aborted()
            self.ui.line(t("installer.config.exists", path=common.display(path)))
        else:
            self.ui.line(t("installer.config.plan", path=common.display(path)))
            data = agent_config.example_config()
        profiles = data.get("profiles")
        if not isinstance(profiles, dict):
            profiles = {}
        _applied, agent = agent_config.migrate_legacy_profiles(profiles, data.get("agent"))
        for name in selected:
            profiles[name] = copy.deepcopy(agent_config.PROVIDER_PROFILES[name])
        if default:
            agent = default
        if not agent:
            agent = "claude"
        data["manage"] = self.manage
        data["harness_managed"] = self.harness_managed
        data["agent"] = agent
        if profiles or "profiles" in data:
            data["profiles"] = profiles
        manage_text = t("installer.manage.true") if self.manage else t("installer.manage.false")
        selected_text = ", ".join(selected) if selected else t("installer.providers.none")
        self.ui.line(t("installer.config.update_plan", path=common.display(path), manage=manage_text,
                       agent=agent, profiles=selected_text))
        self.ui.confirm("installer.config.update_confirm" if existing else "installer.config.confirm")
        text = yaml_min.dumps(data)
        if yaml_min.loads(text) != data:
            raise OSError(t("installer.config.roundtrip", path=common.display(path)))
        self.ensure_dir(path.parent)
        self.write(path, text)
        self.ui.ok(t("installer.config.updated" if existing else "installer.config.created",
                     path=common.display(path)))

    def install_harness(self):
        """Install only the policy the gate needs; the harness text is retired.

        The installed folder keeps `enforced.yaml` and `source.json` (the gate and the renderer read
        them) and drops `HARNESS.md`, `CLAUDE.md` and `rules/`. No shim is written; an existing one is
        removed, because there is no harness text to import.
        """
        if not self.harness_managed:
            self.ui.line(t("installer.harness_managed.skipped"))
            self.clear_shim()
            return
        self.ui.section(t("installer.harness.title"))
        source = common.harness_source()
        if source is None:
            candidate = common.harness_candidates()[0]
            self.ui.error(t("installer.harness.missing", path=common.display(candidate)))
            raise common.Aborted()
        policy = Path(source) / "enforced.yaml"
        if not policy.is_file():
            self.ui.error(t("installer.harness.missing", path=common.display(policy)))
            raise common.Aborted()
        self.ui.line(t("installer.harness.source", path=common.display(source)))
        self.ui.line(t("installer.harness.files", files="enforced.yaml"))
        self.ui.confirm("installer.harness.confirm_want")
        target = common.layout_root() / "harness"
        security = common.layout_root() / "security"
        self.ensure_dir(target.parent)
        self.manifest_for().record(target, tree=True)
        self.manifest_for().record(security, tree=True)
        try:
            warning = policy_files.copy_harness(source, target)
        except OSError as error:
            self.ui.error(t("installer.harness.copy_failed", error=str(error)))
            raise common.Aborted()
        if warning:
            self.ui.warn(t("installer.harness.render_failed",
                           path=common.display(security / "settings.json"), error=warning))
        self.ui.ok(t("installer.harness.installed", path=common.display(target)))
        self.ui.ok(t("installer.security.installed", path=common.display(security)))
        self.clear_shim()

    def clear_shim(self):
        """Remove the old `@HARNESS.md` block from ~/.claude/CLAUDE.md, if it is there."""
        if claude_shim.remove_shim():
            self.ui.ok(t("installer.harness.shim_removed", path=common.display(claude_shim.shim_path())))

    def install_hooks(self):
        """Register the gate hooks in the person's Claude Code settings.

        The whole file (and the backup the install creates) is recorded before the call: removal
        restores both verbatim, never editing third-party hooks selectively.
        """
        self.ui.section(t("installer.hooks.title"))
        if not self.manage:
            self.ui.line(t("installer.hooks.skipped"))
            return
        claude = common.HOME / ".claude"
        settings = claude / "settings.json"
        backup = claude / "settings.json.bak-workspace"
        self.ui.line(t("installer.hooks.plan", settings=common.display(settings), backup=common.display(backup)))
        self.ui.confirm("installer.hooks.confirm")
        self.ensure_dir(claude)
        self.manifest_for().record(settings)
        self.manifest_for().record(backup)
        try:
            result = claude_hooks.install_claude_hooks(settings)
        except (OSError, ValueError) as error:
            self.ui.error(t("installer.hooks.failed", code=1, output=str(error)))
            raise common.Aborted()
        self.ui.line(claude_hooks.hooks_summary_text(result))
        self.ui.ok(t("installer.hooks.done", path=common.display(settings)))

    def finish(self):
        warnings = list(self.dependency_warnings)
        for name in deps.REQUIRED:
            if not shutil.which(name) and name not in warnings:
                warnings.append(name)
        if warnings:
            self.ui.warn(t("installer.done.missing", names=", ".join(warnings)))
        self.ui.section(t("installer.done.title"))
        self.ui.line(t("installer.done.next") if self.manage else t("installer.done.next_unmanaged"))

    def remove(self):
        if common.is_root():
            self.ui.error(t("installer.root.refused"))
            return 1
        self.ui.section(t("installer.remove.title"))
        try:
            manifest = manifests.Manifest.load(common.state_dir())
        except common.ManifestError as error:
            self.ui.error(t("installer.error", error=str(error)))
            return 1
        settings = common.generated_settings_dir()
        has_settings = settings.exists() or settings.is_symlink()
        if manifest is None or not manifest.entries:
            if not has_settings:
                self.ui.line(t("installer.remove.nothing"))
                if manifest is not None:
                    manifest.cleanup()
                elif common.state_dir().exists():
                    try:
                        common.state_dir().rmdir()
                    except OSError:
                        pass
                return 0
            self.ui.line(t("installer.remove.settings_only", path=common.display(settings)))
            try:
                self.ui.confirm("installer.remove.confirm")
            except common.Aborted:
                return 1
            code = self.remove_generated_settings(settings)
            if code == 0 and manifest is not None:
                manifest.cleanup()
            return code
        self.ui.line(t("installer.remove.intro"))
        for entry in manifest.entries:
            self.ui.line(t("installer.remove.item", path=common.display(entry["path"]),
                           kind=t("installer.remove.kind." + entry["kind"])))
        if has_settings:
            self.ui.line(t("installer.remove.item", path=common.display(settings),
                           kind=t("installer.remove.kind.settings")))
        try:
            self.ui.confirm("installer.remove.confirm")
        except common.Aborted:
            return 1
        failed = False
        for entry in reversed(manifest.entries):
            if not manifests.entry_allowed(entry):
                self.ui.warn(t("installer.remove.entry_skipped", path=common.display(entry["path"]),
                               reason=t("installer.remove.reason.outside")))
                failed = True
                continue
            try:
                manifests.restore_entry(entry)
            except common.Skip as error:
                self.ui.warn(t("installer.remove.entry_skipped", path=common.display(entry["path"]),
                               reason=t("installer.remove.reason." + error.reason)))
                continue
            except Exception as error:                     # noqa: BLE001 - report and keep the manifest
                failed = True
                self.ui.error(t("installer.remove.error", path=common.display(entry["path"]),
                                error=str(error)))
                continue
            self.ui.ok(t("installer.remove.entry_ok", path=common.display(entry["path"])))
        if has_settings:
            try:
                common.remove_path(settings)
                self.ui.ok(t("installer.remove.entry_ok", path=common.display(settings)))
            except Exception as error:                     # noqa: BLE001 - report and keep the manifest
                failed = True
                self.ui.error(t("installer.remove.error", path=common.display(settings),
                                error=str(error)))
        if failed:
            self.ui.error(t("installer.remove.partial"))
            return 1
        manifest.cleanup()
        self.ui.ok(t("installer.remove.done"))
        return 0

    def remove_generated_settings(self, path):
        try:
            common.remove_path(path)
        except Exception as error:                         # noqa: BLE001 - report and keep state
            self.ui.error(t("installer.remove.error", path=common.display(path), error=str(error)))
            return 1
        self.ui.ok(t("installer.remove.entry_ok", path=common.display(path)))
        self.ui.ok(t("installer.remove.settings_done"))
        return 0


# `--text` is accepted and does nothing: the step-by-step text mode is the only one.
ARGUMENTS = ("--remove", "--dry-run", "--text", "-h", "--help")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    ui = prompt.UI()
    # Closed list: anything else stops here, before any step can ask or write.
    unknown = [argument for argument in argv if argument not in ARGUMENTS]
    if unknown:
        ui.error(t("installer.error", error=t("installer.unknown_arg", arg=unknown[0])))
        ui.line(t("installer.usage"))
        return 2
    if "-h" in argv or "--help" in argv:
        ui.line(t("installer.usage"))
        return 0
    removing = "--remove" in argv
    if "--dry-run" in argv:
        if common.is_root():
            ui.error(t("installer.root.refused"))
            return 1
        return plan.remove(ui) if removing else plan.install(ui)
    assistant = Assistant(ui)
    return assistant.remove() if removing else assistant.install()
