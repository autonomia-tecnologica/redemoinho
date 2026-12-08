"""Laboratório do ruleset da VPS, sem root real. Rodar DENTRO de `unshare -rn`.

Uso: python3 -I nft_lab.py RULESET.nft [--revert]

Monta o servidor (este netns: nft carregado aqui, listeners em 22/80/443) e dois clientes
em netns filhos ligados por veth: `pub0` (público, 10.9.0.1) e `tailscale0` (tailnet,
10.100.0.1). Carrega o ruleset, tenta conectar de cada cliente às portas 22/80/443 e
imprime um JSON {"public": {porta: estado}, "tailnet": {...}}. Estados: open, dropped
(timeout), refused (RST sem listener). Com --revert, roda antes o que o reversor faz
(`nft delete table inet infra`).
"""

from __future__ import annotations

import json
import subprocess
import sys
import time

PORTS = ["22", "80", "443"]

LISTEN = r"""
import socket, sys, time
socks = []
for p in sys.argv[1:]:
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", int(p))); s.listen(64); socks.append(s)
time.sleep(120)
"""

PROBE = r"""
import socket, sys
host = sys.argv[1]
for p in sys.argv[2:]:
    s = socket.socket(); s.settimeout(3)
    try:
        s.connect((host, int(p))); print(p, "open")
    except socket.timeout:
        print(p, "dropped")
    except ConnectionRefusedError:
        print(p, "refused")
    except OSError as e:
        print(p, "error:" + type(e).__name__)
    finally:
        s.close()
"""


def sh(cmd: str) -> None:
    subprocess.run(cmd, shell=True, check=True, capture_output=True, text=True)


def client(srv_if: str, srv_ip: str, cli_ip: str, tag: str) -> subprocess.Popen:
    """Cria o par veth; o lado do cliente vai para um netns filho. Devolve o processo que segura o netns."""
    sh(f"ip link add {srv_if} type veth peer name c-{tag}")
    sh(f"ip addr add {srv_ip}/24 dev {srv_if}")
    sh(f"ip link set {srv_if} up")
    holder = subprocess.Popen(["unshare", "-n", "sleep", "120"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.3)
    sh(f"ip link set c-{tag} netns {holder.pid}")
    sh(f"nsenter -t {holder.pid} -n sh -c 'ip link set lo up; ip link set c-{tag} name eth0; "
       f"ip addr add {cli_ip}/24 dev eth0; ip link set eth0 up'")
    return holder


def probe(holder: subprocess.Popen, host: str) -> dict[str, str]:
    out = subprocess.run(["nsenter", "-t", str(holder.pid), "-n", sys.executable, "-I", "-c", PROBE,
                          host, *PORTS], capture_output=True, text=True, check=True).stdout
    result = {}
    for line in out.splitlines():
        port, state = line.split(maxsplit=1)
        result[port] = state
    return result


def main() -> int:
    args = sys.argv[1:]
    ruleset = args[0]
    revert = "--revert" in args
    sh("ip link set lo up")
    pub = client("pub0", "10.9.0.1", "10.9.0.2", "pub")
    ts = client("tailscale0", "10.100.0.1", "10.100.0.2", "ts")
    holders = (pub, ts)
    listener = subprocess.Popen([sys.executable, "-I", "-c", LISTEN, *PORTS],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.5)
    try:
        sh(f"nft -f {ruleset}")
        if revert:  # o que o reversor faz, depois de carregado
            sh("nft delete table inet infra")
        result = {"public": probe(pub, "10.9.0.1"), "tailnet": probe(ts, "10.100.0.1")}
    finally:
        listener.kill()
        for holder in holders:
            holder.kill()
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
