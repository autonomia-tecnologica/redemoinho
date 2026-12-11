"""The one rule for a command name: lower-case, digits and hyphen; `list` is reserved.

`app/allowlist.py` re-exports these names for the dispatcher and its tests; `ext/manifest.py`
imports them directly. Keeping the rule in `base/` lets the extension layer validate a manifest
without importing the dispatcher layer.
"""

from __future__ import annotations

import re

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
RESERVED = frozenset({"list"})
