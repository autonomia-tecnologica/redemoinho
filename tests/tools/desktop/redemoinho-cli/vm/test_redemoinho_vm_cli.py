"""Testes sem root da interface do `redemoinho vm`: ajuda, --headless, `screenshot`, interação QMP e
pasta shared.

Nada aqui sobe VM, toca rede ou pede senha: os caminhos testados param na validação local (ou
num helper `curl` falso que falha antes de qualquer rede).
"""
import json
import os
import signal
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
TOOL = REPO / "tools" / "desktop" / "redemoinho-cli" / "vm"
SCRIPT = TOOL / "redemoinho-vm"


def run(args, runtime, env_extra=None, input_text=None):
    env = dict(os.environ)
    env["XDG_RUNTIME_DIR"] = str(runtime)
    env["XDG_DATA_HOME"] = str(Path(runtime) / "data")
    env["XDG_CONFIG_HOME"] = str(Path(runtime) / "config")
    env["HOME"] = str(Path(runtime) / "home")
    if env_extra:
        env.update(env_extra)
    return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True,
                          env=env, timeout=60, input=input_text)


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runtime = Path(self.tmp.name)

    def test_uso_lista_comandos_novos(self):
        proc = run([], self.runtime)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("screenshot", proc.stderr)
        self.assertIn("--headless", proc.stderr)
        for word in ("click", "move", "key", "type", "--layout", "shared", "mounts",
                     "--mount", "mounts <nome> rm", "redemoinho vm type [--layout us|br] --stdin"):
            self.assertIn(word, proc.stderr)

    def test_status_uses_redemoinho_vm_directly(self):
        proc = run(["status"], self.runtime)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn("nenhuma VM", proc.stdout)

    def test_click_e_move_sem_vm_recusa(self):
        for args in (["click", "10", "20"], ["move", "10", "20"],
                     ["click", "10", "20", "--button", "right"],
                     ["click", "10", "20", "--output", "1280x720"]):
            proc = run(args, self.runtime)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("nenhuma VM", proc.stderr, msg=args)

    def test_click_e_move_uso_incompleto(self):
        for args in (["click"], ["click", "10"], ["move"], ["move", "10"],
                     ["click", "10", "20", "30"]):
            proc = run(args, self.runtime)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("uso: redemoinho vm", proc.stderr, msg=args)

    def test_move_recusa_botao(self):
        proc = run(["move", "10", "20", "--button", "right"], self.runtime)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("--button", proc.stderr)

    def test_key_e_type_sem_vm_recusa(self):
        for args in (["key", "enter"], ["key", "ctrl+c"], ["type", "oi"],
                     ["type", "--", "-n"]):
            proc = run(args, self.runtime)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("nenhuma VM", proc.stderr, msg=args)

    def test_key_e_type_sem_argumento(self):
        for args in (["key"], ["type"], ["type", "a", "b"]):
            proc = run(args, self.runtime)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("uso: redemoinho vm", proc.stderr, msg=args)

    def test_type_stdin_e_traco(self):
        for args in (["type", "--stdin"], ["type", "-"]):
            proc = run(args, self.runtime, input_text="senha\n")
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("nenhuma VM", proc.stderr, msg=args)

    def test_type_stdin_recusa_argumento_extra(self):
        proc = run(["type", "--stdin", "abc"], self.runtime, input_text="x")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("uso: redemoinho vm", proc.stderr)

    def test_type_aceita_layout_e_chega_a_vm(self):
        for args in (["type", "--layout", "br", "oi"],
                     ["type", "--layout", "br", "/'\"|~^_"],
                     ["type", "--layout=br", "oi"],
                     ["type", "oi", "--layout", "br"],
                     ["type", "--layout", "br", "--stdin"]):
            proc = run(args, self.runtime, input_text="senha\n")
            self.assertNotEqual(proc.returncode, 0, msg=args)
            self.assertIn("nenhuma VM", proc.stderr, msg=args)

    def test_type_layout_invalido_recusa_antes_da_vm(self):
        for args in (["type", "--layout", "xx", "a"], ["type", "--layout=xx", "a"]):
            proc = run(args, self.runtime)
            self.assertNotEqual(proc.returncode, 0, msg=args)
            self.assertIn("layout inválido", proc.stderr, msg=args)
        proc = run(["type", "--layout"], self.runtime)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("uso: redemoinho vm", proc.stderr)

    def test_type_com_dois_tracos_trata_texto_literal(self):
        proc = run(["type", "--", "--stdin"], self.runtime, input_text="x")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("nenhuma VM", proc.stderr)

    def test_start_headless_sem_nome_recusa(self):
        proc = run(["start", "--headless"], self.runtime)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("uso: redemoinho vm start", proc.stderr)

    def test_screenshot_recusa_caminho_relativo(self):
        proc = run(["screenshot", "out.png"], self.runtime)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("caminho absoluto", proc.stderr)

    def test_screenshot_recusa_extensao(self):
        proc = run(["screenshot", "/tmp/out.jpg"], self.runtime)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(".png", proc.stderr)

    def test_screenshot_recusa_ponto_ponto(self):
        proc = run(["screenshot", "/tmp/../out.png"], self.runtime)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("..", proc.stderr)

    def test_screenshot_sem_vm_recusa(self):
        with tempfile.TemporaryDirectory() as out:
            proc = run(["screenshot", f"{out}/out.png"], self.runtime)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("nenhuma VM", proc.stderr)


class SharedCli(unittest.TestCase):
    """A pasta `<base>/<nome>/shared`: criada no install, garantida no start e no `shared`."""

    NAME = "arch"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runtime = Path(self.tmp.name)
        self.base = self.runtime / "data" / "redemoinho-vm"
        self.vmdir = self.base / self.NAME

    def fake_env(self):
        bin_dir = self.runtime / "bin"
        bin_dir.mkdir(exist_ok=True)
        for name, body in {
            "curl": "#!/bin/sh\nexit 1\n",
            "sops": "#!/bin/sh\nexit 1\n",
            "qemu-img": "#!/bin/sh\nexit 0\n",
            "redemoinho-vm-net": "#!/bin/sh\nexit 0\n",
        }.items():
            path = bin_dir / name
            path.write_text(body, encoding="utf-8")
            path.chmod(0o755)
        return {
            "PATH": f"{bin_dir}:{os.environ.get('PATH', '')}",
            "REDEMOINHO_VM_NET_HELPER": str(bin_dir / "redemoinho-vm-net"),
        }

    def make_vm(self, with_shared=False):
        self.vmdir.mkdir(parents=True)
        disk = self.vmdir / "disk.qcow2"
        disk.write_bytes(b"")
        (self.vmdir / "vm.json").write_text(json.dumps({
            "name": self.NAME, "disk": str(disk), "ram_mb": 1024, "cpus": 1,
        }), encoding="utf-8")
        if with_shared:
            (self.vmdir / "shared").mkdir()

    def test_install_cria_a_pasta_shared(self):
        proc = run(["install", self.NAME, "--disk-size", "1G", "--headless"],
                   self.runtime, env_extra=self.fake_env())
        self.assertNotEqual(proc.returncode, 0)  # para no curl falso, sem rede
        shared = self.vmdir / "shared"
        self.assertTrue(shared.is_dir(), proc.stderr)
        self.assertEqual(shared.stat().st_uid, os.getuid())
        self.assertTrue((self.vmdir / "vm.json").is_file())
        self.assertIn("pasta shared", proc.stderr)

    def test_start_cria_a_pasta_shared_se_faltar(self):
        self.make_vm(with_shared=False)
        proc = run(["start", self.NAME, "--headless"], self.runtime,
                   env_extra=self.fake_env())
        self.assertNotEqual(proc.returncode, 0)
        self.assertTrue((self.vmdir / "shared").is_dir(), proc.stderr)

    def test_start_preserva_arquivos_do_shared(self):
        self.make_vm(with_shared=True)
        marker = self.vmdir / "shared" / "repo.tar.gz"
        marker.write_bytes(b"conteudo")
        run(["start", self.NAME, "--headless"], self.runtime, env_extra=self.fake_env())
        self.assertEqual(marker.read_bytes(), b"conteudo")

    def test_shared_imprime_e_cria_o_caminho(self):
        self.make_vm(with_shared=False)
        proc = run(["shared", self.NAME], self.runtime)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.strip(), str(self.vmdir / "shared"))
        self.assertTrue((self.vmdir / "shared").is_dir())

    def test_shared_sem_nome_e_sem_vm_recusa(self):
        proc = run(["shared"], self.runtime)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("nenhuma VM", proc.stderr)

    def test_shared_de_vm_inexistente_recusa(self):
        proc = run(["shared", "nao-existe"], self.runtime)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("não existe", proc.stderr)

    def test_shared_com_argumento_demais_recusa(self):
        proc = run(["shared", "a", "b"], self.runtime)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("uso: redemoinho vm shared", proc.stderr)

    def read_vm(self):
        return json.loads((self.vmdir / "vm.json").read_text(encoding="utf-8"))

    def test_install_grava_pasta_extra(self):
        extra = self.runtime / "larp-amd"
        extra.mkdir()
        proc = run(["install", self.NAME, "--disk-size", "1G", "--headless",
                    "--mount", f"{extra}:larp-amd"], self.runtime, env_extra=self.fake_env())
        self.assertNotEqual(proc.returncode, 0)  # para no curl falso, sem rede
        self.assertEqual(self.read_vm()["mounts"],
                         [{"host": str(extra), "tag": "larp-amd", "ro": False}])
        self.assertTrue((self.vmdir / "shared" / "mount-host.sh").is_file())

    def test_start_acrescenta_e_persiste_pasta_extra(self):
        self.make_vm(with_shared=True)
        extra = self.runtime / "torrents-data"
        extra.mkdir()
        proc = run(["start", self.NAME, "--headless", "--mount", f"{extra}:data:ro"],
                   self.runtime, env_extra=self.fake_env())
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(self.read_vm()["mounts"],
                         [{"host": str(extra), "tag": "data", "ro": True}])
        # sem --mount, a pasta extra do vm.json continua
        run(["start", self.NAME, "--headless"], self.runtime, env_extra=self.fake_env())
        self.assertEqual(self.read_vm()["mounts"],
                         [{"host": str(extra), "tag": "data", "ro": True}])

    def test_start_recusa_pasta_extra_inexistente(self):
        self.make_vm(with_shared=True)
        proc = run(["start", self.NAME, "--headless", "--mount",
                    f"{self.runtime}/sumiu:data"], self.runtime, env_extra=self.fake_env())
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("não existe", proc.stderr)
        self.assertNotIn("mounts", self.read_vm())

    def test_mounts_lista_as_pastas_extras(self):
        self.make_vm(with_shared=True)
        extra = self.runtime / "larp-amd"
        extra.mkdir()
        data = self.vmdir / "vm.json"
        info = self.read_vm()
        info["mounts"] = [{"host": str(extra), "tag": "larp-amd", "ro": False}]
        data.write_text(json.dumps(info), encoding="utf-8")
        proc = run(["mounts", self.NAME], self.runtime)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(f"{extra} -> /mnt/larp-amd", proc.stdout)

    def test_mounts_sem_pasta_extra(self):
        self.make_vm(with_shared=True)
        proc = run(["mounts", self.NAME], self.runtime)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("nenhuma pasta extra", proc.stderr)

    def test_mounts_rm_tira_a_pasta(self):
        self.make_vm(with_shared=True)
        extra = self.runtime / "larp-amd"
        extra.mkdir()
        data = self.vmdir / "vm.json"
        info = self.read_vm()
        info["mounts"] = [{"host": str(extra), "tag": "larp-amd", "ro": False}]
        data.write_text(json.dumps(info), encoding="utf-8")
        proc = run(["mounts", self.NAME, "rm", "larp-amd"], self.runtime)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("mounts", self.read_vm())

    def test_mounts_rm_tag_inexistente(self):
        self.make_vm(with_shared=True)
        proc = run(["mounts", self.NAME, "rm", "nao-existe"], self.runtime)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("não tem pasta extra", proc.stderr)


class CatalogoCli(unittest.TestCase):
    """Catálogo, fetch, live por nome, install --from e snapshot, com quickget/qemu-img falsos."""

    NAME = "arch"

    FAKE_QUICKGET = """#!/bin/bash
set -e
function os_info() {
    case ${1} in
        fakeos) INFO="Fake OS|-|https://fake/|Sistema de teste.";;
        fakeed) INFO="Fake Ed|-|https://fake/|Sistema com edição.";;
    esac
}
case "$1" in
  --url)
    name="$2-$3${4:+-$4}.iso"
    echo "fake: https://exemplo/$name" ;;
  --download)
    if [ "$2" = failos ]; then exit 1; fi
    name="$2-$3${4:+-$4}.iso"
    : > "$name" ;;
  *)
    echo "Fake OS"
    echo " - Releases: 1.0 0.9"
    if [ "$1" = fakeed ]; then echo " - Editions: core full"; fi
    echo " - Archs: x86_64"
    exit 1 ;;
esac
"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runtime = Path(self.tmp.name)
        self.base = self.runtime / "data" / "redemoinho-vm"
        self.bin_dir = self.runtime / "bin"
        self.bin_dir.mkdir()
        self.quickget = self.bin_dir / "quickget"
        self.quickget.write_text(self.FAKE_QUICKGET, encoding="utf-8")
        self.quickget.chmod(0o755)

    def env(self):
        qemu_log = self.runtime / "qemu.log"
        for name, body in {
            "curl": "#!/bin/sh\nexit 1\n",
            "sops": "#!/bin/sh\nexit 1\n",
            "qemu-img": "#!/bin/sh\nprintf '%s\\n' \"$*\" >> \"$QEMU_LOG\"\nexit 0\n",
            "redemoinho-vm-net": "#!/bin/sh\nexit 0\n",
        }.items():
            path = self.bin_dir / name
            path.write_text(body, encoding="utf-8")
            path.chmod(0o755)
        return {
            "PATH": f"{self.bin_dir}:{os.environ.get('PATH', '')}",
            "REDEMOINHO_VM_NET_HELPER": str(self.bin_dir / "redemoinho-vm-net"),
            "REDEMOINHO_VM_QUICKGET": str(self.quickget),
            "QEMU_LOG": str(qemu_log),
        }

    def test_catalog_sem_termo_lista_os(self):
        proc = run(["catalog"], self.runtime, env_extra=self.env())
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("fakeos", proc.stdout)
        self.assertIn("fakeed", proc.stdout)

    def test_catalog_com_termo_mostra_releases(self):
        proc = run(["catalog", "fakeos"], self.runtime, env_extra=self.env())
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Releases: 1.0 0.9", proc.stdout)

    def test_catalog_sem_match_recusa(self):
        proc = run(["catalog", "nao-existe"], self.runtime, env_extra=self.env())
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("nada no catálogo", proc.stderr)

    def test_fetch_baixa_e_imprime_o_iso(self):
        proc = run(["fetch", "fakeos"], self.runtime, env_extra=self.env())
        self.assertEqual(proc.returncode, 0, proc.stderr)
        iso = self.base / "isos" / "fakeos-1.0.iso"
        self.assertEqual(proc.stdout.strip(), str(iso))
        self.assertTrue(iso.is_file())

    def test_fetch_exige_edicao_quando_ha(self):
        proc = run(["fetch", "fakeed"], self.runtime, env_extra=self.env())
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("exige --edition", proc.stderr)
        proc = run(["fetch", "fakeed", "2.0", "core"], self.runtime, env_extra=self.env())
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue((self.base / "isos" / "fakeed-2.0-core.iso").is_file())

    def test_live_por_nome_baixa_e_chega_ao_iso(self):
        proc = run(["live", "fakeos", "--headless"], self.runtime, env_extra=self.env())
        self.assertNotEqual(proc.returncode, 0)  # para no curl falso, sem rede
        self.assertIn(f"ISO {self.base / 'isos' / 'fakeos-1.0.iso'}", proc.stderr)

    def test_install_from_cria_a_vm_com_o_iso_do_catalogo(self):
        proc = run(["install", self.NAME, "--from", "fakeos", "--disk-size", "1G", "--headless"],
                   self.runtime, env_extra=self.env())
        self.assertNotEqual(proc.returncode, 0)  # para no curl falso, sem rede
        vm = self.base / self.NAME
        self.assertTrue((vm / "vm.json").is_file(), proc.stderr)
        self.assertTrue((vm / "shared").is_dir(), proc.stderr)
        self.assertTrue((self.base / "isos" / "fakeos-1.0.iso").is_file())
        self.assertIn("ISO", proc.stderr)

    def test_install_from_falha_nao_deixa_vm_pela_metade(self):
        proc = run(["install", self.NAME, "--from", "failos", "--disk-size", "1G", "--headless"],
                   self.runtime, env_extra=self.env())
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse((self.base / self.NAME).exists(), proc.stderr)

    def test_snapshot_cria_lista_e_restaura(self):
        vm = self.base / self.NAME
        vm.mkdir(parents=True)
        disk = vm / "disk.qcow2"
        disk.write_bytes(b"")
        (vm / "vm.json").write_text(json.dumps({
            "name": self.NAME, "disk": str(disk), "ram_mb": 1024, "cpus": 1,
        }), encoding="utf-8")
        env = self.env()
        for args in (
            ["snapshot", self.NAME, "create", "antes"],
            ["snapshot", self.NAME, "list"],
            ["snapshot", self.NAME, "restore", "antes"],
            ["snapshot", self.NAME, "delete", "antes"],
        ):
            proc = run(args, self.runtime, env_extra=env)
            self.assertEqual(proc.returncode, 0, msg=(args, proc.stderr))
        log = (self.runtime / "qemu.log").read_text(encoding="utf-8")
        for expected in ("snapshot -c antes", "snapshot -l", "snapshot -a antes",
                         "snapshot -d antes"):
            self.assertIn(expected, log)

    def test_snapshot_tag_invalida_recusa_antes_do_qemu(self):
        vm = self.base / self.NAME
        vm.mkdir(parents=True)
        disk = vm / "disk.qcow2"
        disk.write_bytes(b"")
        (vm / "vm.json").write_text(json.dumps({
            "name": self.NAME, "disk": str(disk), "ram_mb": 1024, "cpus": 1,
        }), encoding="utf-8")
        proc = run(["snapshot", self.NAME, "create", "Antes"], self.runtime,
                   env_extra=self.env())
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("tag de snapshot inválida", proc.stderr)


class OnAirCli(unittest.TestCase):
    """`onair`: a VM está no ar enquanto o helper (script `redemoinho-vm-net`) estiver vivo.

    O `pkexec` faz exec do script, então o processo vivo tem comm=bash: o reconhecimento é pelo
    cmdline. Aqui o helper é um script real em background, sem root nem rede.
    """

    NAME = "arch"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runtime_root = Path(self.tmp.name)
        # o script usa $XDG_RUNTIME_DIR/redemoinho-vm
        self.runtime = self.runtime_root / "redemoinho-vm"
        self.runtime.mkdir()
        self.procs = []
        self.addCleanup(self._kill_procs)

    def _kill_procs(self):
        for proc in self.procs:
            if proc.poll() is None:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    pass

    def start_helper(self):
        helper = self.runtime_root / "redemoinho-vm-net"
        helper.write_text("#!/bin/sh\n# fica de pé: uma última linha evita o exec do bash\nsleep 30\nexit 0\n",
                          encoding="utf-8")
        helper.chmod(0o755)
        proc = subprocess.Popen(["bash", str(helper)], start_new_session=True,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.procs.append(proc)
        return proc

    def write_state(self, pid, sockets=False):
        (self.runtime / "helper.pid").write_text(f"{pid}\n", encoding="utf-8")
        (self.runtime / "vm.name").write_text(f"{self.NAME}\n", encoding="utf-8")
        if sockets:
            for name in ("spice.sock", "qmp.sock", "qga.sock"):
                (self.runtime / name).write_text("", encoding="utf-8")

    def test_status_reconhece_helper_script_vivo(self):
        proc = self.start_helper()
        self.write_state(proc.pid)
        status = run(["status"], self.runtime_root)
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertIn("no ar", status.stdout)
        self.assertIn(self.NAME, status.stdout)
        # nada de clear_state: o estado não pode sumir com a VM viva
        self.assertTrue((self.runtime / "helper.pid").is_file())
        self.assertTrue((self.runtime / "vm.name").is_file())

    def test_helper_morto_limpa_o_estado(self):
        dead = subprocess.Popen(["bash", "-c", "exit 0"])
        dead.wait(timeout=30)
        self.write_state(dead.pid, sockets=True)
        status = run(["status"], self.runtime_root)
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertIn("nenhuma VM", status.stdout)
        self.assertNotIn("cmdline", status.stderr)
        self.assertNotIn("No such file", status.stderr)
        for name in ("helper.pid", "vm.name", "spice.sock", "qmp.sock", "qga.sock"):
            self.assertFalse((self.runtime / name).exists(), name)


class HelperShape(unittest.TestCase):
    """O helper roda como root: o diretório da pasta extra é conferido como o usuário."""

    def test_helper_confere_pasta_como_usuario(self):
        text = (TOOL / "redemoinho-vm-net").read_text(encoding="utf-8")
        self.assertIn("--no-stat", text)
        self.assertIn('setpriv --reuid="$uid" --regid="$gid" --init-groups /usr/bin/test', text)
        self.assertIn('-d "$host"', text)
        self.assertNotIn(' && -d "$host" ]]', text)

    def test_ephemeral_atravessa_lancador_e_helper(self):
        helper = (TOOL / "redemoinho-vm-net").read_text(encoding="utf-8")
        launcher = (TOOL / "redemoinho-vm").read_text(encoding="utf-8")
        self.assertIn("args+=(--ephemeral)", helper)
        self.assertIn("largs+=(--ephemeral)", helper)
        self.assertIn("(( ! ephemeral )) || args+=(--ephemeral)", launcher)


if __name__ == "__main__":
    unittest.main()
