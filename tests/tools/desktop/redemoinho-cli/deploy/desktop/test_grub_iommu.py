"""Testa a fonte versionada do GRUB do desktop.

Lê o arquivo de `etc/default/grub` sem tocar no `/etc/default/grub` real: o objetivo é
garantir que a fonte leve o kernel AMD e a VL805 no vfio-pci, sem o resíduo Intel.
"""

from __future__ import annotations

import re
import shlex
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]

DESKTOP_PC = ROOT / "ansible" / "files" / "trusted-device"
GRUB = DESKTOP_PC / "etc" / "default" / "grub"


def _default_cmdline() -> list[str]:
    text = GRUB.read_text(encoding="utf-8")
    match = re.search(r"^GRUB_CMDLINE_LINUX_DEFAULT=(.+)$", text, re.MULTILINE)
    assert match, "GRUB_CMDLINE_LINUX_DEFAULT ausente"
    value = match.group(1).strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        value = value[1:-1]
    return shlex.split(value)


def _active_lines() -> list[str]:
    return [
        line for line in GRUB.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def test_grub_source_exists():
    assert GRUB.is_file()


def test_default_cmdline_has_amd_iommu_and_vl805():
    args = _default_cmdline()

    assert "amd_iommu=on" in args
    assert "iommu=pt" in args
    assert "vfio-pci.ids=1106:3483" in args


def test_default_cmdline_has_no_intel_residue():
    active = "\n".join(_active_lines())

    assert "intel_iommu" not in active
    assert "8086:a2af" not in active
