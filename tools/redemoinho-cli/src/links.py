"""The `~/.local/bin/redemoinho` link and the old command names the single CLI replaced.

One step of `redemoinho harness update`: it points the link at this checkout's dispatcher and removes the
earlier commands. Only symlinks and the theme-installed statusline copy are removed.
"""
import os
from pathlib import Path

import installer
from i18n import t

ROOT = Path(__file__).resolve().parent.parent

# Names the earlier tools left in ~/.local/bin; the single `redemoinho` command replaced them. Only a
# symlink or the theme-installed statusline copy is removed: any other file under these names is the
# person's and stays.
LEGACY_BIN = ("workspace", "ai-workspace", "herdr-workspace", "vm-vpn",
              *(f"redemoinho-{suffix}" for suffix in ("theme", "menu", "mode", "claude-statusline")))


def legacy_bin_entries():
    """Old command names present in ~/.local/bin that the update removes."""
    folder = Path.home() / installer.CLI_DIR
    found = []
    for name in LEGACY_BIN:
        path = folder / name
        if path.is_symlink() or (name.endswith("claude-statusline") and path.is_file()):
            found.append(path)
    return found


def step(apply):
    """`~/.local/bin/redemoinho` points at this checkout's dispatcher; old command names go away."""
    print(t("config.section.bin"))
    link = Path.home() / installer.CLI_DIR / "redemoinho"
    target = ROOT / "redemoinho"
    if link.exists() and not link.is_symlink():
        print(t("config.bin.not_link", path=str(link)))
        return 1, True
    stale = legacy_bin_entries()
    wrong = link.is_symlink() and Path(os.readlink(link)) != target
    missing = not link.exists() and not link.is_symlink()
    if not (stale or wrong or missing):
        print(t("config.bin.none"))
        return 0, False
    if wrong or missing:
        print(t("config.bin.link", link=str(link), target=str(target)))
    for path in stale:
        print(t("config.bin.stale", path=str(path)))
    if not apply:
        return 0, True
    try:
        if wrong or missing:
            link.parent.mkdir(parents=True, exist_ok=True)
            if link.is_symlink():
                link.unlink()
            link.symlink_to(target)
        for path in stale:
            path.unlink()
    except OSError as error:
        print(t("config.bin.failed", error=str(error)))
        return 1, True
    print(t("config.bin.applied"))
    return 0, False
