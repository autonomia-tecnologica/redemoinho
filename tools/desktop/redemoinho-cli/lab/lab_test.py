"""`redemoinho lab test borda`: the edge cases C4 to C10 (docs/tools/redemoinho-lab.md), with evidence.

Each case runs real commands in the VMs (by the lab SSH) or on the controller and prints the command
and a short summary of what came back; a case passes only on that evidence. The Authelia password
goes to the VM by stdin, inside the script, and from there to curl by stdin: never in argv.
"""
from __future__ import annotations

import json
import shlex
import subprocess
import time
from dataclasses import dataclass, field

import lab_controller
import lab_instance
import lab_pki
import lab_ssh
import lab_state
from lab_state import Paths
from lab_topology import Topology

NODES = ("vps", "nas", "desktop")
# Expected ACL (policy rendered by render_border_server.py): (from, to, port, allowed).
ACL = (("desktop", "vps", 22, True), ("nas", "vps", 22, True), ("desktop", "nas", 22, True),
       ("nas", "desktop", 22, False), ("vps", "nas", 22, False), ("vps", "desktop", 22, False))


@dataclass
class Case:
    ident: str
    title: str
    passed: bool = False
    evidence: list[str] = field(default_factory=list)

    def note(self, text: str) -> None:
        self.evidence.append(text)


def say(text: str = "") -> None:
    print(text, flush=True)


def remote(topology: Topology, paths: Paths, node: str, script: str, timeout: float = 120):
    return lab_ssh.run(topology, paths, node, script, check=False, timeout=timeout)


def c4(topology: Topology, paths: Paths) -> Case:
    case = Case("C4", "tailscale status mostra os três nós")
    ok = True
    for node in NODES:
        out = remote(topology, paths, node, "tailscale status --json").stdout
        try:
            data = json.loads(out)
        except ValueError:
            case.note(f"{node}: tailscale status --json sem JSON")
            ok = False
            continue
        seen = {data["Self"]["HostName"]: data["Self"].get("Online", True)}
        for peer in (data.get("Peer") or {}).values():
            seen[peer["HostName"]] = peer.get("Online", False)
        case.note(f"{node}$ tailscale status --json -> "
                  + ", ".join(f"{h}({'online' if on else 'offline'})" for h, on in sorted(seen.items())))
        ok &= all(seen.get(n) for n in NODES)
    case.passed = ok
    return case


def c5(topology: Topology, paths: Paths, ips: dict[str, str]) -> Case:
    case = Case("C5", "tailscale ping nos 6 sentidos")
    ok = True
    for src in NODES:
        for dst in NODES:
            if src == dst:
                continue
            res = remote(topology, paths, src,
                         f"tailscale ping -c 3 --timeout 10s {shlex.quote(ips[dst])}", timeout=90)
            pong = [line for line in res.stdout.splitlines() if line.startswith("pong")]
            case.note(f"{src}$ tailscale ping {dst} ({ips[dst]}) -> "
                      + (pong[-1] if pong else (res.stdout + res.stderr).strip()[-120:]))
            ok &= bool(pong)
    case.passed = ok
    return case


def c6(topology: Topology, paths: Paths, ips: dict[str, str]) -> Case:
    case = Case("C6", "o controlador (userspace) alcança as três VMs pela tailnet")
    ok = "tailscaled" in lab_controller.running(paths)
    case.note(f"controlador: tailscaled userspace {'no ar' if ok else 'parado'}, "
              f"tailnet {ips.get('controller', '?')}")
    for node in NODES:
        argv = lab_ssh.ssh_argv(paths, 0, topology.user, ["hostname"], ips[node])
        res = subprocess.run(argv, capture_output=True, text=True, timeout=60)
        got = res.stdout.strip()
        case.note(f"controlador$ ssh (ProxyCommand tailscale nc) {topology.user}@{ips[node]} "
                  f"hostname -> {got or res.stderr.strip()[-120:]}")
        ok &= res.returncode == 0 and got == node
    case.passed = ok
    return case


def c7(topology: Topology, paths: Paths, ips: dict[str, str]) -> Case:
    case = Case("C7", "SSH na VPS só pelo IP da tailnet; pela gerência/internet recusa")
    port = lab_state.read_state(paths).get("nodes", {}).get("vps", {}).get("port")
    banner = lab_state.ssh_banner(port, timeout=3) if isinstance(port, int) else False
    case.note(f"host$ conexão a 127.0.0.1:{port} (hostfwd -> 10.0.2.15:22, a interface pública "
              f"da VPS) -> {'banner SSH (ABERTA)' if banner else 'sem banner SSH (recusada)'}")
    res = remote(topology, paths, "vps", "sudo ss -Htlnp 'sport = :22' | awk '{print $4}'; "
                 "sudo cat /etc/infra/nftables/ssh.nft")
    lines = [line.strip() for line in res.stdout.splitlines() if line.strip()]
    case.note(f"vps$ ss -tlnp sport :22 ; cat ssh.nft -> {' | '.join(lines)}")
    listens = [line for line in lines if line.endswith(":22")]
    only_tailnet = bool(listens) and all(line.startswith(ips["vps"] + ":") for line in listens)
    rule = any('iifname "tailscale0" tcp dport 22 accept' in line for line in lines)
    via = lab_ssh.ssh_argv(paths, 0, topology.user, ["true"], ips["vps"])
    tail_ok = subprocess.run(via, capture_output=True, timeout=60).returncode == 0
    case.note(f"controlador$ ssh {topology.user}@{ips['vps']} true -> "
              f"{'ok' if tail_ok else 'falhou'}")
    case.passed = (not banner) and only_tailnet and rule and tail_ok
    return case


def c9(topology: Topology, paths: Paths) -> Case:
    case = Case("C9", "Caddy da VPS responde TLS com a CA do lab em auth. e vpn.")
    ok = True
    domain = topology.domain
    for node in ("nas", "desktop", "vps"):
        for url in (f"https://auth.{domain}/", f"https://vpn.{domain}/health"):
            res = remote(topology, paths, node,
                         f"curl -sS -o /dev/null -w '%{{http_code}} verify=%{{ssl_verify_result}}' "
                         f"--max-time 15 {url}")
            case.note(f"{node}$ curl {url} (confiança do sistema) -> "
                      f"{(res.stdout + res.stderr).strip()[-120:]}")
            ok &= res.returncode == 0 and res.stdout.endswith("verify=0")
    res = remote(topology, paths, "desktop",
                 f"echo | openssl s_client -connect auth.{domain}:443 -servername auth.{domain} "
                 "2>/dev/null | openssl x509 -noout -issuer -ext subjectAltName | tr '\\n' ' '")
    case.note(f"desktop$ openssl s_client auth.{domain} -> {res.stdout.strip()}")
    ok &= "Redemoinho lab CA" in res.stdout
    url = lab_controller.proxy_url(paths)
    for extra, want in ((["--cacert", str(lab_pki.ca_cert(paths))], True), ([], False)):
        argv = ["curl", "-sS", "-o", "/dev/null", "-w", "%{http_code}", "--max-time", "15",
                "--proxy", url, *extra, f"https://vpn.{domain}/health"]
        res = subprocess.run(argv, capture_output=True, text=True, timeout=30)
        good = res.returncode == 0
        label = "com a CA do lab" if extra else "sem a CA do lab"
        case.note(f"controlador$ curl --proxy (borda) {label} https://vpn.{domain}/health -> "
                  f"{(res.stdout + ' ' + res.stderr).strip()[-120:]}")
        ok &= good == want
    case.passed = ok
    return case


def c10(topology: Topology, paths: Paths, ips: dict[str, str]) -> Case:
    """Login by https://auth.<domain> (through the VPS Caddy); the check of a protected request is
    the forward_auth the desktop/NAS Caddy does in production: X-Forwarded-* straight to
    `BORDER_SERVER_TAILNET_IP:9091` (the VPS Caddy itself protects no site)."""
    case = Case("C10", "login no Authelia devolve sessão; sem login o protegido redireciona")
    domain = topology.domain
    password = lab_pki.ensure_passwords(topology, paths)[topology.user]
    body = json.dumps({"username": topology.user, "password": password, "keepMeLoggedIn": False})
    authz = (f"curl -sS -o /dev/null -w '%{{http_code}} %{{redirect_url}}' --max-time 15 "
             f"-H 'X-Forwarded-Method: GET' -H 'X-Forwarded-Proto: https' "
             f"-H 'X-Forwarded-Uri: /' http://{ips['vps']}:9091/api/authz/forward-auth")
    script = f"""set -u
jar=$(mktemp); hdr=$(mktemp); trap 'rm -f "$jar" "$hdr"' EXIT
echo "sem-login-radicale: $({authz} -H 'X-Forwarded-Host: radicale.{domain}')"
code=$(curl -sS -c "$jar" -o /dev/null -w '%{{http_code}}' --max-time 15 \\
  -H 'Content-Type: application/json' --data-binary @- https://auth.{domain}/api/firstfactor <<'JSON'
{body}
JSON
)
echo "firstfactor: $code"
echo "cookie: $(grep -c vpn_session "$jar")"
# The jar holds the cookie of the lab domain; the authz call goes to the tailnet IP, as the Caddy of
# the house does, so the cookie goes as a header read from a file (never in argv).
awk '$6 == "vpn_session" {{print "Cookie: vpn_session=" $7}}' "$jar" > "$hdr"
echo "com-login-radicale: $({authz} -H @"$hdr" -H 'X-Forwarded-Host: radicale.{domain}')"
echo "com-login-2fa: $({authz} -H @"$hdr" -H 'X-Forwarded-Host: api.{domain}')"
"""
    res = remote(topology, paths, "desktop", script)
    found = dict(line.split(": ", 1) for line in res.stdout.splitlines() if ": " in line)
    for key, value in found.items():
        case.note(f"desktop$ {key} -> {value}")
    no_login = found.get("sem-login-radicale", "")
    case.passed = (no_login[:3] in ("302", "401") and f"auth.{domain}" in no_login
                   and found.get("firstfactor") == "200" and found.get("cookie") == "1"
                   and found.get("com-login-radicale", "").startswith("200")
                   and found.get("com-login-2fa", "")[:3] in ("302", "401", "403"))
    if not found:
        case.note(f"desktop: sem saída ({res.stderr.strip()[-200:]})")
    return case


def acl(topology: Topology, paths: Paths, ips: dict[str, str]) -> Case:
    case = Case("ACL", "a ACL da tailnet permite só o esperado (porta 22)")
    ok = True
    for src, dst, port, allowed in ACL:
        res = remote(topology, paths, src, f"timeout 6 bash -c '</dev/tcp/{ips[dst]}/{port}' "
                     "&& echo aberto || echo fechado")
        got = res.stdout.strip().splitlines()[-1:] or ["?"]
        want = "aberto" if allowed else "fechado"
        case.note(f"{src}$ tcp {dst}:{port} -> {got[0]} (esperado {want})")
        ok &= got[0] == want
    case.passed = ok
    return case


def c11(topology: Topology, paths: Paths) -> Case:
    case = Case("C11", "o desktop resolve os nomes do lab pelo DNS da tailnet (AdGuard)")
    res = remote(topology, paths, "desktop",
                 f"getent hosts vps.ts.{topology.domain} apps.{topology.domain} || true")
    case.note(f"desktop$ getent hosts vps.ts.{topology.domain} apps.{topology.domain} -> "
              f"{' | '.join(res.stdout.split(chr(10))).strip(' |')}")
    case.note("não exercitado por inteiro: o AdGuard do NAS entra na fatia 4; só o MagicDNS "
              "do Headscale foi conferido")
    return case


def run(topology: Topology, paths: Paths, scenario: str) -> int:
    if scenario == "casa":
        import lab_test_house  # the house cases reuse Case and remote from here

        return lab_test_house.run(topology, paths)
    if scenario != "borda":
        say(f"cenário desconhecido: {scenario}")
        return 2
    ips = lab_instance.tailnet_ips(paths)
    missing = [n for n in (*NODES, "controller") if n not in ips]
    if missing:
        say(f"sem endereço da tailnet para {', '.join(missing)}; rode `redemoinho lab apply` antes")
        return 1
    lab_controller.start(topology, paths)
    deadline = time.monotonic() + 120
    while not lab_controller.reachable(paths, ips["vps"]) and time.monotonic() < deadline:
        time.sleep(3)  # after an `up` the controller reconnects through the VPS (DERP)
    cases = [c4(topology, paths), c5(topology, paths, ips), c6(topology, paths, ips),
             c7(topology, paths, ips), c9(topology, paths), c10(topology, paths, ips),
             acl(topology, paths, ips), c11(topology, paths)]
    for case in cases:
        mark = "não exercitado" if case.ident == "C11" else ("passou" if case.passed else
                                                             "NÃO PASSOU")
        say(f"{case.ident} {case.title}: {mark}")
        for line in case.evidence:
            say(f"    {line}")
    failed = [c.ident for c in cases if c.ident != "C11" and not c.passed]
    say("")
    say("resultado: " + ("todos os casos exercitados passaram" if not failed else
                         f"não passaram: {', '.join(failed)}"))
    return 1 if failed else 0
