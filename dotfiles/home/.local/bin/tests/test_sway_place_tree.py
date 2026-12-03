"""sway-place: a arvore do Sway (outputs ativos e varredura de janelas)."""

from __future__ import annotations

import unittest
from unittest import mock

from sway_place_helpers import mod, output, tree, window


class ResolveSidesTests(unittest.TestCase):
    def test_dois_outputs_ativos(self):
        outputs = [output("esquerda", 0), output("direita", 1920)]
        with mock.patch.object(mod, "get_json", return_value=outputs):
            self.assertEqual(mod.resolve_sides(), ("esquerda", "direita"))

    def test_um_output_ativo(self):
        with mock.patch.object(mod, "get_json", return_value=[output("esquerda", 0)]):
            self.assertIsNone(mod.resolve_sides())

    def test_nomes_iguais(self):
        outputs = [output("mesmo", 0), output("mesmo", 1920)]
        with mock.patch.object(mod, "get_json", return_value=outputs):
            self.assertIsNone(mod.resolve_sides())

    def test_output_inativo_e_ignorado(self):
        outputs = [
            output("esquerda", 0),
            output("direita", 1920),
            output("fantasma", 3840, active=False),
        ]
        with mock.patch.object(mod, "get_json", return_value=outputs):
            self.assertEqual(mod.resolve_sides(), ("esquerda", "direita"))


class WalkTests(unittest.TestCase):
    def test_output_workspace_e_floating_nodes(self):
        con = window(id=1, pid=100)
        floating = window(id=2, pid=200, app_id="firefox")
        root = {
            "type": "root",
            "nodes": [
                {
                    "type": "output",
                    "name": "DP-1",
                    "nodes": [
                        {
                            "type": "workspace",
                            "name": "6",
                            "nodes": [con],
                            "floating_nodes": [floating],
                        }
                    ],
                }
            ],
        }

        triples = list(mod.walk(root))

        self.assertEqual(triples, [(con, "DP-1", "6"), (floating, "DP-1", "6")])

    def test_con_sem_pid_e_ignorado(self):
        root = tree("DP-1", nodes=[{"type": "con", "id": 3}])
        self.assertEqual(list(mod.walk(root)), [])
