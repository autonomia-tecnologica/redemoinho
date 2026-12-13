#!/usr/bin/env python3
"""Old name of the harness installer, split into modules of redemoinho_cli.features.harness.

`installer.x` reads, assigns and deletes the attribute in the module that owns `x`, so
`patch.object(installer, ...)` reaches the calls inside the package too.
"""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
import lib  # noqa: E402,F401 - `installer.lib` stays reachable for patch.object
from redemoinho_cli.base import facade  # noqa: E402
from redemoinho_cli.features.harness import agent_config  # noqa: E402
from redemoinho_cli.features.harness import assistant  # noqa: E402
from redemoinho_cli.features.harness import common  # noqa: E402
from redemoinho_cli.features.harness import dependencies as deps  # noqa: E402
from redemoinho_cli.features.harness import hooks as claude_hooks  # noqa: E402
from redemoinho_cli.features.harness import manifest as manifests  # noqa: E402
from redemoinho_cli.features.harness import policy as policy_files  # noqa: E402
from redemoinho_cli.features.harness import prompt  # noqa: E402
from redemoinho_cli.features.harness import shim as claude_shim  # noqa: E402

facade.install(__name__, (agent_config, assistant, common, deps, claude_hooks, manifests, policy_files, prompt, claude_shim))

if __name__ == "__main__":
    try:
        sys.exit(assistant.main())
    except KeyboardInterrupt:
        sys.exit(130)
