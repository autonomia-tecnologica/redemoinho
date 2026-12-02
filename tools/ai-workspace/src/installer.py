#!/usr/bin/env python3
"""Plain-text installer for ai-workspace, and its killswitch.

`install.sh` checks python3 and calls this assistant; `remove.sh` calls it with `--remove`.
The assistant is a step-by-step text mode: every step asks for explicit confirmation before
anything is written. Every path it touches is recorded in a manifest with a backup, and system
commands are only shown: the installer never runs an administrative command or installs packages.
The person runs what is shown with the elevation they use.

Stdlib only. All end-user text comes from i18n/pt-BR.json (`installer.*` keys).

Path overrides (also used by the tests): HOME, AT_WS_CONFIG, WS_STATE,
AT_HARNESS_SOURCE (disables the default harness search when set), AT_WS_INSTALL_STATE, SHELL,
AT_WS_PLATFORM (tests only: pretend to be another OS for the macOS hints) and
AT_WS_INSTALL_DIR / AT_WS_REPO_URL (install.sh).
"""
import copy
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import colors
import yaml_min
import paths
import lib
from i18n import t

ROOT = Path(__file__).resolve().parent.parent
HOME = Path(os.environ.get("HOME") or Path.home())

# Minimum versions checked by the dependency step. The launcher is POSIX/bash-3.2 safe, so the
# macOS system bash is enough; the code uses str.removeprefix (Python 3.9). The installer needs no
# terminal multiplexer: the session tool is external.
MIN_VERSIONS = {"python3": (3, 9), "bash": (3, 2)}
HOMEBREW_BOOTSTRAP = '/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"'
# Output pattern per probe; None means the tool has no version check here.
VERSION_PROBES = {
    "python3": (("-c", "import sys; print('%d.%d' % sys.version_info[:2])"), r"(\d+)\.(\d+)"),
    "bash": (("--version",), r"version\s+(\d+)\.(\d+)"),
}


def format_version(version):
    return ".".join(str(part) for part in version)


def command_version(argv, pattern):
    """Version tuple parsed from a command's output, or None when it cannot run or parse."""
    try:
        result = subprocess.run(list(argv), capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    match = re.search(pattern, (result.stdout or "") + (result.stderr or ""))
    if not match:
        return None
    return tuple(int(part) for part in match.groups())


def tool_version(name, path):
    probe = VERSION_PROBES.get(name)
    if probe is None:
        return None
    args, pattern = probe
    return command_version([path, *args], pattern)


def bash_candidates():
    """A usable bash from PATH first, then /bin/bash (never a hardcoded Homebrew path)."""
    seen = set()
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        if not directory:
            continue
        candidate = Path(directory) / "bash"
        if not candidate.is_file() or not os.access(candidate, os.X_OK):
            continue
        key = os.path.realpath(str(candidate))
        if key not in seen:
            seen.add(key)
            yield candidate
    fallback = Path("/bin/bash")
    if fallback.is_file() and os.access(fallback, os.X_OK):
        key = os.path.realpath(str(fallback))
        if key not in seen:
            yield fallback


def find_bash():
    """First bash in PATH (then /bin/bash) that runs and meets MIN_VERSIONS['bash']."""
    minimum = MIN_VERSIONS["bash"]
    older = None
    for candidate in bash_candidates():
        version = tool_version("bash", candidate)
        if version is None:
            continue
        if version >= minimum:
            return str(candidate)
        if older is None:
            older = str(candidate)
    return older or (shutil.which("bash") or "bash")


BASH = find_bash()
SOURCE_FILE = "source.json"
LEAN_HARNESS = next((folder / "HARNESS.md" for folder in (ROOT.parent.parent / "docs" / "harness", ROOT / "harness") if (folder / "HARNESS.md").is_file()), ROOT / "harness" / "HARNESS.md")
# Installed next to the harness text: the gate and the helpers it imports, from this repository.
POLICY_SOURCES = (
    ("security", "gate.py", "gate.py"),
    ("src", "paths.py", "paths.py"),
    ("src", "yaml_min.py", "yaml_min.py"),
    ("i18n", "pt-BR.json", "i18n/pt-BR.json"),
)
CLI_DIR = Path(".local", "bin")
REQUIRED = ("python3", "git", "claude")
OPTIONAL = ("gh", "nvim", "micro")
MANIFEST_VERSION = 1

# : the provider list is exactly these two, in this canonical order (the first one marked
# is the suggested default). `claude` runs the Claude Code harness; `opencode` runs the OpenCode
# one. The OpenCode profile declares no `config` and no `model`: the server reads the person's
# global OpenCode config, and the model/provider is chosen inside OpenCode.
PROVIDERS = ("claude", "opencode")
PROVIDER_PROFILES = {
    "claude": "claude",
    "opencode": {
        "harness": "opencode",
        "command": "opencode",
    },
}

# : names from the earlier catalog, migrated once in an existing config. A legacy name is
# touched only when its value is a profile of the OpenCode harness: the first one in this canonical
# order keeps its value under `opencode` (when that key is absent), the others are removed. A
# same-named profile of another harness is preserved.
OPENCODE_PROFILE = "opencode"
LEGACY_OPENCODE_NAMES = ("opencode-deepseek", "opencode-free", "opencode-claude",
                         "opencode-openrouter", "openrouter")
LEGACY_DEEPSEEK = "deepseek"
LEGACY_DEEPSEEK_TARGET = OPENCODE_PROFILE
LEGACY_DEEPSEEK_HOST = "deepseek.com"

# Package names per manager; only shown to the person, never executed by the assistant.
PACKAGE_NAMES = {
    "pacman": {"bash": "bash", "git": "git", "python3": "python", "gh": "github-cli", "nvim": "neovim", "micro": "micro"},
    "apt-get": {"bash": "bash", "git": "git", "python3": "python3", "gh": "gh", "nvim": "neovim", "micro": "micro"},
    "dnf": {"bash": "bash", "git": "git", "python3": "python3", "gh": "gh", "nvim": "neovim", "micro": "micro"},
    "zypper": {"bash": "bash", "git": "git", "python3": "python3", "gh": "gh", "nvim": "neovim", "micro": "micro"},
    # The Homebrew Python formula is `python`, not `python3`.
    "brew": {"bash": "bash", "git": "git", "python3": "python", "gh": "gh", "nvim": "neovim", "micro": "micro"},
}
CLAUDE_INSTALLER = "curl -fsSL https://claude.ai/install.sh | bash"

ZSH_COMPLETION = """#compdef workspace
# ai-workspace autocomplete (managed by install.sh)
_workspace_completion() {
  local -a commands
  commands=(
__COMMANDS__
  )
  _describe -t commands 'workspace' commands
}
if (( $+functions[compdef] )); then
  compdef _workspace_completion workspace
else
  autoload -Uz compinit && compinit -C
  compdef _workspace_completion workspace
fi
"""

BASH_COMPLETION = """# ai-workspace autocomplete (managed by install.sh)
_workspace_completion() {
  local cur
  cur="${COMP_WORDS[COMP_CWORD]}"
  if [ "$COMP_CWORD" -eq 1 ]; then
    COMPREPLY=( $(compgen -W "install install-hooks update doctor config worktree backlog env command migrate" -- "$cur") )
  fi
}
complete -F _workspace_completion workspace
"""

ZSH_BLOCK = """# >>> ai-workspace >>>
[ -f "$HOME/.local/share/ai-workspace/completions/workspace.zsh" ] && . "$HOME/.local/share/ai-workspace/completions/workspace.zsh"
# <<< ai-workspace >>>
"""

def completion_text(template):
    """Fill the completion template with the translated command descriptions."""
    names = ("install", "install-hooks", "update", "doctor", "config", "worktree",
             "backlog", "env", "command", "migrate")
    commands = "\n".join(
        f"    '{name}:{t('installer.completion.cmd.' + name.replace('-', '_'))}'" for name in names)
    return template.replace("__COMMANDS__", commands)


BASH_BLOCK = """# >>> ai-workspace >>>
[ -f "$HOME/.local/share/ai-workspace/completions/workspace.bash" ] && . "$HOME/.local/share/ai-workspace/completions/workspace.bash"
# <<< ai-workspace >>>
"""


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
    data = read_config_file(ROOT / "config" / "config.example.yaml")
    data.pop("profiles", None)
    return data


def is_opencode_profile(profile):
    """True for a profile of the OpenCode harness: the only values the legacy names are migrated from."""
    if not isinstance(profile, dict):
        return False
    harness = profile.get("harness")
    return isinstance(harness, str) and harness.strip() == "opencode"


def _is_deepseek_command_line(line):
    """True for the old Claude+DeepSeek command line (`claude ...deepseek...`)."""
    if not isinstance(line, str):
        return False
    text = line.strip().lower()
    if not re.match(r"^claude(?:\s|$)", text):
        return False
    return LEGACY_DEEPSEEK in text or LEGACY_DEEPSEEK_HOST in text


def is_legacy_claude_deepseek(profile):
    """True only for the old Claude+DeepSeek profile: the Claude harness pointed at DeepSeek.

    Recognizes both old shapes: the map with the DeepSeek base URL in `settings` and the command
    line (`claude ... --settings .../settings.deepseek.json`, or a DeepSeek base URL/class in the
    line). A `deepseek` profile of another harness is not touched."""
    if not isinstance(profile, dict):
        return _is_deepseek_command_line(profile)
    command = profile.get("command")
    if _is_deepseek_command_line(command):
        return True
    if command is not None:
        if not isinstance(command, str) or not re.match(r"^claude(?:\s|$)", command.strip()):
            return False
    settings = profile.get("settings")
    if not isinstance(settings, dict):
        return False
    env = settings.get("env")
    base_url = env.get("ANTHROPIC_BASE_URL") if isinstance(env, dict) else None
    if not isinstance(base_url, str):
        base_url = settings.get("base_url")
    return isinstance(base_url, str) and LEGACY_DEEPSEEK_HOST in base_url.lower()


def migrate_legacy_profiles(profiles, agent):
    """Apply the known legacy renames/removals to an existing config, in place.

    A legacy OpenCode name (`opencode-*`, or the old `openrouter`) folds into one `opencode`: the
    first one in the canonical order keeps its value under the canonical key when that key is
    absent, and every other legacy OpenCode profile is removed. A same-named profile of another
    harness is preserved, and an existing `opencode` is left as it is (it is already canonical).
    `deepseek` is removed only when it is the old Claude+DeepSeek profile; `opencode` is created for
    it when absent, so the `agent` that pointed there has a profile to open. Returns the applied
    old->new map and the matching `agent`."""
    applied = {}
    if not isinstance(profiles, dict):
        return applied, agent
    if OPENCODE_PROFILE not in profiles:
        for old in LEGACY_OPENCODE_NAMES:
            if is_opencode_profile(profiles.get(old)):
                profiles[OPENCODE_PROFILE] = profiles.pop(old)
                applied[old] = OPENCODE_PROFILE
                break
    for old in LEGACY_OPENCODE_NAMES:
        if is_opencode_profile(profiles.get(old)):
            del profiles[old]
            applied[old] = OPENCODE_PROFILE
    if LEGACY_DEEPSEEK in profiles and is_legacy_claude_deepseek(profiles[LEGACY_DEEPSEEK]):
        del profiles[LEGACY_DEEPSEEK]
        applied[LEGACY_DEEPSEEK] = LEGACY_DEEPSEEK_TARGET
        if OPENCODE_PROFILE not in profiles:
            profiles[OPENCODE_PROFILE] = copy.deepcopy(PROVIDER_PROFILES[OPENCODE_PROFILE])
    if isinstance(agent, str) and agent in applied:
        agent = applied[agent]
    return applied, agent


def state_dir():
    override = os.environ.get("AT_WS_INSTALL_STATE")
    if override:
        return Path(override).expanduser()
    return paths.state_dir() / "installer"


def generated_settings_dir():
    """The workspace-generated per-profile settings: WS_STATE/settings, exactly as lib.py uses."""
    return paths.settings_dir()


def completion_dir():
    return layout_root() / "completions"


def layout_root():
    """Root of the installed layout: the rule lives in `paths.layout_root()`."""
    return paths.layout_root()


def harness_candidates():
    override = os.environ.get("AT_HARNESS_SOURCE")
    if override:
        return [Path(override).expanduser()]
    return [ROOT.parent.parent / "docs" / "harness", ROOT / "harness"]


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


def file_for_edit(path):
    """A real file to append to. A symlink is followed only when the target is inside HOME."""
    path = Path(path)
    if path.is_symlink():
        resolved = path.resolve()
        return resolved if within(resolved, HOME) else None
    return path


def is_root():
    return os.geteuid() == 0


def package_manager():
    for name in ("pacman", "apt-get", "dnf", "zypper", "brew"):
        if shutil.which(name):
            return name
    return None


def platform_name():
    """sys.platform, overridable with AT_WS_PLATFORM (tests only) to exercise the macOS hints."""
    return os.environ.get("AT_WS_PLATFORM") or sys.platform


def install_command(name, manager):
    """Command shown to the person. Never executed by the assistant."""
    if name == "claude":
        return CLAUDE_INSTALLER
    if manager is None:
        return None
    package = PACKAGE_NAMES.get(manager, {}).get(name, name)
    if manager == "brew":
        return f"brew install {package}"
    flags = "-S --needed" if manager == "pacman" else "install -y"
    return f"{manager} {flags} {package}"


# --- text UI -----------------------------------------------------------------------------------

class UI:
    def __init__(self, stdin=None, stdout=None, stderr=None):
        self.inp = stdin or sys.stdin
        self.out = stdout or sys.stdout
        self.err = stderr or sys.stderr
        self.color = bool(getattr(self.out, "isatty", lambda: False)()) and not os.environ.get("NO_COLOR")

    def _style(self, text, code):
        return f"{code}{text}{colors.R}" if self.color else text

    def line(self, text=""):
        self.out.write(text + "\n")
        self.out.flush()

    def section(self, text):
        self.line()
        self.line(self._style(f"=== {text} ===", colors.B + colors.BLUE))

    def ok(self, text):
        self.line(self._style(t("installer.status.ok"), colors.GREEN) + text)

    def warn(self, text):
        self.line(self._style(t("installer.status.warn"), colors.YELLOW) + text)

    def error(self, text):
        self.err.write(self._style(t("installer.status.error"), colors.RED) + text + "\n")
        self.err.flush()

    def _answer(self):
        """One line from stdin; EOF aborts the step (nothing is done without an answer)."""
        self.out.flush()
        answer = self.inp.readline()
        if answer == "":
            self.line(t("installer.abort.no_answer"))
            raise Aborted()
        return answer.strip()

    def confirm(self, key, **kw):
        """Explicit confirmation; EOF and any answer not listed as yes abort the step."""
        self.out.write(t(key, **kw) + t("installer.answer.hint"))
        if self._answer().lower() not in t("installer.answer.yes").split():
            self.line(t("installer.abort.declined"))
            raise Aborted()

    def yes_no(self, key, **kw):
        """A yes/no choice where "no" is a valid answer, not an abort ( management)."""
        self.out.write(t(key, **kw) + t("installer.answer.hint"))
        return self._answer().lower() in t("installer.answer.yes").split()

    def providers(self, key):
        """Mark provider names from PROVIDERS, by number or exact name; empty means none.

        The answer is returned in canonical order, so the first marked profile is stable."""
        options = "\n".join(f"  {index}. {name}" for index, name in enumerate(PROVIDERS, 1))
        self.out.write(t(key, options=options) + t("installer.answer.text_hint"))
        chosen = set()
        for token in re.split(r"[\s,]+", self._answer().lower()):
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(PROVIDERS):
                chosen.add(PROVIDERS[int(token) - 1])
            elif token in PROVIDERS:
                chosen.add(token)
            else:
                self.error(t("installer.providers.invalid", option=token, count=len(PROVIDERS)))
                raise Aborted()
        return [name for name in PROVIDERS if name in chosen]

    def default_profile(self, key, names):
        """Choose the default profile among the marked ones; an empty answer keeps the first."""
        options = "\n".join(f"  {index}. {name}" for index, name in enumerate(names, 1))
        self.out.write(t(key, options=options, default=names[0]) + t("installer.answer.text_hint"))
        answer = self._answer()
        if not answer:
            return names[0]
        token = answer.split()[0].lower()
        if token.isdigit() and 1 <= int(token) <= len(names):
            return names[int(token) - 1]
        if token in names:
            return token
        self.error(t("installer.default.invalid", option=token, count=len(names)))
        raise Aborted()


# --- manifest and backup -----------------------------------------------------------------------

class Manifest:
    """What install touched, in the order it was touched, with a backup of the previous state."""

    def __init__(self, directory, entries=None, state_dirs=None):
        self.directory = Path(directory)
        self.path = self.directory / "manifest.json"
        self.backup_dir = self.directory / "backup"
        self.entries = entries or []
        self.state_dirs_created = state_dirs or []
        self._by_path = {entry["path"]: entry for entry in self.entries}

    @classmethod
    def create(cls, directory):
        directory = Path(directory)
        if (directory / "manifest.json").exists():
            existing = cls.load(directory)
            if existing is None:
                raise ManifestError(str(directory / "manifest.json"))
            return existing
        created, probe = [], directory
        while not probe.exists():
            created.append(str(probe))
            if probe.parent == probe:
                break
            probe = probe.parent
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "backup").mkdir(exist_ok=True)
        manifest = cls(directory, state_dirs=created)
        manifest.save()
        return manifest

    @classmethod
    def load(cls, directory):
        path = Path(directory) / "manifest.json"
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ManifestError(str(error))
        if not isinstance(data, dict) or data.get("version") != MANIFEST_VERSION:
            raise ManifestError("unsupported manifest")
        entries = data.get("entries")
        if not isinstance(entries, list):
            raise ManifestError("invalid entries")
        return cls(directory, entries, data.get("state_dirs_created") or [])

    def save(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        data = {"version": MANIFEST_VERSION, "entries": self.entries,
                "state_dirs_created": self.state_dirs_created}
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, self.path)

    def _next_backup(self):
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        index = 0
        while (self.backup_dir / str(index)).exists():
            index += 1
        return self.backup_dir / str(index)

    def record(self, path, tree=False):
        """Record the state before the first touch of this path; later touches keep the original."""
        key = str(Path(path))
        if key in self._by_path:
            return
        entry = {"path": key}
        target = Path(path)
        if target.is_symlink():
            entry.update(kind="symlink", target=os.readlink(target))
        elif target.is_dir():
            backup = self._next_backup()
            shutil.copytree(target, backup, symlinks=True)
            entry.update(kind="dir", backup=str(backup))
        elif target.exists():
            backup = self._next_backup()
            shutil.copy2(target, backup)
            entry.update(kind="file", backup=str(backup))
        else:
            entry["kind"] = "absent_tree" if tree else "absent"
        self.entries.append(entry)
        self._by_path[key] = entry
        self.save()

    def drop(self, path):
        key = str(Path(path))
        entry = self._by_path.pop(key, None)
        if entry is None:
            return
        self.entries.remove(entry)
        self.save()

    def cleanup(self):
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass
        shutil.rmtree(self.backup_dir, ignore_errors=True)
        for directory in self.state_dirs_created:      # deepest first
            try:
                Path(directory).rmdir()
            except OSError:
                pass
        try:
            self.directory.rmdir()
        except OSError:
            pass


def restore_clone(path, url):
    path = Path(path)
    if not url:
        raise Skip("clone_url")
    if path.is_symlink() or not path.exists():
        return
    if not path.is_dir():
        raise Skip("not_empty")
    git = shutil.which("git")
    if not git:
        raise Skip("clone_dirty")
    origin = subprocess.run([git, "-C", str(path), "remote", "get-url", "origin"],
                            capture_output=True, text=True)
    if origin.returncode != 0 or url not in origin.stdout:
        raise Skip("clone_url")
    status = subprocess.run([git, "-C", str(path), "status", "--porcelain"],
                            capture_output=True, text=True)
    if status.returncode != 0 or status.stdout.strip():
        raise Skip("clone_dirty")
    shutil.rmtree(path)


def restore_entry(entry):
    path = Path(entry["path"])
    kind = entry["kind"]
    if kind == "symlink":
        if path.is_dir() and not path.is_symlink():
            raise Skip("not_empty")
        remove_path(path)
        os.symlink(entry["target"], path)
    elif kind == "file":
        if path.is_dir() and not path.is_symlink():
            raise Skip("not_empty")
        remove_path(path)
        shutil.copy2(entry["backup"], path)
    elif kind == "dir":
        remove_path(path)
        shutil.copytree(entry["backup"], path, symlinks=True)
    elif kind == "absent":
        if path.is_dir() and not path.is_symlink():
            try:
                path.rmdir()
            except OSError:
                raise Skip("not_empty")
        elif path.is_symlink() or path.exists():
            path.unlink()
    elif kind == "absent_tree":
        if path.is_symlink() or path.exists():
            remove_path(path)
    elif kind == "clone":
        restore_clone(path, entry.get("url"))
    else:
        raise ValueError(f"unknown manifest kind: {kind}")


def entry_allowed(entry):
    """Only restore inside HOME or the configured config path; the manifest is not an order."""
    path = os.path.abspath(entry["path"])
    config = os.path.abspath(str(config_path()))
    if within(path, HOME) or path == config:
        return True
    # A parent directory created only for an AT_WS_CONFIG outside HOME: restore is rmdir, never recursive.
    return entry["kind"] == "absent" and within(config, path)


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
            self.manifest = Manifest.create(state_dir())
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
        remove_path(path)
        path.write_text(content, encoding="utf-8")
        os.chmod(path, mode)

    def append_block(self, path, block, marker=">>> ai-workspace >>>"):
        path = Path(path)
        self.ensure_dir(path.parent)
        existing = path.read_text(encoding="utf-8") if path.exists() else ""
        if marker in existing:
            return
        self.manifest_for().record(path)
        prefix = "" if not existing or existing.endswith("\n") else "\n"
        path.write_text(existing + prefix + block + "\n", encoding="utf-8")

    def install(self):
        if is_root():
            self.ui.error(t("installer.root.refused"))
            return 1
        self.ui.section(t("installer.title"))
        self.ui.line(t("installer.install.intro", bin=display(HOME / CLI_DIR / "workspace"),
                       harness=display(layout_root() / "harness")))
        try:
            self.ui.confirm("installer.install.confirm")
            self.prepare_layout()
            self.dependencies()
            self.install_cli()
            self.install_completion()
            self.install_config()
            self.install_harness()
            self.install_hooks()
        except Aborted:
            if self.manifest is not None and self.manifest.entries:
                self.ui.line(t("installer.abort.partial"))
            return 1
        except (ManifestError, OSError) as error:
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
                           path=display(paths.state_dir())))

    def dependency_status(self):
        """(found labels, unmet (name, label) pairs) with the version probes the tests fake."""
        found, unmet = [], []
        for name in REQUIRED:
            path = shutil.which(name)
            if not path:
                unmet.append((name, name))
                continue
            version = tool_version(name, path)
            minimum = MIN_VERSIONS.get(name)
            if minimum and version and version < minimum:
                # Language-neutral label; the surrounding text comes from i18n.
                unmet.append((name, f"{name} {format_version(version)} < {format_version(minimum)}"))
            else:
                found.append(f"{name} {format_version(version)}" if version else name)
        bash_version = tool_version("bash", BASH)
        minimum = MIN_VERSIONS["bash"]
        if bash_version and bash_version < minimum:
            unmet.append(("bash", f"bash {format_version(bash_version)} < {format_version(minimum)}"))
        else:
            found.append(f"bash {format_version(bash_version)}" if bash_version else f"bash ({BASH})")
        return found, unmet

    def dependencies(self):
        self.ui.section(t("installer.deps.title"))
        found, unmet = self.dependency_status()
        self.dependency_warnings = [label for _name, label in unmet]
        optional_missing = [name for name in OPTIONAL if not shutil.which(name)]
        if found:
            self.ui.line(t("installer.deps.found", names=", ".join(found)))
        manager = package_manager()
        if unmet:
            self.ui.warn(t("installer.deps.missing_required",
                           names=", ".join(label for _name, label in unmet)))
            # A fresh Mac has no package manager: show Homebrew first, never an elevated command.
            if platform_name() == "darwin" and manager is None:
                self.ui.line(t("installer.deps.command", name="Homebrew",
                               command=HOMEBREW_BOOTSTRAP))
                self.ui.line(t("installer.deps.command", name="bash python",
                               command="brew install bash python"))
            for name, _label in unmet:
                command = install_command(name, manager)
                if command:
                    self.ui.line(t("installer.deps.command", name=name, command=command))
                else:
                    self.ui.line(t("installer.deps.unknown_manager", name=name))
            self.ui.line(t("installer.deps.no_privilege"))
            self.ui.confirm("installer.deps.confirm")
        if optional_missing:
            self.ui.line(t("installer.deps.optional", names=", ".join(optional_missing)))
            for name in optional_missing:
                command = install_command(name, manager)
                if command:
                    self.ui.line(t("installer.deps.optional_command", name=name, command=command))

    def install_cli(self):
        self.ui.section(t("installer.cli.title"))
        link = HOME / CLI_DIR / "workspace"
        target = ROOT / "bin" / "workspace"
        self.ui.line(t("installer.cli.plan", link=display(link), target=str(target)))
        self.ui.confirm("installer.cli.confirm")
        self.ensure_dir(link.parent)
        self.manifest_for().record(link)
        if link.is_dir() and not link.is_symlink():
            self.ui.error(t("installer.error", error=f"{display(link)} is a directory"))
            raise Aborted()
        remove_path(link)
        os.symlink(str(target), str(link))
        self.ui.ok(t("installer.cli.ok", link=display(link), target=str(target)))
        if str(link.parent) not in os.environ.get("PATH", "").split(os.pathsep):
            self.ui.warn(t("installer.cli.path_warning", dir=display(link.parent)))

    def install_completion(self):
        self.ui.section(t("installer.completion.title"))
        target_dir = completion_dir()
        files = {
            "zsh": (target_dir / "workspace.zsh", ZSH_COMPLETION, ".zshrc", ZSH_BLOCK),
            "bash": (target_dir / "workspace.bash", BASH_COMPLETION, ".bashrc", BASH_BLOCK),
        }
        shell = Path(os.environ.get("SHELL", "")).name
        if shell in files:
            installed, _content, rc_name, _block = files[shell]
            self.ui.line(t("installer.completion.plan", shell=shell,
                           file=display(installed), rc=display(HOME / rc_name)))
        else:
            self.ui.line(t("installer.completion.plan_unsupported", shell=shell or "?",
                           dir=display(target_dir)))
        self.ui.confirm("installer.completion.confirm")
        for installed, content, _rc, _block in files.values():
            if content is ZSH_COMPLETION:
                content = completion_text(content)
            self.write(installed, content)
        if shell in files:
            installed, _content, rc_name, block = files[shell]
            rc = HOME / rc_name
            target = file_for_edit(rc)
            if target is None:
                self.ui.warn(t("installer.completion.symlink_outside", file=display(rc)))
            else:
                self.append_block(target, block)
                self.ui.ok(t("installer.completion.ok", shell=shell,
                             file=display(installed), rc=display(rc)))
        else:
            self.ui.warn(t("installer.completion.unsupported", shell=shell or "?",
                           dir=display(target_dir)))

    def install_config(self):
        """Ask the /107 questions and seed/update only what was chosen.

        Before writing anything: whether the workspace manages the agent options (`manage`), which
        providers to include, and which marked profile is the default. An existing config keeps
        every other key and every profile it already had; the known legacy names are migrated and
        the marked profiles are added or updated. The install never seeds the whole example, so
        unmarked providers are not written."""
        self.ui.section(t("installer.config.title"))
        path = config_path()
        legacy = legacy_config_path()
        existing = path.exists() or path.is_symlink()
        if not existing and (legacy.exists() or legacy.is_symlink()):
            self.ui.warn(t("installer.config.legacy", legacy=display(legacy), config=display(path)))
            return
        self.manage = self.ui.yes_no("installer.manage.question")
        self.harness_managed = self.ui.yes_no("installer.harness_managed.question")
        selected = self.ui.providers("installer.providers.question")
        default = (self.ui.default_profile("installer.default.question", selected)
                   if selected else None)
        if existing:
            try:
                data = read_config_file(path)
            except (OSError, ValueError) as error:
                self.ui.error(t("installer.config.read_failed", path=display(path), error=str(error)))
                raise Aborted()
            self.ui.line(t("installer.config.exists", path=display(path)))
        else:
            self.ui.line(t("installer.config.plan", path=display(path)))
            data = example_config()
        profiles = data.get("profiles")
        if not isinstance(profiles, dict):
            profiles = {}
        _applied, agent = migrate_legacy_profiles(profiles, data.get("agent"))
        for name in selected:
            profiles[name] = copy.deepcopy(PROVIDER_PROFILES[name])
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
        self.ui.line(t("installer.config.update_plan", path=display(path), manage=manage_text,
                       agent=agent, profiles=selected_text))
        self.ui.confirm("installer.config.update_confirm" if existing else "installer.config.confirm")
        text = yaml_min.dumps(data)
        if yaml_min.loads(text) != data:
            raise OSError(t("installer.config.roundtrip", path=display(path)))
        self.ensure_dir(path.parent)
        self.write(path, text)
        self.ui.ok(t("installer.config.updated" if existing else "installer.config.created",
                     path=display(path)))

    def install_harness(self):
        if not self.harness_managed:
            self.ui.line(t("installer.harness_managed.skipped"))
            return
        self.ui.section(t("installer.harness.title"))
        source = harness_source()
        if source is None:
            candidate = harness_candidates()[0]
            self.ui.error(t("installer.harness.missing", path=display(candidate)))
            raise Aborted()
        self.ui.line(t("installer.harness.source", path=display(source)))
        files = harness_files(source) + [f"security/{name}" for name in security_files(source)]
        self.ui.line(t("installer.harness.files", files=", ".join(files)))
        lean = LEAN_HARNESS
        entry = lean if lean.is_file() else source / "HARNESS.md"
        if not entry.is_file():
            entry = source / "CLAUDE.md"
        if entry.is_file():
            text = entry.read_text(encoding="utf-8", errors="replace")
            lines = text.splitlines()
            if len(lines) > 60:
                text = "\n".join(lines[:60]) + "\n…"
            self.ui.line(t("installer.harness.content", file=entry.name, text=text))
        self.ui.confirm("installer.harness.confirm_want")
        self.ui.confirm("installer.harness.confirm_agree")
        target = layout_root() / "harness"
        security = layout_root() / "security"
        self.ensure_dir(target.parent)
        self.manifest_for().record(target, tree=True)
        self.manifest_for().record(security, tree=True)
        try:
            warning = copy_harness(source, target)
        except OSError as error:
            self.ui.error(t("installer.harness.copy_failed", error=str(error)))
            raise Aborted()
        if warning:
            self.ui.warn(t("installer.harness.render_failed",
                           path=display(security / "settings.json"), error=warning))
        self.ui.ok(t("installer.harness.installed", path=display(target)))
        self.ui.ok(t("installer.security.installed", path=display(security)))
        if not self.manage:
            self.install_harness_shim()

    def install_harness_shim(self):
        """Without the SessionStart hook, ~/.claude/CLAUDE.md imports the installed HARNESS.md (`@path`,
        one line). Shared with `reload` (apply_shim): the manifest records the file only when it writes."""
        path = shim_path()

        def record(target):
            self.ensure_dir(target.parent)
            self.manifest_for().record(target)

        try:
            apply_shim(on_write=record)
        except ShimError as error:
            self.ui.warn(shim_broken_text(error))
            return
        self.ui.ok(t("installer.harness.shim_ok", path=display(path)))

    def install_hooks(self):
        """Register the gate hooks in the person's Claude Code settings.

        The whole file (and the backup the install creates) is recorded before the call: removal
        restores both verbatim, never editing third-party hooks selectively.
        """
        self.ui.section(t("installer.hooks.title"))
        if not self.manage:
            self.ui.line(t("installer.hooks.skipped"))
            return
        claude = HOME / ".claude"
        settings = claude / "settings.json"
        backup = claude / "settings.json.bak-workspace"
        self.ui.line(t("installer.hooks.plan", settings=display(settings), backup=display(backup)))
        self.ui.confirm("installer.hooks.confirm")
        self.ensure_dir(claude)
        self.manifest_for().record(settings)
        self.manifest_for().record(backup)
        try:
            result = install_claude_hooks(settings)
        except (OSError, ValueError) as error:
            self.ui.error(t("installer.hooks.failed", code=1, output=str(error)))
            raise Aborted()
        self.ui.line(hooks_summary_text(result))
        self.ui.ok(t("installer.hooks.done", path=display(settings)))

    def finish(self):
        warnings = list(self.dependency_warnings)
        for name in REQUIRED:
            if not shutil.which(name) and name not in warnings:
                warnings.append(name)
        if warnings:
            self.ui.warn(t("installer.done.missing", names=", ".join(warnings)))
        self.ui.section(t("installer.done.title"))
        self.ui.line(t("installer.done.next") if self.manage else t("installer.done.next_unmanaged"))

    def remove(self):
        if is_root():
            self.ui.error(t("installer.root.refused"))
            return 1
        self.ui.section(t("installer.remove.title"))
        try:
            manifest = Manifest.load(state_dir())
        except ManifestError as error:
            self.ui.error(t("installer.error", error=str(error)))
            return 1
        settings = generated_settings_dir()
        has_settings = settings.exists() or settings.is_symlink()
        if manifest is None or not manifest.entries:
            if not has_settings:
                self.ui.line(t("installer.remove.nothing"))
                if manifest is not None:
                    manifest.cleanup()
                elif state_dir().exists():
                    try:
                        state_dir().rmdir()
                    except OSError:
                        pass
                return 0
            self.ui.line(t("installer.remove.settings_only", path=display(settings)))
            try:
                self.ui.confirm("installer.remove.confirm")
            except Aborted:
                return 1
            code = self.remove_generated_settings(settings)
            if code == 0 and manifest is not None:
                manifest.cleanup()
            return code
        self.ui.line(t("installer.remove.intro"))
        for entry in manifest.entries:
            self.ui.line(t("installer.remove.item", path=display(entry["path"]),
                           kind=t("installer.remove.kind." + entry["kind"])))
        if has_settings:
            self.ui.line(t("installer.remove.item", path=display(settings),
                           kind=t("installer.remove.kind.settings")))
        try:
            self.ui.confirm("installer.remove.confirm")
        except Aborted:
            return 1
        failed = False
        for entry in reversed(manifest.entries):
            if not entry_allowed(entry):
                self.ui.warn(t("installer.remove.entry_skipped", path=display(entry["path"]),
                               reason=t("installer.remove.reason.outside")))
                failed = True
                continue
            try:
                restore_entry(entry)
            except Skip as error:
                self.ui.warn(t("installer.remove.entry_skipped", path=display(entry["path"]),
                               reason=t("installer.remove.reason." + error.reason)))
                continue
            except Exception as error:                     # noqa: BLE001 - report and keep the manifest
                failed = True
                self.ui.error(t("installer.remove.error", path=display(entry["path"]),
                                error=str(error)))
                continue
            self.ui.ok(t("installer.remove.entry_ok", path=display(entry["path"])))
        if has_settings:
            try:
                remove_path(settings)
                self.ui.ok(t("installer.remove.entry_ok", path=display(settings)))
            except Exception as error:                     # noqa: BLE001 - report and keep the manifest
                failed = True
                self.ui.error(t("installer.remove.error", path=display(settings),
                                error=str(error)))
        if failed:
            self.ui.error(t("installer.remove.partial"))
            return 1
        manifest.cleanup()
        self.ui.ok(t("installer.remove.done"))
        return 0

    def remove_generated_settings(self, path):
        try:
            remove_path(path)
        except Exception as error:                         # noqa: BLE001 - report and keep state
            self.ui.error(t("installer.remove.error", path=display(path), error=str(error)))
            return 1
        self.ui.ok(t("installer.remove.entry_ok", path=display(path)))
        self.ui.ok(t("installer.remove.settings_done"))
        return 0


def install_policy_files(target):
    """Copy the gate and its helpers (paths, yaml_min, i18n) into an installed `security/`.

    Overwrites in place, so running it again leaves byte-identical files (idempotent). Returns the
    names that were actually present in this checkout, in declaration order.
    """
    target = Path(target)
    installed = []
    for folder, name, destination in POLICY_SOURCES:
        source = ROOT / folder / name
        if not source.is_file():
            continue
        target.mkdir(parents=True, exist_ok=True)
        (target / destination).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target / destination)
        installed.append(destination)
    return installed


def sha256_file(path):
    """sha256 of a file, or None when it does not exist (the record keeps it explicit)."""
    path = Path(path)
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_commit(path):
    """HEAD of the git worktree containing path, or None when the source is not a git repo."""
    git = shutil.which("git")
    if not git:
        return None
    try:
        result = subprocess.run([git, "-C", str(path), "rev-parse", "HEAD"],
                                capture_output=True, text=True)
    except OSError:
        return None
    return (result.stdout.strip() or None) if result.returncode == 0 else None


def source_record(source, target):
    """The lateral source.json: canonical source, its commit and both HARNESS.md hashes."""
    return {
        "source": str(Path(source).resolve()),
        "commit": git_commit(source),
        "source_sha256": sha256_file(Path(source) / "HARNESS.md"),
        "installed_sha256": sha256_file(Path(target) / "HARNESS.md"),
    }


def harness_files(source):
    """Text files of the canonical harness: only rule and declaration, never the mechanism."""
    source = Path(source)
    names = [name for name in ("HARNESS.md", "CLAUDE.md", "enforced.yaml", "ORIGEM.md", "pendencia.py")
             if (source / name).is_file()]
    rules = source / "regras"
    if rules.is_dir():
        names.extend(f"regras/{path.name}" for path in sorted(rules.glob("*.md"))
                     if path.is_file())
    return list(dict.fromkeys(names))


def security_files(source=None):
    """Mechanism artifacts copied into the installed `security/`, plus the rendered settings.json.

    `source` is accepted for symmetry with `harness_files`; the mechanism comes from this checkout,
    not from the canonical text source.
    """
    names = [destination for folder, name, destination in POLICY_SOURCES
             if (ROOT / folder / name).is_file()]
    names.append("settings.json")
    return list(dict.fromkeys(names))


# Claude shim: one import line between two markers the installation owns. Text outside the markers is
# the person's and is never rewritten; the block itself is replaced in place, so a second run is a no-op.
# The old layout's markers are still recognized and upgraded in place.
SHIM_START = ">>> ai-workspace harness >>>"
SHIM_END = "<<< ai-workspace harness <<<"
LEGACY_SHIM_START = ">>> ai-tmux-workspace harness >>>"  # legacy marker, upgraded in place
LEGACY_SHIM_END = "<<< ai-tmux-workspace harness <<<"  # legacy marker, upgraded in place


class ShimError(ValueError):
    """The managed block is damaged (repeated or unpaired markers): the file is left untouched."""


def shim_block(import_line):
    return "\n".join((SHIM_START, import_line, SHIM_END))


def merge_shim(existing, block):
    """`existing` with the managed block set to `block`: replaced where the block is, appended when
    there is none. Every byte outside the markers is kept as it was. A block written by the old
    layout is upgraded in place to the new markers."""
    new_present = SHIM_START in existing or SHIM_END in existing
    legacy_present = LEGACY_SHIM_START in existing or LEGACY_SHIM_END in existing
    if new_present and legacy_present:
        raise ShimError("markers repeated or unpaired")
    if not new_present and not legacy_present:
        prefix = "" if not existing or existing.endswith("\n") else "\n"
        return existing + prefix + block + "\n"
    start_marker, end_marker = ((SHIM_START, SHIM_END) if new_present
                                else (LEGACY_SHIM_START, LEGACY_SHIM_END))
    if existing.count(start_marker) != 1 or existing.count(end_marker) != 1:
        raise ShimError("markers repeated or unpaired")
    start = existing.index(start_marker)
    end = existing.index(end_marker)
    if end < start:
        raise ShimError("end marker before start marker")
    line_start = existing.rfind("\n", 0, start) + 1
    line_end = existing.find("\n", end)
    if line_end == -1:
        line_end = len(existing)
    return existing[:line_start] + block + existing[line_end:]


def shim_path():
    return HOME / ".claude" / "CLAUDE.md"


def shim_import_line():
    return "@" + display(layout_root() / "harness" / "HARNESS.md")


def shim_broken_text(error):
    return t("installer.harness.shim_broken", path=display(shim_path()), error=str(error))


# --- Claude Code gate hooks ---------------------------------------------------------------------
# One owner: `workspace install-hooks`, the installer step and `workspace config update` all call
# `install_claude_hooks`. Only the gate is registered (no state hook, no status line).

def claude_settings_path():
    return HOME / ".claude" / "settings.json"


# The old layout registered hooks and a statusLine from `src/hook.py` and `src/statusline.py`. Those
# files are gone; a settings entry that still points there makes Claude Code fail on every event.
LEGACY_TREE = "ai-tmux-workspace"


def _command_paths(command):
    """Absolute paths a hook command refers to, with variables and `~` expanded."""
    try:
        tokens = shlex.split(str(command or ""))
    except ValueError:
        tokens = str(command or "").split()
    paths = []
    for token in tokens:
        if token.startswith("-") or "://" in token:
            continue
        expanded = os.path.expandvars(os.path.expanduser(token))
        if "$" in expanded or not os.path.isabs(expanded):
            continue
        paths.append(expanded)
    return paths


def _stale_command(command):
    """True when the command points into the old tree or at a script that no longer exists."""
    text = str(command or "")
    if LEGACY_TREE in text:
        return True
    paths = _command_paths(text)
    return bool(paths) and not Path(paths[0]).exists()


def _stale_hook(hook):
    return (isinstance(hook, dict) and isinstance(hook.get("command"), str)
            and _stale_command(hook["command"]))


def _prune_stale_hooks(hooks):
    """Drop hooks (and groups left empty) whose command points at a missing script, in place.

    Returns the event names that changed. Hooks the person added and that still work are kept."""
    changed = set()
    for event in list(hooks):
        groups = hooks[event]
        if not isinstance(groups, list):
            continue
        kept_groups = []
        for group in groups:
            if not isinstance(group, dict):
                kept_groups.append(group)
                continue
            entries = group.get("hooks")
            if not isinstance(entries, list):
                kept_groups.append(group)
                continue
            kept = [hook for hook in entries if not _stale_hook(hook)]
            if len(kept) == len(entries):
                kept_groups.append(group)
                continue
            changed.add(event)
            if kept:
                replacement = copy.deepcopy(group)
                replacement["hooks"] = kept
                kept_groups.append(replacement)
        if event in changed:
            if kept_groups:
                hooks[event] = kept_groups
            else:
                del hooks[event]
    return changed


def _stale_status_line(config):
    """True when `statusLine` points at a script that no longer exists (and must be removed)."""
    status = config.get("statusLine")
    return (isinstance(status, dict) and isinstance(status.get("command"), str)
            and _stale_command(status["command"]))


def _merge_global_policy(config, base):
    """Bring the gate's `permissions.deny` and `sandbox` into the person's global settings, in place.

    Deny is a union (nothing the person has is removed). `sandbox` booleans are set to the gate's
    value; its lists are unions. True when `config` changed."""
    before = json.dumps(config, sort_keys=True)
    deny = (base.get("permissions") or {}).get("deny")
    if isinstance(deny, list) and deny:
        permissions = config.get("permissions")
        if not isinstance(permissions, dict):
            permissions = config["permissions"] = {}
        current = permissions.get("deny")
        current = current if isinstance(current, list) else []
        permissions["deny"] = current + [entry for entry in deny if entry not in current]
    sandbox = base.get("sandbox")
    if isinstance(sandbox, dict):
        target = config.get("sandbox")
        if not isinstance(target, dict):
            target = config["sandbox"] = {}
        _merge_sandbox(target, sandbox)
    return json.dumps(config, sort_keys=True) != before


def _merge_sandbox(target, source):
    for key, value in source.items():
        if isinstance(value, dict):
            inner = target.get(key)
            if not isinstance(inner, dict):
                inner = target[key] = {}
            _merge_sandbox(inner, value)
        elif isinstance(value, list):
            current = target.get(key)
            current = current if isinstance(current, list) else []
            target[key] = current + [entry for entry in value if entry not in current]
        else:
            target[key] = value


def install_claude_hooks(settings_path=None):
    """Register the gate hooks in the person's Claude Code settings.

    Before adding, stale entries are removed: hooks whose command points into the old
    `ai-tmux-workspace` tree or at a script that no longer exists, and a `statusLine` in the same
    situation. Valid third-party hooks and statusLine are preserved. Returns
    {"changed": [events], "path": str, "backup": str|None}. The file is written atomically and the
    previous content is kept as `settings.json.bak-workspace`. Raises ValueError for an invalid JSON,
    and OSError when the file cannot be read or written."""
    path = Path(settings_path) if settings_path is not None else claude_settings_path()
    raw = path.read_text(encoding="utf-8") if path.exists() else ""
    if raw.strip():
        try:
            config = json.loads(raw)
        except json.JSONDecodeError as error:
            raise ValueError(t("workspace.hooks.invalid_json", error=error))
    else:
        config = {}
    if not isinstance(config, dict):
        raise ValueError(t("workspace.hooks.not_object"))
    hooks = config.get("hooks")
    changed = _prune_stale_hooks(hooks) if isinstance(hooks, dict) else set()
    if not isinstance(hooks, dict):
        hooks = config["hooks"] = {}
    if _stale_status_line(config):
        del config["statusLine"]
        changed.add("statusLine")
    base = lib.security_base_settings()
    if _merge_global_policy(config, base):
        changed.add("permissions/sandbox")
    gate = base.get("hooks")
    for event, groups in (gate.items() if isinstance(gate, dict) else ()):
        if not isinstance(groups, list):
            continue
        target = hooks.setdefault(event, [])
        if not isinstance(target, list):
            target = hooks[event] = []
        installed = {str(hook.get("command") or "")
                     for group in target if isinstance(group, dict)
                     for hook in (group.get("hooks") or []) if isinstance(hook, dict)}
        for group in groups:
            commands = [str(hook.get("command") or "") for hook in (group.get("hooks") or [])
                        if isinstance(hook, dict)] if isinstance(group, dict) else []
            if commands and any(command in installed for command in commands):
                continue
            target.append(copy.deepcopy(group))
            changed.add(event)
    backup = None
    if changed:
        if path.exists():
            backup = path.with_name(path.name + ".bak-workspace")
            shutil.copy(path, backup)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp-workspace")
        tmp.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if path.exists():
            shutil.copymode(path, tmp)
        os.replace(tmp, path)
    return {"changed": sorted(changed), "path": str(path), "backup": str(backup) if backup else None}


def hooks_summary_text(result):
    changed = result.get("changed") or []
    if not changed:
        return t("cli.hooks.unchanged", path=result.get("path", ""))
    rest = ""
    if result.get("backup"):
        rest += t("cli.hooks.backup", path=result["backup"])
    return t("cli.hooks.registered", events=len(changed), path=result.get("path", ""), rest=rest)


def apply_shim(on_write=None):
    """Creates or updates the managed shim block in ~/.claude/CLAUDE.md. Returns True when the file
    was written, False when it already had the block. Raises ShimError (and writes nothing) when the
    block is damaged. `on_write(path)` runs right before a write (install records it in the manifest).
    Used by `install` and by `reload` (`lib.py shim-refresh`), so both leave the same bytes."""
    path = shim_path()
    block = shim_block(shim_import_line())
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    merged = merge_shim(existing, block)
    if merged == existing:
        return False
    if on_write is not None:
        on_write(path)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(merged, encoding="utf-8")
    return True


def copy_harness(source, target):
    """Replace `target` with a copy of the canonical harness `source`, as the install does: the text
    (`HARNESS.md`, `enforced.yaml`, `regras/`, `source.json`) in `target`, and the mechanism (gate,
    policy files and the rendered `settings.json`) in `target.parent/"security"`. Returns the render
    error text when settings.json could not be rendered, else None. Raises OSError when the copy
    itself fails. Shared with `workspace config update`, which refreshes the installed copy."""
    source, target = Path(source), Path(target)
    security = target.parent / "security"
    lean = LEAN_HARNESS
    remove_path(target)
    shutil.copytree(source, target, symlinks=True)
    if lean.is_file():
        shutil.copy2(lean, target / "HARNESS.md")
    remove_path(security)
    install_policy_files(security)
    return _render_and_record(source, target, security)


# The overlay's own record: the files it installed in the copy (relative paths). Lives in state/
# (paths.state_dir()), next to update-previous.json. Only the names in it may be removed from the copy.
OVERLAY_RECORD = "harness-overlay.json"
# Never removed, whatever the record says: the installed declaration and the source record.
OVERLAY_KEEP = ("enforced.yaml", SOURCE_FILE)


def overlay_record_path():
    return paths.state_dir() / OVERLAY_RECORD


def read_overlay_record():
    """Names the overlay installed last time. No record yet: empty. Unreadable or malformed: OSError, so
    nothing is removed or rewritten over a record that cannot be read."""
    path = overlay_record_path()
    if not path.exists():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise OSError(f"registro do overlay ilegível: {path} ({error})") from error
    names = data.get("files") if isinstance(data, dict) else None
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise OSError(f"registro do overlay com formato inesperado: {path}")
    return set(names)


def write_overlay_record(names):
    """Replaces the record atomically (temporary file, then os.replace): a failure keeps the old one."""
    path = overlay_record_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps({"files": sorted(names)}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _overlay_names(source, lean):
    """Relative paths (posix) the overlay writes: every file of `source` except source.json, and HARNESS.md
    when the lean HARNESS.md exists (it replaces the source's one)."""
    names = set()
    for path in source.rglob("*"):
        if path.is_file() and path.name != SOURCE_FILE:
            names.add(path.relative_to(source).as_posix())
    if lean.is_file():
        names.add("HARNESS.md")
    return sorted(names)


def _removable(name):
    """A recorded name that may be removed: relative, inside the copy, and not one of OVERLAY_KEEP."""
    parts = Path(name).parts
    return (bool(parts) and not Path(name).is_absolute() and ".." not in parts
            and Path(name).name not in OVERLAY_KEEP)


def overlay_harness(source, target):
    """Non-destructive refresh of the installed copy (`workspace config update --apply`): every file of the
    canonical `source` is written over `target` (the mechanism too, in place). The names written are recorded
    in state/harness-overlay.json. On the next overlay, a recorded name the source no longer has is removed
    from `target`; nothing else is removed (enforced.yaml, source.json and files that are not in the record stay).
    Order: the record is widened to old+new names before any copy, so a failure keeps every old name; the
    stale files go after the copy; the record becomes exactly the new names only after everything succeeded.
    Returns the render error text or None. Raises OSError when a copy, a removal or the record fails."""
    source, target = Path(source), Path(target)
    security = target.parent / "security"
    lean = LEAN_HARNESS
    if not source.is_dir():
        raise OSError(f"fonte do harness ausente: {source}")
    written = _overlay_names(source, lean)
    if not written:
        raise OSError(f"fonte do harness sem arquivos: {source}")
    previous = read_overlay_record()
    stale = sorted(name for name in previous - set(written) if _removable(name))
    write_overlay_record(previous | set(written))
    target.mkdir(parents=True, exist_ok=True)
    for name in written:
        origin = lean if name == "HARNESS.md" and lean.is_file() else source / name
        _write_over(origin, target / name)
    for name in stale:
        path = target / name
        if path.is_file() or path.is_symlink():
            path.unlink()
    install_policy_files(security)
    warning = _render_and_record(source, target, security)
    write_overlay_record(set(written))
    return warning


def _write_over(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        os.chmod(destination, 0o644)   # HARNESS.md is installed read-only
    shutil.copy2(source, destination)


def _render_and_record(source, target, security):
    """Renders settings.json from the installed harness, writes its source.json and locks HARNESS.md."""
    rendered = subprocess.run(
        [sys.executable, str(security / "gate.py"), "render",
         "--harness", str(target), "--out", str(security / "settings.json")],
        capture_output=True, text=True)
    warning = None
    if rendered.returncode != 0:
        warning = (rendered.stderr or "").strip() or str(rendered.returncode)
    (target / SOURCE_FILE).write_text(
        json.dumps(source_record(source, target), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if (target / "HARNESS.md").is_file():
        os.chmod(target / "HARNESS.md", 0o444)
    return warning


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    ui = UI()
    if argv and argv[0] in ("-h", "--help"):
        ui.line(t("installer.usage"))
        return 0
    assistant = Assistant(ui)
    if "--remove" in argv:
        return assistant.remove()
    unknown = [argument for argument in argv if not argument.startswith("-")]
    if unknown:
        ui.error(t("installer.error", error=t("installer.unknown_arg", arg=unknown[0])))
        return 2
    return assistant.install()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
