"""Testes de `waybar-disks open`: abrir o primeiro removível montado.

O menu nativo da Waybar chama `open`; o lançamento é assíncrono.
Rode com: python3 -m unittest discover -s dotfiles/home/.local/bin/tests
As fixtures moram em `waybar_disks_fixtures.py`.
"""

from __future__ import annotations

import unittest
from unittest import mock

from waybar_disks_fixtures import (
    GB,
    SIZE_1TB,
    SIZE_USB,
    Recorder,
    disk,
    fake_statvfs,
    mod,
    partition,
)


class WaybarDisksOpenTest(unittest.TestCase):
    """Abrir o primeiro removível montado (menu nativo da Waybar chama `open`)."""

    def usb(self, kname, model, mount, *, mounted=True):
        mounts = [mount] if mounted else []
        return disk(
            kname,
            SIZE_USB,
            model,
            tran="usb",
            hotplug=True,
            children=[
                partition(f"{kname}1", SIZE_USB, fstype="vfat", mounts=mounts)
            ],
        )

    @staticmethod
    def internal():
        return disk(
            "nvme0n1",
            SIZE_1TB,
            "KINGSTON SNV3S1000G",
            children=[partition("nvme0n1p2", SIZE_1TB, mounts=["/home"])],
        )

    def test_open_abre_o_primeiro_removivel_montado(self):
        devices = [self.internal(), self.usb("sda", "Cruzer Blade", "/media/usb")]
        calls = []
        code = mod.open_removable(
            devices,
            fake_statvfs(
                {
                    "/home": (SIZE_1TB, GB, SIZE_1TB - GB),
                    "/media/usb": (SIZE_USB, GB, SIZE_USB - GB),
                }
            ),
            launch=calls.append,
        )

        self.assertEqual(code, 0)
        self.assertEqual(calls, [["ghostty", "-e", "yazi", "/media/usb"]])

    def test_open_ignora_interno_e_removivel_desmontado(self):
        devices = [
            self.internal(),
            self.usb("sdb", "SanDisk Ultra", "/media/usb2", mounted=False),
        ]
        calls = []
        code = mod.open_removable(
            devices,
            fake_statvfs({"/home": (SIZE_1TB, GB, SIZE_1TB - GB)}),
            launch=calls.append,
        )

        self.assertEqual(code, 0)
        self.assertEqual(calls, [])

    def test_open_escolhe_o_primeiro_entre_dois_removiveis(self):
        devices = [
            self.usb("sdb", "SanDisk Ultra", "/media/usb2"),
            self.usb("sda", "Cruzer Blade", "/media/usb"),
        ]
        usage = {
            "/media/usb": (SIZE_USB, GB, SIZE_USB - GB),
            "/media/usb2": (SIZE_USB, GB, SIZE_USB - GB),
        }
        calls = []
        mod.open_removable(devices, fake_statvfs(usage), launch=calls.append)

        # A ordem é por device: sda vem antes de sdb.
        self.assertEqual(calls, [["ghostty", "-e", "yazi", "/media/usb"]])

    def test_open_sem_removivel_nao_lanca_nada(self):
        calls = []
        code = mod.open_removable(
            [self.internal()],
            fake_statvfs({"/home": (SIZE_1TB, GB, SIZE_1TB - GB)}),
            launch=calls.append,
        )

        self.assertEqual(code, 0)
        self.assertEqual(calls, [])

    def test_spawn_detached_com_binario_ausente_devolve_false(self):
        with mock.patch.object(mod.subprocess, "Popen", side_effect=FileNotFoundError):
            self.assertFalse(mod.spawn_detached(["ghostty", "-e", "yazi", "/media/usb"]))

    def test_main_open_usa_get_devices_e_nao_espera_terminal(self):
        devices = [self.usb("sda", "Cruzer Blade", "/media/usb")]
        launcher = Recorder()
        with mock.patch.object(mod, "get_devices", return_value=devices), \
             mock.patch.object(mod, "spawn_detached", launcher), \
             mock.patch.object(
                 mod,
                 "collect",
                 return_value=[
                     {
                         "removable": True,
                         "mounted": True,
                         "mounts": ["/media/usb"],
                     }
                 ],
             ):
            self.assertEqual(mod.main(["open"]), 0)

        self.assertEqual(
            launcher.calls, [["ghostty", "-e", "yazi", "/media/usb"]]
        )


if __name__ == "__main__":
    unittest.main()
