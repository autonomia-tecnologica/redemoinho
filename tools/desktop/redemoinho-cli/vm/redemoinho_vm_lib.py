#!/usr/bin/env python3
"""Funções puras do lançador `redemoinho vm` (sem root, sem rede, sem segredo).

Subcomandos (usados pelos scripts bash e pelos testes):
  pick-server --country CC   lê o JSON de /v4/server/clusters/generic do Surfshark na entrada;
                             imprime endpoint (host:porta) e chave pública do peer, uma por linha.
  hw [--ram N<G|M>] [--cpus N]
                             valida a RAM e as CPUs (padrão 8G e 4); imprime MB e CPUs, uma por linha.
  qemu-args --sock S [--qmp Q] [--iso I] [--disk D] [--shared DIR] [--mount M]... [--mem MB]
            [--cpus N] [--headless] [--ephemeral] [--no-stat]
                             imprime o argv do QEMU separado por NUL (lido com mapfile -d '').
                             Precisa de ISO, de disco ou dos dois. --qmp: socket do QMP.
                             --shared: pasta 9p da VM (tag hostshare); sem ela, sem -virtfs.
                             --mount HOST[:TAG[:ro]]: pasta extra do host, uma tag 9p por
                             pasta (security_model=none); pode repetir.
                             --no-stat: não confere o diretório da pasta extra aqui (o helper
                             roda como root e um sshfs do usuário pode não ser visível; o
                             setpriv do helper confere como o usuário).
                             --headless: sem display local (-display none); o servidor SPICE fica.
                             --ephemeral: -snapshot do QEMU (as mudanças do disco não persistem).
  catalog-os                  lê o script quickget na entrada e imprime os, nome e homepage,
                             um por linha (separados por TAB); é a parte estática do catálogo.
  catalog-details             lê a saída de `quickget <os>` e imprime releases/editions/archs.
  catalog-urls                lê a saída de `quickget --url` e imprime as URLs, uma por linha.
  tails-iso                   lê o latest.json do Tails e imprime URL e sha256 do ISO.
  snapshot-tag --tag T        valida a tag de snapshot (a-z, 0-9, . _ -; até 32).
  catalog-check-os --os N     valida o nome de sistema do catálogo.
  catalog-check-value --value V --what W
                             valida release/edição do catálogo.
  qmp --sock Q --cmd C [--filename F]
                             manda C (system_powerdown, quit ou screendump, lista fechada) pelo QMP
                             do socket Q. screendump exige --filename (caminho absoluto .ppm).
  pointer --sock Q --action move|click --x N --y N [--output WxH] [--button left|right|middle]
                             ponteiro absoluto (usb-tablet) pelo QMP: move ou clique em pixel do
                             output do guest (padrão 1920x1080; convertido para 0..32767).
                             O clique segura o botão CLICK_HOLD_MS entre down e up.
  key --sock Q --key NOME    tecla (ou combo ctrl+shift+t) pelo QMP; nomes e qcodes fechados.
  type --sock Q [--layout us|br] (--text T | --stdin)
                             texto ASCII imprimível pelo QMP, uma tecla por caractere (sem
                             acento); --layout escolhe a tabela de teclado do guest (padrão us;
                             br é ABNT2 e fecha as teclas mortas com espaço); --stdin lê o
                             texto da entrada padrão (senha nunca em argv).
  config-json --name N --disk D [--mem MB] [--cpus N] [--mount M]...
                             imprime o JSON de <base>/<N>/vm.json.
  config-vm                  lê esse JSON na entrada e imprime disco, MB e CPUs, uma por linha
                             (campos ausentes: padrão, para vm.json antigo).
  config-mounts              lê esse JSON na entrada e imprime as pastas extras, uma por linha
                             (`HOST:TAG[:ro]`; vm.json antigo, sem mounts, não imprime nada).
  base-json --dir D          imprime o JSON de ~/.config/redemoinho-vm/config.json (pasta base).
  base-dir                   lê esse JSON na entrada e imprime a pasta base.

Roda com `python3 -I`: não importa módulo do diretório de trabalho.
"""
import argparse
import importlib.util
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent


def _load(name):
    """Load a `redemoinho_vm_*.py` sibling by path, registered under its plain name.

    The scripts run the library with `python3 -I`, which keeps the working directory off `sys.path`;
    this loads the modules next to this file instead, never from where the person called it."""
    path = _HERE / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"{name}.py not found next to redemoinho_vm_lib.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_common = _load("redemoinho_vm_common")
_model = _load("redemoinho_vm_model")
_catalog = _load("redemoinho_vm_catalog")
_input = _load("redemoinho_vm_input")
_qemu = _load("redemoinho_vm_qemu")

# --- flat API kept from the single-file library ------------------------------------------------
LibError = _common.LibError
time = _qemu.time
DEFAULT_MEM_MB = _common.DEFAULT_MEM_MB
DEFAULT_CPUS = _common.DEFAULT_CPUS
DEFAULT_OUTPUT = _common.DEFAULT_OUTPUT
LAYOUTS = _common.LAYOUTS
QMP_COMMANDS = _qemu.QMP_COMMANDS
pick_server = _model.pick_server
hw = _model.hw
config_json = _model.config_json
base_json = _model.base_json
base_dir = _model.base_dir
config_vm = _model.config_vm
config_mounts = _model.config_mounts
format_mount = _model.format_mount
catalog_os = _catalog.catalog_os
catalog_details = _catalog.catalog_details
catalog_urls = _catalog.catalog_urls
tails_iso = _catalog.tails_iso
check_catalog_os = _catalog.check_catalog_os
check_catalog_value = _catalog.check_catalog_value
check_snapshot_tag = _catalog.check_snapshot_tag
pointer_plan = _input.pointer_plan
key_message = _input.key_message
type_messages = _input.type_messages
qemu_args = _qemu.qemu_args
qmp_run = _qemu.qmp_run
qmp_send = _qemu.qmp_send

_IGNORED = {"re", "json", "os", "socket", "time", "argparse", "sys", "Path", "importlib"}
for _module in (_common, _model, _catalog, _input, _qemu):
    for _name, _value in vars(_module).items():
        if not _name.startswith("_") and _name not in _IGNORED:
            globals()[_name] = _value


def main(argv):
    ap = argparse.ArgumentParser(prog="redemoinho_vm_lib.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pick-server")
    p.add_argument("--country", required=True)
    p = sub.add_parser("hw")
    p.add_argument("--ram")
    p.add_argument("--cpus")
    p = sub.add_parser("qemu-args")
    p.add_argument("--sock", required=True)
    p.add_argument("--qmp")
    p.add_argument("--iso")
    p.add_argument("--disk")
    p.add_argument("--shared")
    p.add_argument("--mount", dest="mounts", action="append", default=[])
    p.add_argument("--no-stat", dest="no_stat", action="store_true")
    p.add_argument("--mem", type=int, default=DEFAULT_MEM_MB)
    p.add_argument("--cpus", type=int, default=DEFAULT_CPUS)
    p.add_argument("--headless", action="store_true")
    p.add_argument("--ephemeral", action="store_true")
    sub.add_parser("catalog-os")
    sub.add_parser("catalog-details")
    sub.add_parser("catalog-urls")
    sub.add_parser("tails-iso")
    p = sub.add_parser("snapshot-tag")
    p.add_argument("--tag", required=True)
    p = sub.add_parser("catalog-check-os")
    p.add_argument("--os", required=True)
    p = sub.add_parser("catalog-check-value")
    p.add_argument("--value", required=True)
    p.add_argument("--what", default="valor")
    p = sub.add_parser("config-json")
    p.add_argument("--name", required=True)
    p.add_argument("--disk", required=True)
    p.add_argument("--mem", type=int, default=DEFAULT_MEM_MB)
    p.add_argument("--cpus", type=int, default=DEFAULT_CPUS)
    p.add_argument("--mount", dest="mounts", action="append", default=[])
    p = sub.add_parser("qmp")
    p.add_argument("--sock", required=True)
    p.add_argument("--cmd", dest="qmp_cmd", required=True, choices=tuple(QMP_COMMANDS))
    p.add_argument("--filename")
    p = sub.add_parser("pointer")
    p.add_argument("--sock", required=True)
    p.add_argument("--action", required=True)
    p.add_argument("--x", required=True)
    p.add_argument("--y", required=True)
    p.add_argument("--output", default=DEFAULT_OUTPUT)
    p.add_argument("--button", default="left")
    p = sub.add_parser("key")
    p.add_argument("--sock", required=True)
    p.add_argument("--key", dest="key_name", required=True)
    p = sub.add_parser("type")
    p.add_argument("--sock", required=True)
    p.add_argument("--layout", choices=tuple(LAYOUTS), default="us")
    p.add_argument("--text")
    p.add_argument("--stdin", action="store_true")
    sub.add_parser("config-vm")
    sub.add_parser("config-mounts")
    p = sub.add_parser("base-json")
    p.add_argument("--dir", required=True)
    sub.add_parser("base-dir")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "pick-server":
            endpoint, pubkey = pick_server(json.load(sys.stdin), args.country)
            print(endpoint)
            print(pubkey)
        elif args.cmd == "hw":
            mem, ncpus = hw(args.ram, args.cpus)
            print(mem)
            print(ncpus)
        elif args.cmd == "qemu-args":
            argv_qemu = qemu_args(args.iso, args.sock, args.disk, args.mem, args.cpus, args.qmp,
                                  args.headless, args.shared, args.mounts, not args.no_stat,
                                  args.ephemeral)
            sys.stdout.write("\0".join(argv_qemu) + "\0")
        elif args.cmd == "catalog-os":
            for os_name, display, homepage in catalog_os(sys.stdin.read()):
                print(f"{os_name}\t{display}\t{homepage}")
        elif args.cmd == "catalog-details":
            for key, values in catalog_details(sys.stdin.read()).items():
                if values:
                    print(f"{key}={' '.join(values)}")
        elif args.cmd == "catalog-urls":
            for url in catalog_urls(sys.stdin.read()):
                print(url)
        elif args.cmd == "tails-iso":
            url, digest = tails_iso(sys.stdin.read())
            print(url)
            print(digest)
        elif args.cmd == "snapshot-tag":
            print(check_snapshot_tag(args.tag))
        elif args.cmd == "catalog-check-os":
            print(check_catalog_os(args.os))
        elif args.cmd == "catalog-check-value":
            print(check_catalog_value(args.value, args.what))
        elif args.cmd == "qmp":
            qmp_run(args.sock, args.qmp_cmd, args.filename)
        elif args.cmd == "pointer":
            messages, pauses = pointer_plan(args.action, args.x, args.y,
                                            args.output, args.button)
            qmp_send(args.sock, messages, pauses=pauses)
        elif args.cmd == "key":
            qmp_send(args.sock, [key_message(args.key_name)])
        elif args.cmd == "type":
            if args.stdin:
                if args.text is not None:
                    raise LibError("type aceita --text ou --stdin, não os dois")
                text = sys.stdin.read()
                if text.endswith("\n"):
                    text = text[:-1]
                if text.endswith("\r"):
                    text = text[:-1]
            else:
                if args.text is None:
                    raise LibError("type precisa de --text ou --stdin")
                text = args.text
            qmp_send(args.sock, type_messages(text, args.layout))
        elif args.cmd == "config-json":
            sys.stdout.write(config_json(args.name, args.disk, args.mem, args.cpus, args.mounts))
        elif args.cmd == "config-vm":
            for value in config_vm(sys.stdin.read()):
                print(value)
        elif args.cmd == "config-mounts":
            for host, tag, ro in config_mounts(sys.stdin.read()):
                print(format_mount(host, tag, ro))
        elif args.cmd == "base-json":
            sys.stdout.write(base_json(args.dir))
        elif args.cmd == "base-dir":
            print(base_dir(sys.stdin.read()))
    except (LibError, KeyError, ValueError) as e:
        print(f"redemoinho_vm_lib: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
