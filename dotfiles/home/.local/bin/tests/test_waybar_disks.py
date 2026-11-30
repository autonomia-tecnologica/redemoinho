"""Testes do módulo custom da Waybar (waybar-disks), sem depender do hardware.

Rode com: python3 -m unittest discover -s dotfiles/home/.local/bin/tests
"""

from __future__ import annotations

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import math
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "waybar-disks"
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
            mounts=["/home/fulano"],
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
    "/home/fulano": (500107862016, 71406284800, 427586326528),
}


def render(devices, usage=REAL_USAGE):
    return mod.render(devices, fake_statvfs(usage))


class WaybarDisksTest(unittest.TestCase):
    def test_dois_internos_e_pendrive_sem_montagem(self):
        out = render(real_devices())

        self.assertEqual(out["text"].count(mod.ICON), 3)
        self.assertIn("Kingston 71%", out["text"])
        self.assertIn("Samsung 15%", out["text"])
        self.assertIn("Cruzer 7,5G", out["text"])
        self.assertEqual(out["class"], "")
        self.assertNotIn("#e53935", out["text"])

        self.assertIn("KINGSTON SNV3S1000G", out["tooltip"])
        self.assertIn("nvme0n1 (interno)", out["tooltip"])
        self.assertIn("Cruzer Blade", out["tooltip"])
        self.assertIn("sda (removível)", out["tooltip"])
        self.assertIn("Sem filesystem montado", out["tooltip"])

    def test_btrfs_com_varios_mountpoints_conta_uma_vez(self):
        out = render(real_devices())
        # p2 = 699G + p3 = 233G + EFI, nunca 3x o mesmo btrfs.
        self.assertIn("931G", out["tooltip"])
        self.assertIn(
            "Montagens: /, /boot/efi, /home, /mnt/Data, /tmp, /var/cache, /var/log",
            out["tooltip"],
        )

    def test_sem_pendrive(self):
        out = render(real_devices(with_usb=False))

        self.assertEqual(out["text"].count(mod.ICON), 2)
        self.assertNotIn("Cruzer", out["text"])
        self.assertEqual(out["class"], "")

    def test_pendrive_montado_nao_fica_vermelho_mesmo_cheio(self):
        devices = [
            disk(
                "sda",
                SIZE_USB,
                "Cruzer Blade",
                tran="usb",
                hotplug=True,
                children=[
                    partition("sda1", SIZE_USB, fstype="vfat", mounts=["/media/usb"])
                ],
            )
        ]
        out = render(devices, {"/media/usb": (SIZE_USB, SIZE_USB, 0)})

        self.assertIn("Cruzer 100%", out["text"])
        self.assertNotIn("#e53935", out["text"])
        self.assertEqual(out["class"], "")

    def test_interno_critico_fica_vermelho(self):
        devices = [
            disk(
                "nvme2n1",
                SIZE_1TB,
                "KINGSTON SNV3S1000G",
                children=[partition("nvme2n1p2", SIZE_1TB, mounts=["/crit"])],
            )
        ]
        out = render(devices, {"/crit": (100 * GB, 95 * GB, 5 * GB)})

        self.assertIn("Kingston 95%", out["text"])
        self.assertIn('<span foreground="#e53935">', out["text"])
        self.assertTrue(out["text"].endswith("</span>"))
        self.assertEqual(out["class"], "critical")

    def test_critico_por_livre_abaixo_de_10(self):
        devices = [
            disk(
                "nvme3n1",
                SIZE_1TB,
                "WD Blue",
                children=[partition("nvme3n1p1", SIZE_1TB, mounts=["/wd"])],
            )
        ]
        out = render(devices, {"/wd": (100 * GB, 91 * GB, 9 * GB)})

        self.assertEqual(out["class"], "critical")
        self.assertIn("#e53935", out["text"])

    def test_nomes_duplicados_desambiguam_pelo_tamanho(self):
        devices = [
            disk("nvme4n1", SIZE_1TB, "KINGSTON SNV3S1000G"),
            disk("nvme5n1", SIZE_500GB, "KINGSTON SNV3S1000G"),
        ]
        out = render(devices)
        names = [entry["name"] for entry in mod.collect(devices, fake_statvfs({}))]

        self.assertEqual(names, ["Kingston 932G", "Kingston 466G"])
        self.assertIn("Kingston 932G", out["text"])
        self.assertIn("Kingston 466G", out["text"])

    def test_human_size_pt_br(self):
        self.assertEqual(mod.human_size(SIZE_USB), "7,5G")
        self.assertEqual(mod.human_size(SIZE_500GB), "466G")
        self.assertEqual(mod.human_size(655106048), "625M")
        self.assertEqual(mod.human_size(0), "0B")

    def test_disco_sem_modelo_usa_o_device(self):
        out = render([disk("sdb", SIZE_USB, None, tran="usb", hotplug=True)])

        self.assertIn("sdb 7,5G", out["text"])

    def test_lsblk_falhando_devolve_json_vazio(self):
        buffer = io.StringIO()
        with mock.patch.object(mod, "get_devices", side_effect=RuntimeError("falhou")):
            with contextlib.redirect_stdout(buffer):
                self.assertEqual(mod.main(), 0)

        out = json.loads(buffer.getvalue())
        self.assertEqual(out, {"text": "", "tooltip": "", "class": ""})

    def test_arredondamento_de_porcentagem_igual_df(self):
        # df arredonda a porcentagem para cima: 14,31% aparece como 15%.
        out = render(real_devices(with_usb=False))
        self.assertEqual(
            math.ceil(71406284800 * 100 / (71406284800 + 427586326528)), 15
        )
        self.assertIn("Samsung 15%", out["text"])


if __name__ == "__main__":
    unittest.main()
