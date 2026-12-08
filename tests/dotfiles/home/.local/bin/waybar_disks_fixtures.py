"""Fixtures dos testes do módulo custom da Waybar (waybar-disks), sem hardware.

Carrega o script `waybar-disks` como módulo e monta `lsblk` (`devices`) e
`statvfs` (`usage`) falsos. Os módulos `test_waybar_disks*` importam daqui.
"""

from __future__ import annotations

import importlib.machinery
import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[5] / "dotfiles/home/.local/bin/waybar-disks"
loader = importlib.machinery.SourceFileLoader("waybar_disks", str(SCRIPT))
spec = importlib.util.spec_from_loader("waybar_disks", loader)
mod = importlib.util.module_from_spec(spec)
loader.exec_module(mod)

GB = 1024**3
SIZE_1TB = 1000204886016
SIZE_500GB = 500107862016
SIZE_USB = 8004304896


class Stats:
    def __init__(self, total: int, used: int, avail: int):
        block = 4096
        self.f_frsize = block
        self.f_blocks = total // block
        self.f_bfree = (total - used) // block
        self.f_bavail = avail // block


def fake_statvfs(usage: dict[str, tuple[int, int, int]]):
    def statvfs(path: str):
        return Stats(*usage[path])

    return statvfs


def partition(name, size, fstype="btrfs", mounts=()):
    return {
        "name": name,
        "kname": name,
        "type": "part",
        "size": size,
        "fstype": fstype,
        "mountpoints": list(mounts),
        "tran": "nvme",
        "rm": False,
        "hotplug": False,
        "model": None,
        "pkname": name.rstrip("0123456789"),
    }


def disk(name, size, model, *, tran="nvme", rm=False, hotplug=False,
         fstype=None, mounts=(), children=()):
    return {
        "name": name,
        "kname": name,
        "type": "disk",
        "size": size,
        "fstype": fstype,
        "mountpoints": list(mounts),
        "tran": tran,
        "rm": rm,
        "hotplug": hotplug,
        "model": model,
        "pkname": None,
        "children": list(children),
    }


def real_devices(with_usb=True):
    devices = [
        disk(
            "nvme1n1",
            SIZE_500GB,
            "Samsung SSD 970 EVO Plus 500GB",
            fstype="btrfs",
            mounts=["/mnt/dados"],
        ),
        disk(
            "nvme0n1",
            SIZE_1TB,
            "KINGSTON SNV3S1000G",
            children=[
                partition("nvme0n1p1", 16759808, fstype=None),
                partition(
                    "nvme0n1p2",
                    749483223040,
                    mounts=["/tmp", "/mnt/Data", "/home"],
                ),
                partition(
                    "nvme0n1p3",
                    250048355840,
                    mounts=["/var/log", "/var/cache", "/"],
                ),
                partition("nvme0n1p4", 656408576, fstype="vfat", mounts=["/boot/efi"]),
            ],
        ),
    ]
    if with_usb:
        devices.append(
            disk(
                "sda",
                SIZE_USB,
                "Cruzer Blade",
                tran="usb",
                hotplug=True,
                children=[partition("sda1", 1385676800, fstype="iso9660")],
            )
        )
    return devices


REAL_USAGE = {
    "/tmp": (749483220992, 589556088832, 155577516032),
    "/home": (749483220992, 589556088832, 155577516032),
    "/var/log": (250048352256, 112537317376, 131520729088),
    "/boot/efi": (655106048, 737280, 654368768),
    "/mnt/dados": (500107862016, 71406284800, 427586326528),
}


def render(devices, usage=REAL_USAGE, mode="all"):
    return mod.render(devices, fake_statvfs(usage), mode=mode)


def value(text):
    """Texto ao lado do glifo no span de rise (2px acima da linha de base)."""
    return mod.text_markup(text)


class Recorder:
    """Runner falso: guarda os argv e falha nos comandos que contêm `fail`."""

    def __init__(self, fail=()):
        self.calls = []
        self.fail = tuple(fail)

    def __call__(self, argv):
        self.calls.append(list(argv))
        joined = " ".join(argv)
        return not any(marker in joined for marker in self.fail)
