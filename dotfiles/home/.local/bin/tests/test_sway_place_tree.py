"""sway-place: os outputs ativos do Sway (lados esquerdo e direito)."""

from __future__ import annotations

import unittest
from unittest import mock

from sway_place_helpers import mod, output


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
