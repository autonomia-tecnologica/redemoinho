"""Compatibilidade: motor comum em `tools/deploy-kit/deploy_kit/ops.py`."""

from __future__ import annotations

import sys
from pathlib import Path

_KIT = Path(__file__).resolve().parents[2] / "tools" / "deploy-kit"
if str(_KIT) not in sys.path:
    sys.path.insert(0, str(_KIT))

from deploy_kit.ops import Deploy  # noqa: E402,F401
