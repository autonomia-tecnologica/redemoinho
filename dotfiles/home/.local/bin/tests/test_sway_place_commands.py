"""sway-place: os comandos do usuario (workspace e move por slot), o nome do workspace e a validacao do slot."""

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


class WorkspaceNameTests(unittest.TestCase):
    def test_esquerda_e_direita_com_dois_outputs(self):
        self.assertEqual(mod.workspace_name("left", 1, SIDES), "1")
        self.assertEqual(mod.workspace_name("left", 5, SIDES), "5")
        self.assertEqual(mod.workspace_name("right", 1, SIDES), "6")
        self.assertEqual(mod.workspace_name("right", 5, SIDES), "10")

    def test_um_output_so_usa_um_a_cinco(self):
        self.assertEqual(mod.workspace_name("left", 1, None), "1")
        self.assertEqual(mod.workspace_name("right", 5, None), "5")

    def test_slot_fora_da_faixa_e_limitado(self):
        self.assertEqual(mod.workspace_name("left", 0, SIDES), "1")
        self.assertEqual(mod.workspace_name("left", 9, SIDES), "5")
        self.assertEqual(mod.workspace_name("right", 9, SIDES), "10")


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
