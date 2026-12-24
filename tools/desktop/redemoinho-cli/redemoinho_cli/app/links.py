"""The `~/.local/bin/redemoinho` link.

One step of `redemoinho install`: it points the link at this checkout's dispatcher.
"""
import os
from pathlib import Path

from redemoinho_cli.base.i18n import t

ROOT = Path(__file__).resolve().parents[2]   # CLI root
CLI_DIR = Path(".local", "bin")


def step(apply):
    """`~/.local/bin/redemoinho` points at this checkout's dispatcher."""
    print(t("config.section.bin"))
    link = Path.home() / CLI_DIR / "redemoinho"
    target = ROOT / "redemoinho"
    if link.exists() and not link.is_symlink():
        print(t("config.bin.not_link", path=str(link)))
        return 1, True
    wrong = link.is_symlink() and Path(os.readlink(link)) != target
    missing = not link.exists() and not link.is_symlink()
    if not (wrong or missing):
        print(t("config.bin.none"))
        return 0, False
    print(t("config.bin.link", link=str(link), target=str(target)))
    if not apply:
        return 0, True
    try:
        link.parent.mkdir(parents=True, exist_ok=True)
        if link.is_symlink():
            link.unlink()
        link.symlink_to(target)
    except OSError as error:
        print(t("config.bin.failed", error=str(error)))
        return 1, True
    print(t("config.bin.applied"))
    return 0, False
