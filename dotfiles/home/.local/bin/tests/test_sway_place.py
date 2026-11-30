"""Testes das decisões do sway-place, sem tocar no Sway de verdade.

Rode com: python3 -m unittest discover -s dotfiles/home/.local/bin/tests
"""

from __future__ import annotations

import importlib.machinery
import importlib.util
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "sway-place"
# O script não tem sufixo .py: o loader explícito faz o spec_from_file_location aceitá-lo.
loader = importlib.machinery.SourceFileLoader("sway_place", str(SCRIPT))
spec = importlib.util.spec_from_file_location("sway_place", SCRIPT, loader=loader)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def output(name, x, y=0, active=True):
    return {"name": name, "active": active, "rect": {"x": x, "y": y, "width": 1920, "height": 1080}}


def window(**extra):
    con = {"id": 10, "app_id": "ghostty", "pid": 1234, "type": "con"}
    con.update(extra)
    return con


def tree(output_name, nodes=(), floating=()):
    return {
        "type": "root",
        "nodes": [
            {
                "type": "output",
                "name": output_name,
                "nodes": list(nodes),
                "floating_nodes": list(floating),
            }
        ],
    }


class IsFirefoxTests(unittest.TestCase):
    def test_app_id_firefox(self):
        self.assertTrue(mod.is_firefox({"app_id": "firefox"}))

    def test_class_firefox(self):
        for cls in ("Firefox", "firefox"):
            with self.subTest(cls=cls):
                self.assertTrue(mod.is_firefox({"window_properties": {"class": cls}}))

    def test_app_comum_nao_e_firefox(self):
        self.assertFalse(mod.is_firefox({"app_id": "ghostty"}))


class ShouldPlaceTests(unittest.TestCase):
    def test_janela_normal(self):
        self.assertTrue(mod.should_place(window()))

    def test_dialog_nao_move(self):
        self.assertFalse(mod.should_place(window(window_type="dialog")))

    def test_flutuante_nao_move(self):
        for floating in ("user_on", "auto_on"):
            with self.subTest(floating=floating):
                self.assertFalse(mod.should_place(window(floating=floating)))

    def test_firefox_sempre_move(self):
        self.assertTrue(mod.should_place(window(app_id="firefox", window_type="dialog")))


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
    def test_output_e_floating_nodes(self):
        con = window(id=1, pid=100)
        floating = window(id=2, pid=200, app_id="firefox")
        root = tree("DP-1", nodes=[con], floating=[floating])

        pairs = list(mod.walk(root))

        self.assertEqual(pairs, [(con, "DP-1"), (floating, "DP-1")])

    def test_con_sem_pid_e_ignorado(self):
        root = tree("DP-1", nodes=[{"type": "con", "id": 3}])
        self.assertEqual(list(mod.walk(root)), [])


class HandleWindowTests(unittest.TestCase):
    SIDES = ("esquerda", "direita")

    def event(self, change="new", **extra):
        return {"change": change, "container": window(**extra)}

    def test_change_diferente_de_new_nao_move(self):
        with mock.patch.object(mod, "move_to") as move_to, \
                mock.patch.object(mod, "find_output") as find_output:
            mod.handle_window(self.event(change="focus"), self.SIDES)
        move_to.assert_not_called()
        find_output.assert_not_called()

    def test_firefox_vai_para_direita(self):
        with mock.patch.object(mod, "find_output", return_value="esquerda"), \
                mock.patch.object(mod, "move_to", return_value=True) as move_to:
            mod.handle_window(self.event(app_id="firefox"), self.SIDES)
        move_to.assert_called_once_with(10, "direita")

    def test_app_comum_vai_para_esquerda(self):
        with mock.patch.object(mod, "find_output", return_value="direita"), \
                mock.patch.object(mod, "move_to", return_value=True) as move_to:
            mod.handle_window(self.event(app_id="ghostty"), self.SIDES)
        move_to.assert_called_once_with(10, "esquerda")

    def test_dialog_nao_move(self):
        with mock.patch.object(mod, "find_output") as find_output, \
                mock.patch.object(mod, "move_to") as move_to:
            mod.handle_window(self.event(window_type="dialog"), self.SIDES)
        move_to.assert_not_called()
        find_output.assert_not_called()

    def test_ja_esta_no_lado_nao_move(self):
        with mock.patch.object(mod, "find_output", return_value="esquerda"), \
                mock.patch.object(mod, "move_to") as move_to:
            mod.handle_window(self.event(app_id="ghostty"), self.SIDES)
        move_to.assert_not_called()


if __name__ == "__main__":
    unittest.main()
