"""Claude Code adapter: the profile command plus the generated settings.

The adapter knows only the Claude side of one launch: the profile command, the `--settings` file the
workspace generates, the tool-search flag for non-default profiles. It never runs the agent.
"""
import re
import shlex
from pathlib import Path

from .base import Adapter

SETTINGS_FLAG = re.compile(r"(?:^|\s)--settings(?:=|\s|$)")


def settings_path_from_command(command):
    """Path of an explicit `--settings` in a profile command, or None."""
    match = re.search(r"--settings(?:=|\s+)(?:(['\"])(.*?)\1|(\S+))", command or "")
    if not match:
        return None
    return Path(match.group(2) or match.group(3) or "").expanduser()


class ClaudeAdapter(Adapter):
    """Claude Code: profile command + generated settings."""

    harness = "claude"

    def prepare(self, profile=None):
        """Generated settings of the profile (harness hooks, deny rules, profile settings).

        "" when the profile has no generated settings: `manage: false`, a legacy command that already
        owns `--settings`, or an OpenCode profile."""
        import lib

        path = lib.ensure_profile_settings(self.profile_name(profile))
        self._settings = str(path) if path else ""
        return self._settings

    def launch(self, profile=None):
        """Interactive Claude command: profile command, generated settings when managed, tool search
        off for profiles other than `claude`."""
        import lib

        profile = self.profile_name(profile)
        command = self.command_line(profile)
        if not lib.manage_enabled():
            return command
        if not SETTINGS_FLAG.search(command):
            settings = self.prepare(profile)
            if settings:
                command = f"{command} --settings {shlex.quote(settings)}"
        return command if profile == "claude" else f"env ENABLE_TOOL_SEARCH=false {command}"

    def settings_path(self, profile=None):
        if getattr(self, "_settings", ""):
            return self._settings
        profile = self.profile_name(profile)
        return str(settings_path_from_command(self.command_line(profile)) or "")
