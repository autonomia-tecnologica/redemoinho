"""Testes sem root do transporte QMP (servidor falso).

Uma sessão QMP manda a lista fechada de comandos, ignora eventos, respeita as pausas e vira
`LibError` quando o socket some ou o QEMU recusa.
"""
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
TOOL = REPO / "tools" / "desktop" / "redemoinho-cli" / "vm"
sys.path.insert(0, str(TOOL))
import redemoinho_vm_lib as lib  # noqa: E402



class QmpFalso:
    """Servidor QMP de mentira num socket unix: greeting, capabilities e respostas por comando.

    Aceita mais de uma conexão (cada `qmp_send`/CLI abre a sua) e guarda tudo o que recebeu.
    """

    def __init__(self, path, reply):
        # dict com a resposta a cada comando, ou lista de respostas (uma por comando, na ordem)
        self.path = path
        self.reply = reply
        self.seen = []  # nome de cada comando recebido
        self.seen_full = []  # a mensagem JSON inteira (para conferir os argumentos)
        self.srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.srv.bind(path)
        self.srv.listen(1)
        self.srv.settimeout(0.2)
        self._closed = False
        self.th = threading.Thread(target=self._serve, daemon=True)
        self.th.start()

    def _reply_for(self, index):
        if isinstance(self.reply, list):
            return self.reply[index] if index < len(self.reply) else {"return": {}}
        return self.reply

    def _serve(self):
        while not self._closed:
            try:
                conn, _ = self.srv.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            with conn:
                f = conn.makefile("rwb")
                f.write(b'{"QMP": {"version": {}, "capabilities": []}}\n')
                f.flush()
                f.readline()  # qmp_capabilities
                f.write(b'{"return": {}}\n')
                f.flush()
                while True:
                    line = f.readline()
                    if not line:
                        break
                    message = json.loads(line)
                    self.seen.append(message["execute"])
                    self.seen_full.append(message)
                    # evento antes da resposta: deve ser pulado
                    f.write(b'{"event": "SHUTDOWN", "data": {}}\n')
                    f.write((json.dumps(self._reply_for(len(self.seen) - 1)) + "\n").encode())
                    f.flush()

    def close(self):
        self._closed = True
        self.th.join(2)
        self.srv.close()


class Qmp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="qmp")  # caminho curto: limite de 107 bytes do socket
        self.path = str(Path(self.dir) / "q.sock")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_lista_fechada(self):
        self.assertEqual(json.loads(lib.qmp_request("system_powerdown")), {"execute": "system_powerdown"})
        self.assertEqual(json.loads(lib.qmp_request("quit")), {"execute": "quit"})
        for bad in ("stop", "cont", "system_powerdown; quit", "", "human-monitor-command"):
            with self.assertRaises(lib.LibError, msg=bad):
                lib.qmp_request(bad)

    def test_estruturados_nao_passam_pelo_qmp_request(self):
        for cmd in ("input-send-event", "send-key"):
            self.assertIn(cmd, lib.QMP_COMMANDS)
            with self.assertRaises(lib.LibError, msg=cmd):
                lib.qmp_request(cmd)

    def test_screendump_com_filename(self):
        request = json.loads(lib.qmp_request("screendump", "/run/user/1000/redemoinho-vm/x.ppm"))
        self.assertEqual(request, {"execute": "screendump",
                                   "arguments": {"filename": "/run/user/1000/redemoinho-vm/x.ppm"}})

    def test_screendump_sem_filename_ou_com_caminho_ruim_recusa(self):
        for bad in (None, "relativo.ppm", "/a/b.png", "/a/../b.ppm", "/a,b.ppm"):
            with self.assertRaises(lib.LibError, msg=repr(bad)):
                lib.qmp_request("screendump", bad)

    def test_argumento_so_vale_para_screendump(self):
        for cmd in ("system_powerdown", "quit"):
            with self.assertRaises(lib.LibError, msg=cmd):
                lib.qmp_request(cmd, "/run/user/1000/redemoinho-vm/x.ppm")

    def test_screendump_pelo_qmp_falso(self):
        fake = QmpFalso(self.path, {"return": {}})
        try:
            reply = lib.qmp_run(self.path, "screendump", "/run/user/1000/redemoinho-vm/x.ppm", timeout=5)
        finally:
            fake.close()
        self.assertEqual(reply, {"return": {}})
        self.assertEqual(fake.seen, ["screendump"])
        self.assertEqual(fake.seen_full[0]["arguments"], {"filename": "/run/user/1000/redemoinho-vm/x.ppm"})

    def test_manda_comando_e_pula_evento(self):
        fake = QmpFalso(self.path, {"return": {}})
        try:
            reply = lib.qmp_run(self.path, "system_powerdown", timeout=5)
        finally:
            fake.close()
        self.assertEqual(reply, {"return": {}})
        self.assertEqual(fake.seen, ["system_powerdown"])

    def test_erro_do_qmp_vira_liberror(self):
        fake = QmpFalso(self.path, {"error": {"class": "GenericError", "desc": "nope"}})
        try:
            with self.assertRaises(lib.LibError) as cm:
                lib.qmp_run(self.path, "quit", timeout=5)
        finally:
            fake.close()
        self.assertIn("nope", str(cm.exception))

    def test_socket_ausente_vira_liberror(self):
        with self.assertRaises(lib.LibError):
            lib.qmp_run(self.path, "quit", timeout=2)
        with self.assertRaises(lib.LibError):
            lib.qmp_send(self.path, [lib.key_message("a")], timeout=2)

    def test_pointer_e_key_pelo_qmp_falso(self):
        fake = QmpFalso(self.path, {"return": {}})
        messages, pauses = lib.pointer_plan("click", 100, 200, "1280x720", "right")
        try:
            with mock.patch.object(lib.time, "sleep") as sleep:
                replies = lib.qmp_send(self.path, messages + [
                    lib.key_message("ctrl+c"),
                    lib.key_message("super+return"),
                ], timeout=5, pauses=pauses)
        finally:
            fake.close()
        self.assertEqual(replies, [{"return": {}}] * 5)
        self.assertEqual(fake.seen, ["input-send-event"] * 3 + ["send-key", "send-key"])
        # o up (terceira mensagem) espera o hold; as outras não esperam
        sleep.assert_called_once_with(lib.CLICK_HOLD_MS)
        click_down = fake.seen_full[1]["arguments"]["events"]
        self.assertEqual(click_down,
                         [{"type": "btn", "data": {"down": True, "button": "right"}}])
        click_up = fake.seen_full[2]["arguments"]["events"]
        self.assertEqual(click_up,
                         [{"type": "btn", "data": {"down": False, "button": "right"}}])
        self.assertEqual([k["data"] for k in fake.seen_full[3]["arguments"]["keys"]],
                         ["ctrl", "c"])
        self.assertEqual([k["data"] for k in fake.seen_full[4]["arguments"]["keys"]],
                         ["meta_l", "ret"])

    def test_type_pelo_qmp_falso_uma_mensagem_por_char(self):
        fake = QmpFalso(self.path, {"return": {}})
        try:
            lib.qmp_send(self.path, lib.type_messages("Oi!"), timeout=5)
        finally:
            fake.close()
        self.assertEqual(fake.seen, ["send-key", "send-key", "send-key"])
        sent = [[k["data"] for k in m["arguments"]["keys"]] for m in fake.seen_full]
        self.assertEqual(sent, [["shift", "o"], ["i"], ["shift", "1"]])
        self.assertTrue(all(m["arguments"]["hold-time"] == lib.TYPE_HOLD_MS
                            for m in fake.seen_full))

    def test_cli_type_layout_br_pelo_qmp_falso(self):
        lib_path = str(TOOL / "redemoinho_vm_lib.py")
        fake = QmpFalso(self.path, {"return": {}})
        try:
            r = subprocess.run([sys.executable, "-I", lib_path, "type", "--sock", self.path,
                                "--layout", "br", "--text", "/'\"|~^_"],
                               capture_output=True)
        finally:
            fake.close()
        self.assertEqual(r.returncode, 0, msg=r.stderr)
        sent = [[k["data"] for k in m["arguments"]["keys"]] for m in fake.seen_full]
        self.assertEqual(sent, [
            ["ro"], ["grave_accent"], ["shift", "grave_accent"], ["shift", "less"],
            ["apostrophe"], ["spc"], ["shift", "apostrophe"], ["spc"], ["shift", "minus"],
        ])

    def test_cli_type_layout_invalido_e_recusado(self):
        lib_path = str(TOOL / "redemoinho_vm_lib.py")
        r = subprocess.run([sys.executable, "-I", lib_path, "type", "--sock", self.path,
                            "--layout", "xx", "--text", "a"], capture_output=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn(b"--layout", r.stderr)

    def test_erro_no_meio_da_sequencia_para(self):
        fake = QmpFalso(self.path, [{"return": {}},
                                    {"error": {"class": "GenericError", "desc": "nope"}}])
        try:
            with self.assertRaises(lib.LibError) as cm:
                lib.qmp_send(self.path, [lib.key_message("a"), lib.key_message("b"),
                                         lib.key_message("c")], timeout=5)
        finally:
            fake.close()
        self.assertIn("nope", str(cm.exception))
        self.assertEqual(fake.seen, ["send-key", "send-key"])

    def test_cli_interacao_no_qmp_falso(self):
        lib_path = str(TOOL / "redemoinho_vm_lib.py")
        fake = QmpFalso(self.path, {"return": {}})
        try:
            cmds = (
                ["pointer", "--sock", self.path, "--action", "click",
                 "--x", "960", "--y", "540", "--output", "1920x1080"],
                ["key", "--sock", self.path, "--key", "ctrl+shift+t"],
                ["type", "--sock", self.path, "--text", "abc"],
            )
            for args in cmds:
                r = subprocess.run([sys.executable, "-I", lib_path, *args], capture_output=True)
                self.assertEqual(r.returncode, 0, msg=r.stderr)
        finally:
            fake.close()
        self.assertEqual(fake.seen, ["input-send-event"] * 3 + ["send-key"] * 4)

    def test_cli_type_stdin_le_o_pipe_sem_echo(self):
        lib_path = str(TOOL / "redemoinho_vm_lib.py")
        empty = subprocess.run([sys.executable, "-I", lib_path, "type", "--sock", self.path,
                                "--stdin"], input=b"", capture_output=True)
        self.assertEqual(empty.returncode, 1)
        self.assertIn(b"texto vazio", empty.stderr)
        bad = subprocess.run([sys.executable, "-I", lib_path, "type", "--sock", self.path,
                              "--stdin"], input="ação".encode(), capture_output=True)
        self.assertEqual(bad.returncode, 1)
        self.assertIn("posição".encode(), bad.stderr)
        self.assertNotIn("á".encode(), bad.stderr)
        both = subprocess.run([sys.executable, "-I", lib_path, "type", "--sock", self.path,
                               "--stdin", "--text", "x"], input=b"a", capture_output=True)
        self.assertEqual(both.returncode, 1)
        self.assertIn("não os dois".encode(), both.stderr)

    def test_cli_type_stdin_pelo_qmp_falso(self):
        lib_path = str(TOOL / "redemoinho_vm_lib.py")
        fake = QmpFalso(self.path, {"return": {}})
        try:
            r = subprocess.run([sys.executable, "-I", lib_path, "type", "--sock", self.path,
                                "--stdin"], input=b"Oi\n", capture_output=True)
        finally:
            fake.close()
        self.assertEqual(r.returncode, 0, msg=r.stderr)
        self.assertEqual(fake.seen, ["send-key", "send-key"])

    def test_cli_recusa_argumentos_de_interacao(self):
        lib_path = str(TOOL / "redemoinho_vm_lib.py")
        cases = (
            ["pointer", "--sock", self.path, "--action", "click", "--x", "1920", "--y", "0"],
            ["pointer", "--sock", self.path, "--action", "click", "--x", "0", "--y", "0",
             "--button", "wheel"],
            ["pointer", "--sock", self.path, "--action", "tap", "--x", "0", "--y", "0"],
            ["key", "--sock", self.path, "--key", "nope"],
            ["key", "--sock", self.path, "--key", "ctrl"],
            ["type", "--sock", self.path, "--text", "á"],
        )
        for args in cases:
            r = subprocess.run([sys.executable, "-I", lib_path, *args], capture_output=True)
            self.assertEqual(r.returncode, 1, msg=args)
            self.assertIn(b"redemoinho_vm_lib:", r.stderr, msg=args)

    def test_cli_recusa_comando_fora_da_lista(self):
        lib_path = str(TOOL / "redemoinho_vm_lib.py")
        r = subprocess.run([sys.executable, "-I", lib_path, "qmp", "--sock", self.path,
                            "--cmd", "stop"], capture_output=True)
        self.assertEqual(r.returncode, 2)

    def test_cli_screendump_exige_filename(self):
        lib_path = str(TOOL / "redemoinho_vm_lib.py")
        r = subprocess.run([sys.executable, "-I", lib_path, "qmp", "--sock", self.path,
                            "--cmd", "screendump"], capture_output=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn(b"redemoinho_vm_lib:", r.stderr)
        r = subprocess.run([sys.executable, "-I", lib_path, "qmp", "--sock", self.path,
                            "--cmd", "screendump", "--filename", "/tmp/x.png"],
                           capture_output=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn(b".ppm", r.stderr)



if __name__ == "__main__":
    unittest.main()
