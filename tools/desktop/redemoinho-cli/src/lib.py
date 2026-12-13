"""Old name of `redemoinho_cli.core.config`, split into store, legacy, profiles and settings, plus the
`lib.py <command>` script.

`lib.x` reads, assigns and deletes the attribute in the module that owns `x`, so `patch.object(lib, ...)`
reaches the calls inside the core too. `main` and `shim_refresh` stay here: the core reads no argv and
does not know the installer.
"""
import sys
import types
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from redemoinho_cli.base import paths, yaml_min  # noqa: E402,F401
from redemoinho_cli.base.i18n import t  # noqa: E402,F401
from redemoinho_cli.core.config import legacy, profiles, settings, store  # noqa: E402

_OWNERS = (store, legacy, profiles, settings)


# Fixed at load: `patch.object` deletes before it restores, and the name must still find its module.
_NAMES = {name: module for module in _OWNERS for name, value in vars(module).items()
          if not name.startswith("__") and not isinstance(value, types.ModuleType) and name not in globals()}


class _Facade(types.ModuleType):
    def __getattr__(self, name):
        module = _NAMES.get(name)
        if module is None:
            raise AttributeError(f"module 'lib' has no attribute {name!r}")
        return getattr(module, name)

    def __setattr__(self, name, value):
        module = _NAMES.get(name)
        if module is None:
            super().__setattr__(name, value)
        else:
            setattr(module, name, value)

    def __delattr__(self, name):
        module = _NAMES.get(name)
        if module is None:
            super().__delattr__(name)
        else:
            delattr(module, name)


sys.modules[__name__].__class__ = _Facade


def shim_refresh():
    """`reload` side of the retired shim: remove a leftover `@HARNESS.md` block."""
    if store.manage_enabled():
        return
    import installer
    try:
        installer.remove_shim()
    except OSError as error:
        print(error, file=sys.stderr)


# --- command line (settings and profiles only; the launch line belongs to the adapters) --------

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print("usage: lib.py profile-list|profile-names|default-profile|agent-harness|"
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
    print(f"lib.py: unknown command: {command}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
