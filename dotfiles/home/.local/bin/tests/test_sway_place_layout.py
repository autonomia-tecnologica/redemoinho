"""sway-place: o layout (mapa app -> workspace, slot padrao, nome do workspace e alvo de cada janela)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sway_place_helpers import SIDES, mod, window


class ParseLayoutTests(unittest.TestCase):
    def test_default_sem_config(self):
        apps, slot = mod.parse_layout("")

        self.assertEqual(slot, 1)
        self.assertEqual(apps["firefox"], ("right", 1))
        self.assertEqual(apps["com.mitchellh.ghostty"], ("left", 1))
        self.assertEqual(apps["org.mozilla.thunderbird"], ("right", 3))

    def test_le_linhas_do_config(self):
        text = (
            "# workspace-map: foo=right:5\n"
            "# workspace-map: bar=left:2\n"
            "# workspace-default: slot=4\n"
        )

        apps, slot = mod.parse_layout(text)

        self.assertEqual(apps["foo"], ("right", 5))
        self.assertEqual(apps["bar"], ("left", 2))
        self.assertEqual(slot, 4)
        # O que o config não cita continua no mapa padrão.
        self.assertEqual(apps["firefox"], ("right", 1))

    def test_entrada_invalida_e_ignorada(self):
        text = (
            "# workspace-map: lado_errado=up:1\n"
            "# workspace-map: slot_zero=left:0\n"
            "# workspace-map: slot_alto=left:6\n"
            "# workspace-map: sem_alvo=left\n"
            "# workspace-map: sem_separador\n"
            "# workspace-default: slot=x\n"
        )

        apps, slot = mod.parse_layout(text)

        for name in ("lado_errado", "slot_zero", "slot_alto", "sem_alvo", "sem_separador"):
            with self.subTest(name=name):
                self.assertNotIn(name, apps)
        self.assertEqual(slot, 1)

    def test_depois_do_mapa_padrao_pode_sobrescrever(self):
        apps, _slot = mod.parse_layout("# workspace-map: firefox=left:5\n")

        self.assertEqual(apps["firefox"], ("left", 5))


class LoadLayoutTests(unittest.TestCase):
    def test_arquivo_do_config(self):
        with tempfile.NamedTemporaryFile("w", suffix=".conf", delete=False) as handle:
            handle.write("# workspace-map: foo=right:4\n")
            path = handle.name
        self.addCleanup(Path(path).unlink)

        apps, slot = mod.load_layout(path)

        self.assertEqual(apps["foo"], ("right", 4))
        self.assertEqual(slot, 1)

    def test_arquivo_ausente_usa_padrao(self):
        apps, slot = mod.load_layout("/caminho/que/nao/existe.conf")

        self.assertEqual(slot, 1)
        self.assertEqual(apps["firefox"], ("right", 1))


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


class TargetForTests(unittest.TestCase):
    def test_firefox_vai_para_o_slot_1_da_direita(self):
        workspace, side = mod.target_for(window(app_id="firefox"), SIDES, mod.DEFAULT_LAYOUT)

        self.assertEqual((workspace, side), ("6", "right"))

    def test_terminal_vai_para_o_slot_1_da_esquerda(self):
        workspace, side = mod.target_for(window(), SIDES, mod.DEFAULT_LAYOUT)

        self.assertEqual((workspace, side), ("1", "left"))

    def test_thunderbird_pela_classe_vai_para_o_slot_3_da_direita(self):
        con = window(app_id="", window_properties={"class": "Thunderbird"})

        workspace, side = mod.target_for(con, SIDES, mod.DEFAULT_LAYOUT)

        self.assertEqual((workspace, side), ("8", "right"))

    def test_app_sem_regra_cai_no_slot_1_do_monitor_focado(self):
        con = window(app_id="app-sem-regra")
        with mock.patch.object(mod, "focused_output_name", return_value="esquerda"):
            self.assertEqual(mod.target_for(con, SIDES, mod.DEFAULT_LAYOUT), ("1", "left"))
        with mock.patch.object(mod, "focused_output_name", return_value="direita"):
            self.assertEqual(mod.target_for(con, SIDES, mod.DEFAULT_LAYOUT), ("6", "right"))

    def test_slot_padrao_do_config_e_respeitado(self):
        con = window(app_id="app-sem-regra")
        layout = ({}, 3)
        with mock.patch.object(mod, "focused_output_name", return_value="esquerda"):
            self.assertEqual(mod.target_for(con, SIDES, layout), ("3", "left"))

    def test_mapa_do_config_sobrescreve_o_padrao(self):
        con = window(app_id="foo")
        layout = ({"foo": ("right", 5)}, 1)

        self.assertEqual(mod.target_for(con, SIDES, layout), ("10", "right"))

    def test_um_output_so_colapsa_os_lados_nos_slots_1_a_5(self):
        workspace, _side = mod.target_for(window(app_id="firefox"), None, mod.DEFAULT_LAYOUT)

        self.assertEqual(workspace, "1")
