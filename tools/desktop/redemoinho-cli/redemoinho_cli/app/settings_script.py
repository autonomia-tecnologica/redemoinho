"""`python3 -m redemoinho_cli.app.settings_script <command>`: settings and profiles only; the launch line
belongs to the adapters."""
import sys

from redemoinho_cli.core.config import profiles, settings, store
from redemoinho_cli.features.harness import shim as claude_shim


def shim_refresh():
    """`reload` side of the retired shim: remove a leftover `@HARNESS.md` block."""
    if store.manage_enabled():
        return
    try:
        claude_shim.remove_shim()
    except OSError as error:
        print(error, file=sys.stderr)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print("usage: settings_script profile-list|profile-names|default-profile|agent-harness|"
              "ensure-settings|shim-refresh [profile]", file=sys.stderr)
        return 2
    command = argv[0]
    profile = argv[1] if len(argv) > 1 else ""
    if command == "profile-list":
        print("\n".join(profiles.profile_names()))
        return 0
    if command == "profile-names":
        print("\n".join(profiles.profile_names()))
        return 0
    if command == "default-profile":
        print(profiles.default_profile())
        return 0
    if command == "agent-harness":
        print(profiles.profile_harness(profile or profiles.agent_name()))
        return 0
    if command == "ensure-settings":
        try:
            path = settings.ensure_profile_settings(profile or profiles.agent_name())
        except store.SettingsError as error:
            print(error, file=sys.stderr)
            return 2
        if path:
            print(path)
        return 0
    if command == "shim-refresh":
        shim_refresh()
        return 0
    print(f"settings_script: unknown command: {command}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
