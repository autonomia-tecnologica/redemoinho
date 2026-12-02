"""Compatibilidade: motor comum em `hosts/deploy_kit/ops.py`."""

from __future__ import annotations

import sys
from pathlib import Path

_HOSTS = Path(__file__).resolve().parents[1]
if str(_HOSTS) not in sys.path:
    sys.path.insert(0, str(_HOSTS))

from deploy_kit.ops import Deploy  # noqa: E402,F401
