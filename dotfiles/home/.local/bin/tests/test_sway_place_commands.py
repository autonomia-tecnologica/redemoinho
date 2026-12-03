"""sway-place: os comandos do usuario (workspace e move por slot) e a validacao do slot."""

from __future__ import annotations

import unittest
from unittest import mock

from sway_place_helpers import SIDES, mod


class ParseSlotTests(unittest.TestCase):
    def test_slots_validos(self):
        for number in range(1, 6):
            with self.subTest(number=number):
                self.assertEqual(mod.parse_slot([str(number)]), number)

    def test_slots_invalidos(self):
        for args in ([], ["0"], ["6"], ["x"], ["1", "2"]):
            with self.subTest(args=args):
                self.assertIsNone(mod.parse_slot(args))


class CommandTests(unittest.TestCase):
    def test_workspace_usa_o_slot_do_monitor_focado(self):
        with mock.patch.object(mod, "resolve_sides", return_value=SIDES), \
                mock.patch.object(mod, "focused_side", return_value="right"), \
                mock.patch.object(mod, "swaymsg", return_value="ok") as swaymsg:
            self.assertEqual(mod.command_workspace(["2"]), 0)

        swaymsg.assert_called_once_with(["workspace", "7"])

    def test_move_usa_o_slot_do_monitor_focado(self):
        with mock.patch.object(mod, "resolve_sides", return_value=SIDES), \
                mock.patch.object(mod, "focused_side", return_value="left"), \
                mock.patch.object(mod, "swaymsg", return_value="ok") as swaymsg:
            self.assertEqual(mod.command_move(["1"]), 0)

        swaymsg.assert_called_once_with(["move", "container", "to", "workspace", "1"])

    def test_slot_invalido_nao_chama_swaymsg(self):
        for command in (mod.command_workspace, mod.command_move):
            with self.subTest(command=command.__name__), \
                    mock.patch.object(mod, "swaymsg") as swaymsg:
                self.assertEqual(command(["9"]), 2)
            swaymsg.assert_not_called()
