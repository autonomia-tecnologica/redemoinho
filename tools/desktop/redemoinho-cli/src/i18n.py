"""Alias of redemoinho_cli.base.i18n: the same module object under the old name, so patch.object works on either."""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from redemoinho_cli.base import i18n as _module  # noqa: E402

sys.modules[__name__] = _module
