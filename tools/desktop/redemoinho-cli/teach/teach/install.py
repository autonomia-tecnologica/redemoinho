"""Regenerate and install the OBS collection and profile (what install.sh does for OBS)."""

from __future__ import annotations

import importlib.util
import shutil
import time
from pathlib import Path

from teach import config

OBS_DIR = Path.home() / ".config" / "obs-studio"


def _make_scenes():
    spec = importlib.util.spec_from_file_location(
        "make_scenes", config.ROOT / "obs" / "make_scenes.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def install_collection(obs_dir: Path = OBS_DIR) -> list[Path]:
    """Write obs/teach-helper.json and the profile, copy them into OBS, keep .bak.<date>.

    Only call this while OBS is closed: a running OBS rewrites the collection on exit.
    Files that already match are left alone (no backup churn at every start).
    """
    _make_scenes().main()
    stamp = time.strftime("%Y%m%d-%H%M%S")
    pairs = [
        (
            config.ROOT / "obs" / "teach-helper.json",
            obs_dir / "basic" / "scenes" / "teach-helper.json",
        ),
        (
            config.ROOT / "obs" / "profile" / "basic.ini",
            obs_dir / "basic" / "profiles" / "teach-helper" / "basic.ini",
        ),
    ]
    changed = []
    for source, target in pairs:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if target.read_bytes() == source.read_bytes():
                continue
            shutil.copy2(target, target.with_name(f"{target.name}.bak.{stamp}"))
        shutil.copy(source, target)
        changed.append(target)
    return changed
