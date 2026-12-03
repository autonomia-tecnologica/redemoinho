"""sway-place: abrir uma janela de verdade (Sway de mentira) e ver se ela cai onde a pessoa olha."""

from __future__ import annotations

import json
import re
import unittest
from unittest import mock

from sway_place_helpers import SIDES, mod, output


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
