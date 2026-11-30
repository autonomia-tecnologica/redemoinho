"""Minimal agent adapter interface.

The workspace no longer runs an agent: the external session tool owns the process. An adapter only
knows the harness side of the launch line: which command starts the profile, which harness flags or
environment it needs, and which harness files must exist before the launch (`prepare`).

There is no permission policy, no session id and no stream reader here; the session tool owns tabs,
resume and mode.
"""
PROTOCOL = "harness/1"
HARNESS_CLAUDE = "claude"
HARNESS_OPENCODE = "opencode"
METHODS = ("prepare", "launch")


class Adapter:
    """Harness adapter; subclasses fill the harness-specific launch and files."""

    harness = ""

    def __init__(self, profile=None):
        self.profile = profile or ""

    def profile_name(self, profile=None):
        """Profile to use: the explicit one, the one this adapter was created for, or one that
        belongs to this adapter's harness."""
        name = profile or self.profile
        if name:
            return name
        try:
            import lib

            configured = lib.agent_name()
            if lib.profile_harness(configured) == self.harness:
                return configured
            for candidate in lib.profile_names():
                if lib.profile_harness(candidate) == self.harness:
                    return candidate
        except Exception:
            pass
        return self.harness

    def command_line(self, profile=None):
        """Profile command, or the bare harness binary when the profile belongs to the other side."""
        name = self.profile_name(profile)
        try:
            import lib

            if lib.profile_harness(name) == self.harness:
                return lib.profile_command(name)
        except Exception:
            pass
        return self.harness

    def prepare(self, profile=None):
        """Build or refresh the harness files a launch reads, and return their path ("" when none)."""
        return ""

    def launch(self, profile=None):
        """Command line that starts the agent of `profile`; it is printed, never executed."""
        return self.command_line(profile)

    def settings_path(self, profile=None):
        """Generated harness file that carries the launch wiring, or ""."""
        return ""
