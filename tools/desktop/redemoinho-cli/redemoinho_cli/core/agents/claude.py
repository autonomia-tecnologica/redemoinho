"""Claude Code adapter: the profile command plus the generated settings.

The adapter knows only the Claude side of one launch: the profile command, the `--settings` file the
workspace generates, the tool-search flag for non-default profiles. It never runs the agent.
"""
import re
import shlex

from redemoinho_cli.core.config import settings, store

from .base import Adapter

SETTINGS_FLAG = re.compile(r"(?:^|\s)--settings(?:=|\s|$)")


class ClaudeAdapter(Adapter):
    """Claude Code: profile command + generated settings."""

    harness = "claude"

    def prepare(self, profile=None):
        """Generated settings of the profile (harness hooks, deny rules, profile settings).

        "" when the profile has no generated settings: `manage: false` or a string profile whose command
        already owns `--settings`."""
        path = settings.ensure_profile_settings(self.profile_name(profile))
        self._settings = str(path) if path else ""
        return self._settings

    def launch(self, profile=None):
        """Interactive Claude command: profile command, generated settings when managed, tool search
        off for profiles other than `claude`."""
        profile = self.profile_name(profile)
        command = self.command_line(profile)
        if not store.manage_enabled():
            return command
        if not SETTINGS_FLAG.search(command):
            generated = self.prepare(profile)
            if generated:
                command = f"{command} --settings {shlex.quote(generated)}"
        return command if profile == "claude" else f"env ENABLE_TOOL_SEARCH=false {command}"
