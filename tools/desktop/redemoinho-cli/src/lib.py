"""Old name of `redemoinho_cli.core.config`, split into store, legacy, profiles and settings, plus the
`lib.py <command>` script (`redemoinho_cli.app.settings_script`).

`lib.x` reads, assigns and deletes the attribute in the module that owns `x`, so `patch.object(lib, ...)`
reaches the calls inside the core too.
"""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from redemoinho_cli.app.settings_script import main, shim_refresh  # noqa: E402,F401
from redemoinho_cli.base import facade, paths, yaml_min  # noqa: E402,F401
from redemoinho_cli.base.i18n import t  # noqa: E402,F401
from redemoinho_cli.core.config import legacy, profiles, settings, store  # noqa: E402

facade.install(__name__, (store, legacy, profiles, settings))

if __name__ == "__main__":
    sys.exit(main())
