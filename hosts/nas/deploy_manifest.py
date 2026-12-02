"""Compatibilidade: o schema comum agora mora em `tools/deploy-kit/deploy_kit/`."""

from __future__ import annotations

import sys
from pathlib import Path

_KIT = Path(__file__).resolve().parents[2] / "tools" / "deploy-kit"
if str(_KIT) not in sys.path:
    sys.path.insert(0, str(_KIT))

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
