"""Dependency probes and the install commands the installer only shows, never runs."""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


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
REQUIRED = ("python3", "git", "claude")
OPTIONAL = ("gh", "nvim", "micro")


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
