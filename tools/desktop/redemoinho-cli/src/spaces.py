"""Alias of redemoinho_cli.features.backlog.spaces: the same module object under the old name, so patch.object works on either."""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from redemoinho_cli.features.backlog import spaces as _module  # noqa: E402

sys.modules[__name__] = _module
