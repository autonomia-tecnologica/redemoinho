"""Testes do sway-desktop, sem tocar no Sway de verdade.

Rode com: python3 -m unittest discover -s dotfiles/home/.local/bin/tests
"""

from __future__ import annotations

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import subprocess
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "sway-desktop"
# O script não tem sufixo .py: o loader explícito faz o spec_from_file_location aceitá-lo.
loader = importlib.machinery.SourceFileLoader("sway_desktop", str(SCRIPT))
spec = importlib.util.spec_from_file_location("sway_desktop", SCRIPT, loader=loader)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def completed(stdout="", returncode=0, stderr=""):
    return subprocess.CompletedProcess(
        args=["swaymsg"], returncode=returncode, stdout=stdout, stderr=stderr
    )


def workspaces(*names, focused=0):
    payload = [
        {"name": name, "focused": index == focused}
        for index, name in enumerate(names)
    ]
    return completed(json.dumps(payload))


class ToggleDesktopTests(unittest.TestCase):
    def test_focado_normal_vai_para_o_desktop(self):
        with mock.patch.object(mod.subprocess, "run") as run:
            run.side_effect = [workspaces("1", "2", focused=0), completed()]
            self.assertEqual(mod.main(), 0)

        self.assertEqual(run.call_count, 2)
        run.assert_any_call(
            ["swaymsg", "-t", "get_workspaces", "-r"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(run.call_args_list[1].args[0], ["swaymsg", "workspace", "desktop"])

    def test_focado_no_desktop_volta_ao_anterior(self):
        with mock.patch.object(mod.subprocess, "run") as run:
            run.side_effect = [workspaces("1", "desktop", focused=1), completed()]
            self.assertEqual(mod.main(), 0)

        self.assertEqual(
            run.call_args_list[1].args[0], ["swaymsg", "workspace", "back_and_forth"]
        )

    def test_swaymsg_com_erro_retorna_1(self):
        stderr = io.StringIO()
        with mock.patch.object(mod.subprocess, "run") as run, \
                contextlib.redirect_stderr(stderr):
            run.return_value = completed(returncode=1, stderr="sem ipc")
            self.assertEqual(mod.main(), 1)

        self.assertEqual(run.call_count, 1)
        self.assertIn("erro", stderr.getvalue())

    def test_json_invalido_retorna_1(self):
        stderr = io.StringIO()
        with mock.patch.object(mod.subprocess, "run") as run, \
                contextlib.redirect_stderr(stderr):
            run.return_value = completed(stdout="não é json")
            self.assertEqual(mod.main(), 1)

        self.assertEqual(run.call_count, 1)
        self.assertIn("JSON", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
