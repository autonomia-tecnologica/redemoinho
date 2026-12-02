"""Compatibilidade: o schema comum agora mora em `hosts/deploy_kit/`."""

from __future__ import annotations

import sys
from pathlib import Path

_HOSTS = Path(__file__).resolve().parents[1]
if str(_HOSTS) not in sys.path:
    sys.path.insert(0, str(_HOSTS))

from deploy_kit.manifest import (  # noqa: E402,F401
    GIT_URL,
    MANIFEST,
    PACKAGE_MANAGERS,
    TRANSPORTS,
    FileSpec,
    Manifest,
    ManifestError,
    PackageSpec,
    RepoSpec,
    StackSpec,
    SymlinkSpec,
    load_manifest,
)
