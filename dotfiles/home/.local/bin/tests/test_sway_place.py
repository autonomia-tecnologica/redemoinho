"""Testes das decisões do sway-place, sem tocar no Sway de verdade.

Rode com: python3 -m unittest discover -s dotfiles/home/.local/bin/tests
"""

from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "sway-place"
# O script não tem sufixo .py: o loader explícito faz o spec_from_file_location aceitá-lo.
loader = importlib.machinery.SourceFileLoader("sway_place", str(SCRIPT))
spec = importlib.util.spec_from_file_location("sway_place", SCRIPT, loader=loader)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

ROOT = Path(__file__).resolve().parents[5]
SWAY_CONF = ROOT / "dotfiles/home/.config/sway/redemoinho-sway.conf"
WAYBAR_CONF = ROOT / "dotfiles/home/.config/waybar/config.jsonc"
SIDES = ("esquerda", "direita")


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


class IsVmViewerTests(unittest.TestCase):
    def test_app_id_remote_viewer(self):
        self.assertTrue(mod.is_vm_viewer({"app_id": "remote-viewer"}))

    def test_app_id_virt_viewer(self):
        self.assertTrue(mod.is_vm_viewer({"app_id": "virt-viewer"}))

    def test_class_com_maiusculas(self):
        for cls in ("Remote-viewer", "VIRT-VIEWER", "Remote-Viewer"):
            with self.subTest(cls=cls):
                self.assertTrue(mod.is_vm_viewer({"window_properties": {"class": cls}}))

    def test_app_id_com_maiusculas(self):
        self.assertTrue(mod.is_vm_viewer({"app_id": "Remote-Viewer"}))

    def test_nomes_parecidos_nao_sao_viewer(self):
        for nome in ("viewer", "remoteviewer", "virt-viewer-helper", "firefox", "ghostty"):
            with self.subTest(nome=nome):
                self.assertFalse(mod.is_vm_viewer({"app_id": nome}))


class IsThunderbirdTests(unittest.TestCase):
    def test_app_id_thunderbird(self):
        self.assertTrue(mod.is_thunderbird({"app_id": "thunderbird"}))

    def test_app_id_com_maiusculas(self):
        for app_id in ("Thunderbird", "THUNDERBIRD"):
            with self.subTest(app_id=app_id):
                self.assertTrue(mod.is_thunderbird({"app_id": app_id}))

    def test_app_id_wayland_org_mozilla(self):
        for app_id in ("org.mozilla.Thunderbird", "ORG.MOZILLA.THUNDERBIRD",
                       "org.mozilla.thunderbird"):
            with self.subTest(app_id=app_id):
                self.assertTrue(mod.is_thunderbird({"app_id": app_id}))

    def test_class_thunderbird(self):
        for cls in ("Thunderbird", "thunderbird", "THUNDERBIRD"):
            with self.subTest(cls=cls):
                self.assertTrue(mod.is_thunderbird({"window_properties": {"class": cls}}))

    def test_class_no_topo_do_container(self):
        self.assertTrue(mod.is_thunderbird({"class": "Thunderbird"}))

    def test_nomes_parecidos_nao_sao_thunderbird(self):
        for nome in ("thunderbird-helper", "thunderbird-bin", "thunder", "firefox", "ghostty"):
            with self.subTest(nome=nome):
                self.assertFalse(mod.is_thunderbird({"app_id": nome}))
                self.assertFalse(
                    mod.is_thunderbird({"window_properties": {"class": nome}})
                )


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

    def test_thunderbird_normal_move(self):
        self.assertTrue(mod.should_place(window(app_id="thunderbird")))

    def test_thunderbird_dialog_nao_move(self):
        for extra in ({"window_type": "dialog"}, {"window_type": "popup"},
                      {"floating": "user_on"}, {"floating": "auto_on"}):
            with self.subTest(extra=extra):
                self.assertFalse(mod.should_place(window(app_id="thunderbird", **extra)))

    def test_viewer_sempre_move(self):
        for extra in (
            {"window_type": "dialog"},
            {"window_type": "popup"},
            {"floating": "user_on"},
            {"floating": "auto_on"},
        ):
            for key in ("app_id", "class"):
                con = window(app_id="remote-viewer", **extra) if key == "app_id" else \
                    window(window_properties={"class": "Virt-Viewer"}, **extra)
                with self.subTest(key=key, extra=extra):
                    self.assertTrue(mod.should_place(con))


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


class FakeSway:
    """Sway de mentira com uma janela (con_id 10), para o daemon rodar de ponta a ponta.

    Como o Sway real: a janela nova nasce no workspace focado; `move container to
    workspace` não muda o foco nem o workspace visível; `workspace N` mostra N no
    output dele e foca; `[con_id] focus` foca a janela e mostra o workspace dela.
    Janela fora dos workspaces visíveis fica escondida (e urgente, a barra pisca).
    """

    CON_ID = 10

    def __init__(self, focused, workspaces, visible, con_ws):
        self.focused = focused
        self.workspaces = dict(workspaces)  # nome -> output
        self.visible = dict(visible)        # output -> workspace visível
        self.con_ws = con_ws
        self.con_out = self.workspaces[con_ws]

    @property
    def con_visible(self):
        return self.con_ws in self.visible.values()

    def _switch(self, name):
        output = self.workspaces.setdefault(name, "esquerda")
        self.visible[output] = name
        self.focused = name

    def _tree(self):
        outputs = []
        for output in ("esquerda", "direita"):
            nodes = []
            for name, owner in self.workspaces.items():
                if owner != output:
                    continue
                con = [{"id": self.CON_ID, "app_id": "ghostty", "pid": 1234, "type": "con"}]
                nodes.append(
                    {"type": "workspace", "name": name,
                     "nodes": con if name == self.con_ws else []}
                )
            outputs.append({"type": "output", "name": output, "nodes": nodes})
        return {"type": "root", "nodes": outputs}

    def _query(self, what):
        if what == "get_outputs":
            return [output("esquerda", 0), output("direita", 1920)]
        if what == "get_workspaces":
            return [
                {"name": name, "output": owner, "focused": name == self.focused,
                 "visible": self.visible.get(owner) == name}
                for name, owner in self.workspaces.items()
            ]
        if what == "get_tree":
            return self._tree()
        raise AssertionError(f"consulta não prevista: {what}")

    def __call__(self, args, timeout=5):
        if args[0] == "-t":
            return json.dumps(self._query(args[1]))
        if args[0] == "workspace":
            self._switch(args[1])
            return ""
        match = re.fullmatch(r"\[con_id=(\d+)\] (.*)", args[0])
        if not match or int(match.group(1)) != self.CON_ID:
            raise AssertionError(f"comando não previsto: {args}")
        command = match.group(2)
        if command.startswith("move container to output "):
            self.con_out = command.rsplit(" ", 1)[1]
        elif command.startswith("move container to workspace "):
            name = command.rsplit(" ", 1)[1]
            self.workspaces.setdefault(name, self.con_out)
            self.con_ws = name
        elif command == "focus":
            self._switch(self.con_ws)
        else:
            raise AssertionError(f"comando não previsto: {command}")
        return ""


class AbrePosicionaEFocaTests(unittest.TestCase):
    """Abre, move e foca: a janela nova tem de cair no workspace que a pessoa vê."""

    def abre(self, sway, **con):
        event = {"change": "new", "container": {"id": FakeSway.CON_ID, "pid": 1234, "type": "con", **con}}
        with mock.patch.object(mod, "swaymsg", side_effect=sway):
            mod.handle_window(event, SIDES)

    def test_terminal_abre_no_workspace_da_esquerda_e_ganha_foco(self):
        sway = FakeSway(
            focused="2",
            workspaces={"1": "esquerda", "2": "esquerda", "6": "direita"},
            visible={"esquerda": "2", "direita": "6"},
            con_ws="2",
        )
        self.abre(sway, app_id="ghostty")

        self.assertEqual(sway.con_ws, "1")
        self.assertTrue(sway.con_visible, "a janela ficou escondida e urgente")
        self.assertEqual(sway.focused, "1")

    def test_firefox_sem_workspace_direito_cria_no_monitor_direito_e_ganha_foco(self):
        sway = FakeSway(
            focused="2",
            workspaces={"2": "esquerda", "7": "direita"},
            visible={"esquerda": "2", "direita": "7"},
            con_ws="2",
        )
        self.abre(sway, app_id="firefox")

        self.assertEqual(sway.con_out, "direita")
        self.assertEqual(sway.con_ws, "6")
        self.assertTrue(sway.con_visible, "a janela ficou escondida e urgente")
        self.assertEqual(sway.focused, "6")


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


class ConfigTests(unittest.TestCase):
    def test_conf_declara_cinco_atalhos_por_monitor(self):
        text = SWAY_CONF.read_text(encoding="utf-8")

        workspace = re.findall(
            r"^bindsym \$mod\+([1-5]) exec ~/\.local/bin/sway-place workspace \1$",
            text,
            re.MULTILINE,
        )
        move = re.findall(
            r"^bindsym \$mod\+Shift\+([1-5]) exec ~/\.local/bin/sway-place move \1$",
            text,
            re.MULTILINE,
        )

        self.assertEqual(workspace, ["1", "2", "3", "4", "5"])
        self.assertEqual(move, ["1", "2", "3", "4", "5"])

    def test_mapa_app_para_workspace_esta_no_config(self):
        apps, slot = mod.parse_layout(SWAY_CONF.read_text(encoding="utf-8"))

        self.assertEqual(slot, 1)
        self.assertEqual(apps["firefox"], ("right", 1))
        self.assertEqual(apps["com.mitchellh.ghostty"], ("left", 1))
        self.assertEqual(apps["remote-viewer"], ("right", 2))
        self.assertEqual(apps["org.mozilla.thunderbird"], ("right", 3))

    def test_waybar_mostra_so_a_workspace_do_output(self):
        text = WAYBAR_CONF.read_text(encoding="utf-8")

        self.assertIn('"all-outputs": false', text)


if __name__ == "__main__":
    unittest.main()
