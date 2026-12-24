"""Subcommands of `redemoinho lab`: plan, up, status, down, destroy, ssh and logs (`apply` is lab_apply).

Each one reads the topology, resolves the state under `$XDG_DATA_HOME/redemoinho-lab` and asks the
owner modules (state, images, seed, QEMU, hub) for the effect. Nothing here runs as root, binds
outside 127.0.0.1 or reads the real instance.
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

import lab_apply
import lab_controller
import lab_images
import lab_instance
import lab_qemu
import lab_seed
import lab_ssh
import lab_state
import lab_topology
from lab_state import Paths
from lab_topology import Node, Topology, select

PROG = "redemoinho lab"
ENTRY = Path(__file__).resolve().parent / "redemoinho-lab"
REQUIRED = ("qemu-system-x86_64", "qemu-img", "xorriso", "curl", "ssh-keygen", "age-keygen",
            "sops", "openssl")
STATE_SCHEMA = 1
# Detached hub processes started by this process; kept so they are reaped, not garbage-collected.
DETACHED: list[subprocess.Popen] = []


class LabError(RuntimeError):
    """Refusal or failure explained to the person."""


def say(text: str = "") -> None:
    print(text, flush=True)


def missing_tools(names: tuple[str, ...] = REQUIRED) -> list[str]:
    return [name for name in names if shutil.which(name) is None]


def _gb(mb: int) -> str:
    return f"{mb / 1024:g} GB"


def _lan_text(node: Node) -> str:
    if node.lan is None:
        return "só internet"
    return f"{node.lan.ifname} {node.lan.ip} ({node.lan.mac})"


# --- plan -----------------------------------------------------------------------------------

def plan(topology: Topology, paths: Paths, only: list[str] | None, accel: str) -> int:
    """Print topology, resources, images and the actions of `up`; write nothing."""
    nodes = select(topology, only)
    chosen = lab_qemu.pick_accel(accel)
    exists = paths.root.exists()
    say(f"{PROG} plan: nada é escrito")
    say(f"estado: {paths.root} ({'existe' if exists else 'ainda não existe'}; 0700)")
    note = "KVM" if chosen == "kvm" else "TCG, emulação sem KVM: lenta, só para teste"
    say(f"acelerador: {chosen} ({note})")
    say(f"domínio: {topology.domain}; conta nas VMs: {topology.user} (chave do lab, sem senha)")
    say("")
    say("nós:")
    for node in nodes:
        say(f"  {node.name:<8} {node.image:<10} {_gb(node.mem_mb):>6} {node.cpus} vCPU "
            f"{node.disk_gb:>3} GB  internet {node.inet_mac}; LAN: {_lan_text(node)}")
        if node.role:
            say(f"           papel: {node.role}")
    mem = sum(node.mem_mb for node in nodes)
    disk = sum(node.disk_gb for node in nodes)
    say(f"total: {_gb(mem)} de RAM, {sum(n.cpus for n in nodes)} vCPU, {disk} GB de disco esparso")
    say("")
    say("imagens (sha256 conferido pelo emulation/lib.py verify):")
    for ident in dict.fromkeys(node.image for node in nodes):
        image = topology.images[ident]
        present = (paths.images / image.filename).is_file()
        say(f"  {ident}: {image.url}")
        say(f"      sha256:{image.sha256} ({'presente, conferida no up' if present else 'a baixar'})")
    say("")
    say("rede:")
    say("  internet: slirp por nó; gerência SSH por hostfwd só em 127.0.0.1 (porta livre no up)")
    lan_nodes = [node.name for node in nodes if node.lan]
    say(f"  LAN {topology.lan_cidr}: hub L2 (ARP e IPv4) em {paths.hub_sock} (dir 0700), "
        f"nós {', '.join(lan_nodes) or 'nenhum'}")
    say("")
    say("ações do up:")
    tools = missing_tools()
    say(f"  1. confere {', '.join(REQUIRED)}"
        + (f" (faltam: {', '.join(tools)})" if tools else " (todos presentes)"))
    say(f"  2. cria o estado 0700 em {paths.root}")
    say("  3. baixa e confere as imagens que faltam")
    say("  4. gera a chave SSH do lab (ed25519) no estado")
    say("  5. cria os overlays qcow2 e os seeds cloud-init (CIDATA, network-config v2)")
    say("  6. gera a instância sintética: AT_WS_CONFIG, redemoinho.yaml, inventário, host_vars,")
    say("     manifesto do NAS (sem crypttab, NUT, CUPS e smartctl) e cofre sops com chave age do lab")
    say("  7. sobe o hub e as VMs, sem root")
    say("")
    say(f"apply (`{PROG} apply [vps|nas|desktop]`, pelo `redemoinho deploy` real):")
    say(f"  instância: {paths.instance} (deploy.root absoluto; todo host por SSH)")
    say(f"  AT_WS_CONFIG: {paths.config_file}; nada da instance/ real é lido")
    for name, want, have in lab_apply.collections_status(paths):
        where = "presente" if have == want else ("ausente" if have is None else f"versão {have}")
        say(f"  coleção {name} {want} (ansible/requirements.yml): {where} em {paths.collections}"
            + ("" if have == want else "; o apply instala"))
    for name in lab_apply.ORDER:
        if name in [node.name for node in nodes]:
            steps = " + ".join(step for step, _ in lab_apply.PASSES[name])
            say(f"  {name}: {steps}")
    return 0


# --- up -------------------------------------------------------------------------------------

def _ensure_key(paths: Paths) -> str:
    if not paths.ssh_key.exists():
        result = subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C",
                                 "redemoinho-lab", "-f", str(paths.ssh_key)],
                                capture_output=True, text=True, stdin=subprocess.DEVNULL)
        if result.returncode != 0:
            raise LabError(f"ssh-keygen falhou: {result.stderr.strip()}")
    return paths.ssh_key.with_suffix(".pub").read_text(encoding="utf-8").strip()


def _ports(state: dict, nodes: list[Node]) -> dict[str, int]:
    """Keep each node's management port when still free; otherwise pick a new one."""
    previous = state.get("nodes", {})
    ports: dict[str, int] = {}
    for node in nodes:
        port = previous.get(node.name, {}).get("port")
        if not isinstance(port, int) or port in ports.values() or not lab_state.port_free(port):
            port = lab_state.pick_port()
            while port in ports.values():
                port = lab_state.pick_port()
        ports[node.name] = port
    return ports


def start_hub(paths: Paths, topology: Topology, timeout: float = 10.0) -> int:
    """Start the hub detached, in its own session; return its pid once the socket exists."""
    paths.hub_sock.unlink(missing_ok=True)
    argv = [sys.executable, "-I", str(ENTRY), "hub", "--sock", str(paths.hub_sock)]
    for mac in topology.lan_macs():
        argv += ["--allow-mac", mac]
    log_fd = os.open(paths.hub_log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=log_fd,
                                stderr=subprocess.STDOUT, start_new_session=True, close_fds=True)
    finally:
        os.close(log_fd)
    DETACHED.append(proc)
    paths.hub_pid.write_text(f"{proc.pid}\n", encoding="ascii")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if paths.hub_sock.exists():
            return proc.pid
        if proc.poll() is not None:
            break
        time.sleep(0.1)
    raise LabError(f"o hub não subiu (veja {paths.hub_log})")


def up(topology: Topology, paths: Paths, only: list[str] | None, accel: str) -> int:
    nodes = select(topology, only)
    names = topology.names()
    alive = lab_state.running(paths, names)
    if alive:
        raise LabError(f"o lab já está no ar ({', '.join(sorted(alive))}); "
                       f"use `{PROG} status` ou `{PROG} down`")
    if os.geteuid() == 0:
        raise LabError("recuso rodar como root: o lab sobe sem root no host")
    tools = missing_tools()
    if tools:
        raise LabError(f"faltam {', '.join(tools)} (deps/arch/lab.txt e deps/arch/vm.txt)")
    if not lab_state.unix_sockets_allowed():
        raise LabError("o sistema recusa socket unix (sandbox com seccomp?); o hub e o QMP "
                       "precisam dele: rode o lab fora desse sandbox")
    chosen = lab_qemu.pick_accel(accel)
    if chosen == "tcg":
        say("aviso: sem KVM utilizável; as VMs sobem em TCG (emulação, bem mais lenta)")
    os.umask(0o077)
    lab_state.prepare(paths, [node.name for node in nodes])
    state = lab_state.read_state(paths)
    run_id = state.get("run_id") or secrets.token_hex(6)
    for ident in dict.fromkeys(node.image for node in nodes):
        lab_images.ensure(paths.images, topology.images[ident], say=say)
    pubkey = _ensure_key(paths)
    for node in nodes:
        base = paths.images / topology.images[node.image].filename
        created = lab_qemu.create_overlay(base, paths.disk(node.name), node.disk_gb)
        say(f"{node.name}: disco {'criado' if created else 'preservado'} ({node.disk_gb} GB esparso)")
        files = lab_seed.render(topology, node, pubkey, run_id)
        lab_seed.write_seed(paths.seed_dir(node.name), files)
        lab_seed.build_iso(paths.seed_dir(node.name), paths.seed_iso(node.name))
        say(f"{node.name}: seed CIDATA conferido ({', '.join(lab_seed.SEED_FILES)})")
    ports = _ports(state, nodes)
    edge_port = state.get("edge_port")
    if not isinstance(edge_port, int) or edge_port in ports.values() or \
            not lab_state.port_free(edge_port):
        edge_port = lab_state.pick_port()
        while edge_port in ports.values():
            edge_port = lab_state.pick_port()
    # What the edge phase learned (tailnet addresses, proxy port, ssh_lock) survives down/up.
    kept = {key: state[key] for key in ("tailnet", "proxy_port", "ssh_lock") if key in state}
    state = {
        "schema": STATE_SCHEMA,
        "run_id": run_id,
        "accel": chosen,
        "active": [node.name for node in nodes],
        "nodes": {node.name: {"port": ports[node.name]} for node in nodes},
        "edge_port": edge_port,
        **kept,
    }
    lab_state.write_state(paths, state)
    if lab_instance.ensure(topology, paths, ports):
        say("instância sintética: chave age e cofre sops do lab gerados")
    say(f"instância sintética em {paths.instance} (`{PROG} apply` aplica)")
    try:
        hub = start_hub(paths, topology)
        say(f"hub: no ar (pid {hub}) em {paths.hub_sock}")
        for node in nodes:
            pid = lab_qemu.start(paths, node, ports[node.name], chosen, edge_port=edge_port)
            say(f"{node.name}: no ar (pid {pid}), gerência 127.0.0.1:{ports[node.name]}")
        say(f"borda: 443 da VPS em 127.0.0.1:{edge_port}; cada VM a vê em "
            f"{lab_topology.EDGE_PUBLIC_IP}:443")
    except (LabError, lab_qemu.QemuError) as exc:
        say(f"falhou ao subir; desligando o que subiu: {exc}")
        down(topology, paths, timeout=0, force=True)
        raise
    say(f"pronto; `{PROG} status` mostra a saúde e `{PROG} ssh <node>` entra pela gerência")
    return 0


# --- status ---------------------------------------------------------------------------------

def status_data(topology: Topology, paths: Paths) -> dict:
    state = lab_state.read_state(paths)
    alive = lab_state.running(paths, topology.names())
    nodes = []
    for node in topology.nodes:
        port = state.get("nodes", {}).get(node.name, {}).get("port")
        up_now = node.name in alive
        nodes.append({
            "name": node.name,
            "running": up_now,
            "pid": alive.get(node.name),
            "created": paths.disk(node.name).exists(),
            "management": f"127.0.0.1:{port}" if port else None,
            "ssh": bool(up_now and port and lab_state.ssh_banner(port)),
            "lan_ip": node.lan.ip if node.lan else None,
            "lan_mac": node.lan.mac if node.lan else None,
            "lan_ifname": node.lan.ifname if node.lan else None,
        })
    return {
        "state": str(paths.root),
        "exists": paths.root.exists(),
        "accel": state.get("accel"),
        "edge_port": state.get("edge_port"),
        "tailnet": state.get("tailnet", {}),
        "ssh_lock": bool(state.get("ssh_lock")),
        "controller": sorted(lab_controller.running(paths)),
        "hub": {"running": "hub" in alive, "pid": alive.get("hub"), "socket": str(paths.hub_sock)},
        "nodes": nodes,
    }


def status(topology: Topology, paths: Paths, as_json: bool = False) -> int:
    data = status_data(topology, paths)
    if as_json:
        say(json.dumps(data, indent=2, ensure_ascii=False))
        return 0
    if not data["exists"]:
        say(f"o lab não existe em {paths.root}; `{PROG} up` cria")
        return 0
    hub = data["hub"]
    say(f"estado: {data['state']} (acelerador {data['accel'] or '?'})")
    say(f"hub: {'no ar, pid ' + str(hub['pid']) if hub['running'] else 'parado'}")
    for item in data["nodes"]:
        if not item["created"]:
            say(f"  {item['name']:<8} não criado")
            continue
        state = "no ar" if item["running"] else "parado"
        health = ("ssh responde" if item["ssh"] else "ssh ainda não responde") if item["running"] else "-"
        lan = f"LAN {item['lan_ifname']} {item['lan_ip']}" if item["lan_ip"] else "sem LAN"
        tail = data["tailnet"].get(item["name"])
        tail_text = f"  tailnet {tail}" if tail else ""
        say(f"  {item['name']:<8} {state:<6} gerência {item['management'] or '-'}  {lan}  {health}"
            f"{tail_text}")
    if data["edge_port"]:
        say(f"borda: 443 da VPS em 127.0.0.1:{data['edge_port']}"
            + ("; ssh_lock ativo (VPS só pela tailnet)" if data["ssh_lock"] else ""))
    controller = data["tailnet"].get("controller")
    say(f"controlador: {', '.join(data['controller']) or 'parado'}"
        + (f"; tailnet {controller}" if controller else ""))
    return 0


# --- down / destroy -------------------------------------------------------------------------

def down(topology: Topology, paths: Paths, timeout: float = 60, force: bool = False) -> int:
    """Stop VMs and hub; idempotent, keeps disks."""
    for name in lab_controller.stop(paths):
        say(f"controlador: {name} parado")
    alive = lab_state.running(paths, topology.names())
    if not alive:
        say("o lab já está desligado")
        return 0
    for node in topology.nodes:
        if node.name in alive:
            how = lab_qemu.stop(paths, node.name, alive[node.name], timeout, force, say=say)
            say(f"{node.name}: {how}")
    if "hub" in alive:
        pid = alive["hub"]
        os.kill(pid, 15)
        for _ in range(50):
            if not lab_state.pid_owned(pid, paths.root):
                break
            time.sleep(0.1)
        else:
            os.kill(pid, 9)
        say("hub: parado")
    paths.hub_sock.unlink(missing_ok=True)
    left = lab_state.running(paths, topology.names())
    if left:
        raise LabError(f"ainda no ar: {', '.join(sorted(left))}")
    say("discos preservados; `up` religa sem recriar")
    return 0


def destroy(topology: Topology, paths: Paths, yes: bool, keep_images: bool) -> int:
    if not paths.root.exists():
        say(f"nada a apagar: {paths.root} não existe")
        return 0
    say(f"apaga {paths.root}: discos, seeds, chave SSH do lab, logs"
        + (" (mantém as imagens base)" if keep_images else " e as imagens base"))
    say("risco: as VMs e tudo o que estava nelas somem; volta: `up` recria do zero")
    if not yes:
        if not sys.stdin.isatty():
            raise LabError("confirme com --yes (sem terminal para perguntar)")
        answer = input("digite destroy para confirmar: ")
        if answer.strip() != "destroy":
            say("cancelado")
            return 1
    if lab_state.running(paths, topology.names()):
        down(topology, paths, timeout=0, force=True)
    lab_state.remove_tree(paths, keep_images)
    say("lab apagado")
    return 0


# --- ssh / logs -----------------------------------------------------------------------------

ssh_argv = lab_ssh.ssh_argv


def ssh(topology: Topology, paths: Paths, name: str, command: list[str],
        mgmt: bool = False) -> int:
    argv = lab_ssh.node_argv(topology, paths, name, command, mgmt)
    os.execvp(argv[0], argv)
    return 1  # pragma: no cover


def logs(topology: Topology, paths: Paths, name: str, lines: int) -> int:
    path = paths.hub_log if name == "hub" else paths.serial_log(topology.node(name).name)
    if not path.is_file():
        raise LabError(f"sem log em {path}")
    text = path.read_text(encoding="utf-8", errors="replace").splitlines()
    for line in text[-lines:]:
        say(line)
    return 0
