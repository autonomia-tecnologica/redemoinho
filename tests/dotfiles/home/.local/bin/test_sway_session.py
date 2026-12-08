"""Testes do sway-session, sem tocar no Sway de verdade.

Rode com: python3 -m unittest discover -s tests/dotfiles/home/.local/bin
"""

from __future__ import annotations

import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[5]
SCRIPT = ROOT / "dotfiles/home/.local/bin/sway-session"
# O script não tem sufixo .py: o loader explícito faz o spec_from_file_location aceitá-lo.
loader = importlib.machinery.SourceFileLoader("sway_session", str(SCRIPT))
spec = importlib.util.spec_from_file_location("sway_session", SCRIPT, loader=loader)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def window(**extra):
    con = {
        "type": "con",
        "id": 10,
        "pid": 4242,
        "app_id": "ghostty",
        "name": "term",
        "rect": {"x": 0, "y": 0, "width": 800, "height": 600},
    }
    con.update(extra)
    return con


def tree(*nodes):
    return {
        "type": "root",
        "nodes": [
            {
                "type": "output",
                "name": "DP-1",
                "nodes": [
                    {
                        "type": "workspace",
                        "name": "1",
                        "nodes": list(nodes),
                    }
                ],
            }
        ],
    }


def event_line(payload):
    return json.dumps(payload) + "\n"


class ParseEventsTests(unittest.TestCase):
    def test_window_close(self):
        payload = {"change": "close", "container": {"id": 10}}
        events, remainder = mod.parse_events("", event_line(payload))

        self.assertEqual(events, [payload])
        self.assertEqual(remainder, "")

    def test_window_new(self):
        payload = {"change": "new", "container": {"id": 10}}
        events, remainder = mod.parse_events("", event_line(payload))

        self.assertEqual(events, [payload])
        self.assertEqual(remainder, "")

    def test_shutdown(self):
        events, _remainder = mod.parse_events("", event_line({"change": "exit"}))
        self.assertTrue(mod.is_shutdown(events[0]))

    def test_varios_eventos_e_linhas_vazias(self):
        workspace = {"change": "focus", "old": {"name": "1"}, "current": {"name": "2"}}
        window = {"change": "new", "container": {"id": 10}}
        chunk = event_line(workspace) + "\n" + event_line(window)

        events, remainder = mod.parse_events("", chunk)

        self.assertEqual(events, [workspace, window])
        self.assertEqual(remainder, "")

    def test_linha_parcial_fica_no_buffer(self):
        first = '{"change":"new","container":{"id":10}}\n{"change":"focus","cont'
        events, remainder = mod.parse_events("", first)

        self.assertEqual(events, [{"change": "new", "container": {"id": 10}}])
        self.assertEqual(remainder, '{"change":"focus","cont')

        events, remainder = mod.parse_events(remainder, 'ainer":{"id":10}}\n')

        self.assertEqual(events, [{"change": "focus", "container": {"id": 10}}])
        self.assertEqual(remainder, "")

    def test_linha_invalida_e_ignorada(self):
        events, remainder = mod.parse_events("", "não é json\n")
        self.assertEqual(events, [])
        self.assertEqual(remainder, "")


class EventSaveTriggerTests(unittest.TestCase):
    def window(self, change):
        return {"change": change, "container": {"id": 10}}

    def workspace(self, change):
        return {"change": change, "old": {"name": "1"}, "current": {"name": "2"}}

    def test_close_e_detectado_pela_forma_sem_type(self):
        self.assertTrue(mod.is_window_close(self.window("close")))
        # O payload real não tem `type`; não dependa dele.
        self.assertFalse(
            mod.is_window_close({"type": "window", "change": "close"})
        )

    def test_new_nao_e_close(self):
        self.assertFalse(mod.is_window_close(self.window("new")))

    def test_lote_close_mais_focus_nao_gera_save(self):
        events = [self.window("close"), self.window("focus"), self.window("title")]
        self.assertFalse(mod.batch_triggers_save(events))

    def test_lote_com_close_e_new_ignora_tudo(self):
        events = [self.window("close"), self.window("new")]
        self.assertFalse(mod.batch_triggers_save(events))

    def test_lote_new_gera_save(self):
        self.assertTrue(mod.batch_triggers_save([self.window("new")]))

    def test_lote_move_gera_save(self):
        self.assertTrue(mod.batch_triggers_save([self.window("move")]))

    def test_focus_sozinho_nao_gera_save(self):
        self.assertFalse(mod.batch_triggers_save([self.window("focus")]))

    def test_workspace_empty_nao_gera_save(self):
        self.assertFalse(mod.batch_triggers_save([self.workspace("empty")]))

    def test_workspace_focus_gera_save(self):
        self.assertTrue(mod.batch_triggers_save([self.workspace("focus")]))

    def test_shutdown_nao_gera_save(self):
        self.assertFalse(mod.batch_triggers_save([{"change": "exit"}]))


class SubscribeEofTests(unittest.TestCase):
    def test_sem_sway_nao_grava_snapshot_parcial(self):
        with mock.patch.object(mod, "get_tree", side_effect=RuntimeError("sumiu")), \
                mock.patch.object(mod, "guarded_save") as guarded_save:
            self.assertIsNone(mod.save_on_subscribe_eof())

        guarded_save.assert_not_called()

    def test_sway_vivo_salva_protegido(self):
        with mock.patch.object(mod, "get_tree", return_value={}), \
                mock.patch.object(mod, "guarded_save", return_value=True) as guarded_save:
            self.assertTrue(mod.save_on_subscribe_eof())

        guarded_save.assert_called_once_with(0, protect_empty=True)

    def test_restore_ativo_mantem_save_pendente(self):
        with mock.patch.object(mod, "get_tree", return_value={}), \
                mock.patch.object(mod, "guarded_save", return_value=False):
            self.assertFalse(mod.save_on_subscribe_eof())


class SaveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = mock.patch.dict(os.environ, {"XDG_STATE_HOME": self.tmp.name})
        env.start()
        self.addCleanup(env.stop)

    def write_session(self, payload):
        mod.ensure_state_dir()
        mod.atomic_write_json(mod.session_file(), payload)

    def test_protect_empty_nao_apaga_snapshot_com_janelas(self):
        previous = {
            "version": mod.STATE_VERSION,
            "windows": [{"app_id": "ghostty", "workspace": "1"}],
        }
        self.write_session(previous)

        with mock.patch.object(mod, "get_tree", return_value=tree()), \
                mock.patch.object(mod, "focused_workspace_name", return_value="1"):
            self.assertEqual(mod.save(quiet=True, protect_empty=True), 0)

        data = mod.load_session()
        self.assertEqual(data["windows"], previous["windows"])

    def test_save_grava_version_windows_e_foco(self):
        con = window()
        with mock.patch.object(mod, "get_tree", return_value=tree(con)), \
                mock.patch.object(mod, "focused_workspace_name", return_value="1"), \
                mock.patch.object(mod, "process_alive", return_value=True), \
                mock.patch.object(mod, "read_cmdline", return_value=["ghostty"]), \
                mock.patch.object(mod, "read_cwd", return_value="/tmp"):
            self.assertEqual(mod.save(quiet=True), 0)

        data = mod.load_session()
        self.assertEqual(data["version"], mod.STATE_VERSION)
        self.assertEqual(data["focused_workspace"], "1")
        self.assertEqual(len(data["windows"]), 1)
        self.assertEqual(data["windows"][0]["workspace"], "1")
        self.assertEqual(data["windows"][0]["cmdline"], ["ghostty"])

    def test_arvore_sem_janelas_elegiveis_gera_lista_vazia(self):
        # pid 0: não é uma janela de trabalho, então não entra no snapshot.
        con = window(pid=0)
        with mock.patch.object(mod, "get_tree", return_value=tree(con)), \
                mock.patch.object(mod, "focused_workspace_name", return_value="1"):
            self.assertEqual(mod.save(quiet=True), 0)

        data = mod.load_session()
        self.assertEqual(data["windows"], [])


class LaunchWinTests(unittest.TestCase):
    """O launch move a janela para o workspace salvo depois que ela mapeia."""

    def setUp(self):
        self.node = {"id": 42, "name": "term", "app_id": "ghostty"}

    def completed(self, returncode=0, stderr=""):
        return subprocess.CompletedProcess([], returncode, "", stderr)

    def test_launch_move_para_o_workspace(self):
        entry = {"app_id": "ghostty", "cmdline": ["ghostty"], "workspace": "2"}
        with mock.patch.object(mod, "snapshot_window_ids", return_value=set()), \
                mock.patch.object(mod, "wait_for_window", return_value=self.node), \
                mock.patch.object(mod.time, "sleep"), \
                mock.patch.object(mod, "run_swaymsg", return_value=self.completed()) as run:
            self.assertTrue(mod.launch(entry, ["ghostty"], False, workspace="2"))

        commands = [call.args[0] for call in run.call_args_list]
        self.assertIn(["exec", "--", "ghostty"], commands)
        self.assertIn(["[con_id=42] move container to workspace 2"], commands)

    def test_launch_sem_workspace_nao_move(self):
        entry = {"app_id": "ghostty", "cmdline": ["ghostty"]}
        with mock.patch.object(mod, "snapshot_window_ids", return_value=set()), \
                mock.patch.object(mod, "wait_for_window", return_value=self.node), \
                mock.patch.object(mod, "run_swaymsg", return_value=self.completed()) as run:
            self.assertTrue(mod.launch(entry, ["ghostty"], False))

        commands = [call.args[0] for call in run.call_args_list]
        self.assertEqual(commands, [["exec", "--", "ghostty"]])

    def test_dry_run_nao_executa(self):
        entry = {"app_id": "ghostty", "cmdline": ["ghostty"]}
        with mock.patch.object(mod, "run_swaymsg") as run:
            self.assertTrue(mod.launch(entry, ["ghostty"], True, workspace="2"))

        run.assert_not_called()


class RestoreOutputsTests(unittest.TestCase):
    def tree(self, *outputs):
        return {"type": "root", "nodes": list(outputs)}

    def output(self, name, x):
        return {
            "type": "output",
            "name": name,
            "active": True,
            "rect": {"x": x, "y": 0, "width": 1920, "height": 1080},
            "nodes": [],
        }

    def test_dois_outputs_pelo_x(self):
        root = self.tree(self.output("DP-1", 1920), self.output("DP-2", 0))
        with mock.patch.object(mod, "get_tree", return_value=root):
            self.assertEqual(mod.restore_outputs(), ("DP-2", "DP-1"))

    def test_um_output_so(self):
        with mock.patch.object(mod, "get_tree", return_value=self.tree(self.output("Virtual-1", 0))):
            self.assertEqual(mod.restore_outputs(), ("Virtual-1", None))

    def test_sem_output_ativo(self):
        with mock.patch.object(mod, "get_tree", return_value=self.tree()):
            self.assertEqual(mod.restore_outputs(), (None, None))

    def test_sway_fora_nao_quebra(self):
        with mock.patch.object(mod, "get_tree", side_effect=RuntimeError("sumiu")):
            self.assertEqual(mod.restore_outputs(), (None, None))


class RestoreEntriesTests(unittest.TestCase):
    def entry(self, app_id, workspace, side):
        return {
            "app_id": app_id,
            "class": None,
            "title": app_id,
            "cmdline": [app_id],
            "workspace": workspace,
            "side": side,
        }

    def completed(self):
        return subprocess.CompletedProcess([], 0, "", "")

    def test_restore_agrupa_por_workspace_e_passa_o_workspace_ao_launch(self):
        terminal = self.entry("ghostty", "2", "left")
        browser = self.entry("firefox", "6", "right")
        with mock.patch.object(mod, "run_swaymsg", return_value=self.completed()) as run, \
                mock.patch.object(mod, "restore_outputs", return_value=("DP-2", "DP-1")), \
                mock.patch.object(mod, "skip_reason", return_value=None), \
                mock.patch.object(mod, "launch", return_value=True) as launch:
            self.assertEqual(
                mod._restore_entries([terminal, browser], None, False), 0
            )

        launch.assert_any_call(terminal, ["ghostty"], False, workspace="2")
        launch.assert_any_call(browser, ["firefox"], False, workspace="6")
        commands = [call.args[0] for call in run.call_args_list]
        self.assertIn(["workspace", "2"], commands)
        self.assertIn(["move", "workspace", "to", "output", "DP-2"], commands)
        self.assertIn(["workspace", "6"], commands)
        self.assertIn(["move", "workspace", "to", "output", "DP-1"], commands)

    def test_sem_lado_usa_o_numero_do_workspace(self):
        # Snapshot antigo: workspace 6 sem lado; 6..10 é o monitor direito.
        browser = self.entry("firefox", "6", None)
        with mock.patch.object(mod, "run_swaymsg", return_value=self.completed()) as run, \
                mock.patch.object(mod, "restore_outputs", return_value=("DP-2", "DP-1")), \
                mock.patch.object(mod, "launch", return_value=True):
            mod._restore_entries([browser], None, False)

        commands = [call.args[0] for call in run.call_args_list]
        self.assertIn(["move", "workspace", "to", "output", "DP-1"], commands)

    def test_com_um_output_nao_move_workspace(self):
        browser = self.entry("firefox", "6", "right")
        with mock.patch.object(mod, "run_swaymsg", return_value=self.completed()) as run, \
                mock.patch.object(mod, "restore_outputs", return_value=("Virtual-1", None)), \
                mock.patch.object(mod, "launch", return_value=True):
            mod._restore_entries([browser], None, False)

        commands = [call.args[0] for call in run.call_args_list]
        self.assertNotIn(
            ["move", "workspace", "to", "output", "None"], commands
        )
        self.assertFalse(
            any(command[:3] == ["move", "workspace", "to"] for command in commands)
        )

    def test_dry_run_lista_o_workspace(self):
        terminal = self.entry("ghostty", "2", "left")
        with mock.patch.object(mod, "run_swaymsg") as run, \
                mock.patch.object(mod, "restore_outputs", return_value=("DP-2", "DP-1")), \
                mock.patch.object(mod, "skip_reason", return_value=None), \
                mock.patch.object(mod, "launch", return_value=True) as launch, \
                mock.patch("sys.stdout", new_callable=io.StringIO) as stdout:
            mod._restore_entries([terminal], None, True)

        run.assert_not_called()
        launch.assert_called_once_with(terminal, ["ghostty"], True, workspace="2")
        self.assertIn("workspace 2", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
