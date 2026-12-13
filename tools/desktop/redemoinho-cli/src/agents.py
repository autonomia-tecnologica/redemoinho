"""Alias of redemoinho_cli.core.agents: the same module object under the old name, so patch.object works on either."""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from redemoinho_cli.core import agents as _module  # noqa: E402

sys.modules[__name__ + ".base"] = _module.base
sys.modules[__name__ + ".claude"] = _module.claude
sys.modules[__name__] = _module
