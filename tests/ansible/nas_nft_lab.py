"""NAS ruleset lab without real root. Run INSIDE `unshare -rn`.

Usage: python3 -I nas_nft_lab.py RULESET.nft

This netns is the NAS: the ruleset is loaded here and listeners answer on 9092 (Authelia) and 443 (Caddy),
IPv4 and IPv6. Clients live in child netns joined by veth, with the NAS side named like the real
interfaces: `tailscale0` (tailnet: the VPS address, another node and an IPv6 of fd7a::/48), `enp3s0` (LAN)
and `docker0` (a container on the default bridge). Prints one JSON line {"<who>": {"<port>": state}}.
States: open, dropped (timeout), refused, error:<kind>.
"""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
import time

PORTS = ["9092", "443"]

LISTEN = r"""
import socket, sys, time
socks = []
for p in sys.argv[1:]:
    for fam, addr in ((socket.AF_INET, "0.0.0.0"), (socket.AF_INET6, "::")):
        s = socket.socket(fam); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if fam == socket.AF_INET6:
            s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        s.bind((addr, int(p))); s.listen(64); socks.append(s)
time.sleep(120)
"""

PROBE = r"""
import socket, sys
src, host = sys.argv[1], sys.argv[2]
fam = socket.AF_INET6 if ":" in host else socket.AF_INET
for p in sys.argv[3:]:
    s = socket.socket(fam); s.settimeout(2)
    try:
        s.bind((src, 0)); s.connect((host, int(p))); print(p, "open")
    except socket.timeout:
        print(p, "dropped")
    except ConnectionRefusedError:
        print(p, "refused")
    except OSError as e:
        print(p, "error:" + type(e).__name__)
    finally:
        s.close()
"""

# NAS side interface -> (NAS addresses, client addresses), prefix length included.
LINKS = {
    "tailscale0": (["100.64.0.2/24", "fd7a:115c:a1e0::2/64"],
                   ["100.64.0.1/24", "100.64.0.9/24", "fd7a:115c:a1e0::1/64"]),
    "enp3s0": (["192.0.2.5/24"], ["192.0.2.10/24"]),
    "docker0": (["172.17.0.1/16"], ["172.17.0.2/16"]),
}

# Who probes: (name, interface, source address, NAS address).
PROBES = [
    ("vps", "tailscale0", "100.64.0.1", "100.64.0.2"),
    ("tailnet_node", "tailscale0", "100.64.0.9", "100.64.0.2"),
    ("tailnet_ipv6", "tailscale0", "fd7a:115c:a1e0::1", "fd7a:115c:a1e0::2"),
    ("lan", "enp3s0", "192.0.2.10", "192.0.2.5"),
    ("container", "docker0", "172.17.0.2", "172.17.0.1"),
]


def sh(cmd: str) -> None:
    subprocess.run(shlex.split(cmd), check=True, capture_output=True, text=True)


def nodad(addr: str) -> str:
    return " nodad" if ":" in addr else ""


def client(name: str, nas_addrs: list[str], cli_addrs: list[str]) -> subprocess.Popen:
    """veth pair; the client side moves to a child netns held by the returned process."""
    peer = f"c-{name[:8]}"
    sh(f"ip link add {name} type veth peer name {peer}")
    for addr in nas_addrs:
        sh(f"ip addr add {addr} dev {name}{nodad(addr)}")
    sh(f"ip link set {name} up")
    holder = subprocess.Popen(["unshare", "-n", "sleep", "120"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.3)
    sh(f"ip link set {peer} netns {holder.pid}")
    setup = "; ".join(f"ip addr add {a} dev eth0{nodad(a)}" for a in cli_addrs)
    sh(f"nsenter -t {holder.pid} -n sh -c 'ip link set lo up; ip link set {peer} name eth0; {setup}; "
       "ip link set eth0 up'")
    return holder


def run_probe(prefix: list[str], src: str, host: str) -> dict[str, str]:
    out = subprocess.run([*prefix, sys.executable, "-I", "-c", PROBE, src, host, *PORTS],
                         capture_output=True, text=True, check=True).stdout
    return dict(line.split(maxsplit=1) for line in out.splitlines())


def main() -> int:
    ruleset = sys.argv[1]
    sh("ip link set lo up")
    holders = {name: client(name, *addrs) for name, addrs in LINKS.items()}
    listener = subprocess.Popen([sys.executable, "-I", "-c", LISTEN, *PORTS])
    try:
        time.sleep(0.5)
        sh(f"nft -f {ruleset}")
        result = {who: run_probe(["nsenter", "-t", str(holders[link].pid), "-n"], src, host)
                  for who, link, src, host in PROBES}
        # The NAS Caddy runs with network_mode host: it reaches its own tailnet address through `lo`.
        result["loopback"] = run_probe([], "127.0.0.1", "127.0.0.1")
        result["nas_itself"] = run_probe([], "100.64.0.2", "100.64.0.2")
    finally:
        listener.kill()
        for holder in holders.values():
            holder.kill()
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
