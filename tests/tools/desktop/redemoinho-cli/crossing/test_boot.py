"""The crossing must reach the managed machine only as a keyboard and mouse named KVM Hub."""

import runpy
import sys
import unittest
from pathlib import Path
from unittest import mock

BOOT = Path(__file__).resolve().parents[5] / "tools/desktop/redemoinho-cli/crossing/firmware/boot.py"
MODULES = ("storage", "supervisor", "usb_cdc", "usb_hid", "usb_midi")


class BootTest(unittest.TestCase):
    def setUp(self):
        self.fakes = {name: mock.MagicMock() for name in MODULES}
        with mock.patch.dict(sys.modules, self.fakes):
            runpy.run_path(str(BOOT))

    def test_identifies_as_kvm_hub(self):
        self.fakes["supervisor"].set_usb_identification.assert_called_once_with(
            manufacturer="Redemoinho", product="KVM Hub"
        )

    def test_exposes_no_drive_serial_or_midi(self):
        self.fakes["storage"].disable_usb_drive.assert_called_once_with()
        self.fakes["usb_cdc"].disable.assert_called_once_with()
        self.fakes["usb_midi"].disable.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
