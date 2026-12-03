"""sway-place: colocar a janela no workspace certo e decidir quando nao mexer nela (handle_window)."""

from __future__ import annotations

import unittest
from unittest import mock

from sway_place_helpers import SIDES, mod, window


class PlaceTests(unittest.TestCase):
    def test_ja_esta_no_workspace_certo(self):
        with mock.patch.object(mod, "find_location", return_value=("6", "direita")), \
                mock.patch.object(mod, "swaymsg") as swaymsg:
            self.assertTrue(mod.place(10, "6", "right", SIDES))
        swaymsg.assert_not_called()

    def test_workspace_novo_ancora_no_output_antes_de_criar(self):
        locations = [("1", "esquerda"), ("6", "direita")]
        with mock.patch.object(mod, "find_location", side_effect=locations), \
                mock.patch.object(mod, "workspace_output", return_value=None), \
                mock.patch.object(mod, "swaymsg") as swaymsg:
            self.assertTrue(mod.place(10, "6", "right", SIDES))

        commands = [call.args[0] for call in swaymsg.call_args_list]
        self.assertIn(["[con_id=10] move container to output direita"], commands)
        self.assertIn(["[con_id=10] move container to workspace 6"], commands)

    def test_workspace_existente_so_recebe_a_janela(self):
        locations = [("1", "esquerda"), ("6", "direita")]
        with mock.patch.object(mod, "find_location", side_effect=locations), \
                mock.patch.object(mod, "workspace_output", return_value="direita"), \
                mock.patch.object(mod, "swaymsg") as swaymsg:
            self.assertTrue(mod.place(10, "6", "right", SIDES))

        commands = [call.args[0] for call in swaymsg.call_args_list]
        self.assertEqual(commands, [["[con_id=10] move container to workspace 6"]])


class HandleWindowTests(unittest.TestCase):
    def setUp(self):
        # Sem swaymsg de verdade: a passagem de foco chama swaymsg e estes testes não tocam o Sway.
        patcher = mock.patch.object(mod, "swaymsg")
        self.swaymsg = patcher.start()
        self.addCleanup(patcher.stop)

    def event(self, change="new", **extra):
        return {"change": change, "container": window(**extra)}

    def test_change_diferente_de_new_nao_move(self):
        with mock.patch.object(mod, "place") as place, \
                mock.patch.object(mod, "find_location") as find_location:
            mod.handle_window(self.event(change="focus"), SIDES)
        place.assert_not_called()
        find_location.assert_not_called()

    def test_firefox_vai_para_o_workspace_6(self):
        with mock.patch.object(mod, "find_location", return_value=("1", "esquerda")), \
                mock.patch.object(mod, "place", return_value=True) as place:
            mod.handle_window(self.event(app_id="firefox"), SIDES)
        place.assert_called_once_with(10, "6", "right", SIDES)

    def test_viewer_vai_para_o_slot_2_da_direita_mesmo_com_window_type_estranho(self):
        for app_id in ("remote-viewer", "virt-viewer", "Remote-Viewer"):
            with self.subTest(app_id=app_id):
                with mock.patch.object(mod, "find_location", return_value=("1", "esquerda")), \
                        mock.patch.object(mod, "place", return_value=True) as place:
                    mod.handle_window(
                        self.event(app_id=app_id, window_type="dialog"), SIDES
                    )
                place.assert_called_once_with(10, "7", "right", SIDES)

    def test_viewer_pela_classe_vai_para_o_workspace_7(self):
        with mock.patch.object(mod, "find_location", return_value=("1", "esquerda")), \
                mock.patch.object(mod, "place", return_value=True) as place:
            mod.handle_window(
                self.event(app_id="", window_properties={"class": "Virt-Viewer"}),
                SIDES,
            )
        place.assert_called_once_with(10, "7", "right", SIDES)

    def test_viewer_flutuante_vai_para_o_workspace_7(self):
        with mock.patch.object(mod, "find_location", return_value=("1", "esquerda")), \
                mock.patch.object(mod, "place", return_value=True) as place:
            mod.handle_window(
                self.event(app_id="remote-viewer", floating="user_on"), SIDES
            )
        place.assert_called_once_with(10, "7", "right", SIDES)

    def test_app_comum_vai_para_o_workspace_1(self):
        with mock.patch.object(mod, "find_location", return_value=("6", "direita")), \
                mock.patch.object(mod, "place", return_value=True) as place:
            mod.handle_window(self.event(app_id="ghostty"), SIDES)
        place.assert_called_once_with(10, "1", "left", SIDES)

    def test_app_sem_regra_cai_no_slot_1_do_monitor_focado(self):
        layout = ({}, 1)
        with mock.patch.object(mod, "focused_output_name", return_value="direita"), \
                mock.patch.object(mod, "find_location", return_value=("1", "esquerda")), \
                mock.patch.object(mod, "place", return_value=True) as place:
            mod.handle_window(self.event(app_id="app-sem-regra"), SIDES, layout)
        place.assert_called_once_with(10, "6", "right", SIDES)

    def test_thunderbird_normal_vai_para_o_workspace_8(self):
        for app_id in ("thunderbird", "Thunderbird"):
            with self.subTest(app_id=app_id):
                with mock.patch.object(mod, "find_location", return_value=("1", "esquerda")), \
                        mock.patch.object(mod, "place", return_value=True) as place:
                    mod.handle_window(self.event(app_id=app_id), SIDES)
                place.assert_called_once_with(10, "8", "right", SIDES)

    def test_thunderbird_wayland_vai_para_o_workspace_8(self):
        for app_id in ("org.mozilla.Thunderbird", "ORG.MOZILLA.THUNDERBIRD"):
            with self.subTest(app_id=app_id):
                with mock.patch.object(mod, "find_location", return_value=("1", "esquerda")), \
                        mock.patch.object(mod, "place", return_value=True) as place:
                    mod.handle_window(self.event(app_id=app_id), SIDES)
                place.assert_called_once_with(10, "8", "right", SIDES)

    def test_dialog_thunderbird_nao_move(self):
        with mock.patch.object(mod, "find_location") as find_location, \
                mock.patch.object(mod, "place") as place:
            mod.handle_window(
                self.event(app_id="thunderbird", window_type="dialog"), SIDES
            )
        place.assert_not_called()
        find_location.assert_not_called()

    def test_dialog_nao_move(self):
        with mock.patch.object(mod, "find_location") as find_location, \
                mock.patch.object(mod, "place") as place:
            mod.handle_window(self.event(window_type="dialog"), SIDES)
        place.assert_not_called()
        find_location.assert_not_called()

    def test_ja_esta_no_workspace_certo_nao_move(self):
        with mock.patch.object(mod, "find_location", return_value=("1", "esquerda")), \
                mock.patch.object(mod, "place") as place:
            mod.handle_window(self.event(app_id="ghostty"), SIDES)
        place.assert_not_called()
