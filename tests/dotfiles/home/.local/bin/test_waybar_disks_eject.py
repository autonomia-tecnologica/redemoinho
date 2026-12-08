"""Testes de `waybar-disks eject`: desmontar e desligar o removível.

Rode com: python3 -m unittest discover -s tests/dotfiles/home/.local/bin
As fixtures moram em `waybar_disks_fixtures.py`.
"""

from __future__ import annotations

import unittest
from unittest import mock

from waybar_disks_fixtures import (
    SIZE_1TB,
    SIZE_USB,
    Recorder,
    disk,
    mod,
    partition,
)


class WaybarDisksEjectTest(unittest.TestCase):
    def usb_devices(self, mounted=True):
        mounts = ["/media/usb"] if mounted else []
        return [
            disk(
                "nvme0n1",
                SIZE_1TB,
                "KINGSTON SNV3S1000G",
                children=[partition("nvme0n1p2", SIZE_1TB, mounts=["/home"])],
            ),
            disk(
                "sda",
                SIZE_USB,
                "Cruzer Blade",
                tran="usb",
                hotplug=True,
                children=[
                    partition("sda1", SIZE_USB, fstype="vfat", mounts=mounts),
                    partition("sda2", 1024, fstype="iso9660"),
                ],
            ),
        ]

    def test_eject_desmonta_cada_particao_e_desliga_o_disco(self):
        runner = Recorder()
        with mock.patch.object(mod, "get_devices", return_value=self.usb_devices()):
            self.assertEqual(mod.main(["eject"], run=runner), 0)

        self.assertEqual(
            runner.calls,
            [
                ["udisksctl", "unmount", "-b", "/dev/sda1"],
                ["udisksctl", "power-off", "-b", "/dev/sda"],
                ["pkill", "-RTMIN+10", "-x", "waybar"],
            ],
        )
        self.assertNotIn(
            "/dev/nvme0n1",
            " ".join(" ".join(call) for call in runner.calls),
        )

    def test_eject_sem_removivel_nao_faz_nada(self):
        runner = Recorder()
        devices = self.usb_devices()[:1]
        with mock.patch.object(mod, "get_devices", return_value=devices):
            self.assertEqual(mod.main(["eject"], run=runner), 0)

        self.assertEqual(runner.calls, [])

    def test_eject_nao_desliga_quando_uma_desmontagem_falha(self):
        runner = Recorder(fail=("/dev/sda1",))
        with mock.patch.object(mod, "get_devices", return_value=self.usb_devices()):
            self.assertEqual(mod.main(["eject"], run=runner), 0)

        self.assertEqual(runner.calls, [["udisksctl", "unmount", "-b", "/dev/sda1"]])
        flat = " ".join(" ".join(call) for call in runner.calls)
        self.assertNotIn("power-off", flat)
        self.assertNotIn("pkill", flat)

    def test_eject_com_udisks_ausente_nao_quebra(self):
        runner = Recorder(fail=("udisksctl",))
        with mock.patch.object(mod, "get_devices", return_value=self.usb_devices()):
            self.assertEqual(mod.main(["eject"], run=runner), 0)
        self.assertNotIn("power-off", " ".join(" ".join(call) for call in runner.calls))

    def test_run_command_com_binario_ausente_devolve_false(self):
        with mock.patch.object(mod.subprocess, "run", side_effect=FileNotFoundError):
            self.assertFalse(
                mod.run_command(["udisksctl", "unmount", "-b", "/dev/sda1"])
            )


if __name__ == "__main__":
    unittest.main()
