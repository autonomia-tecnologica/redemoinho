"""`redemoinho lab test casa`: the house cases (C8, C11, C13, C14) and the panel API, with evidence.

The client is the desktop VM, a node of the lab tailnet, as the phone will be in slice 5 (Waydroid):
it makes its own key and CSR, posts the enrollment, reads the approved certificate and calls the API
in mTLS through the NAS Caddy. The approval is the desktop step of production split in two, because
the controller of the host does not reach the tailnet yet (C6): the lab CA signs on the host
(`admin.py --ca-dir <lab> sign`) and the desktop VM posts the certificate with the lab admin
certificate (`POST /api/enroll/<nonce>/approve`), which is what `admin.py approve` sends. The
revocation reaches the NAS by the real path: `admin.py revoke`, `prepare-deploy.sh` and
`redemoinho deploy nas --tags panel`. Keys and certificates go to the VMs by stdin, into a `0700`
folder removed at the end; nothing secret goes in argv.
"""
from __future__ import annotations

import base64
import json
import re
import secrets
import shlex

import lab_apply
import lab_house
import lab_instance
from lab_state import Paths
from lab_test import Case, remote, say
from lab_topology import Topology

WORK = "/tmp/lab-casa"
# DNS query by UDP with the standard library of the VM (no dig on the Arch cloud image).
DNS_QUERY = r'''
import random, socket, struct, sys
def query(server, name):
    head = struct.pack(">HHHHHH", random.randrange(65536), 0x0100, 1, 0, 0, 0)
    qname = b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0"
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(4)
    try:
        sock.sendto(head + qname + struct.pack(">HH", 1, 1), (server, 53))
        data = sock.recvfrom(2048)[0]
    except OSError as exc:
        return "sem resposta (" + type(exc).__name__ + ")"
    count, pos, ips = struct.unpack(">H", data[6:8])[0], 12, []
    while data[pos]:
        pos += data[pos] + 1
    pos += 5
    for _ in range(count):
        if data[pos] & 0xC0 == 0xC0:
            pos += 2
        else:
            while data[pos]:
                pos += data[pos] + 1
            pos += 1
        kind, _, _, size = struct.unpack(">HHIH", data[pos:pos + 10])
        pos += 10
        if kind == 1 and size == 4:
            ips.append(socket.inet_ntoa(data[pos:pos + 4]))
        pos += size
    return ",".join(ips) or "rcode=%d sem A" % (data[3] & 15)
for arg in sys.argv[1:]:
    server, name = arg.split("@")
    print("%s@%s=%s" % (name, server, query(server, name)))
'''


def _curl(url: str, extra: str = "") -> str:
    """curl that prints `<code> <body>` (the body is JSON of the API, never a secret)."""
    return (f"rm -f {WORK}/body; curl -sS --max-time 15 -o {WORK}/body -w '%{{http_code}}' {extra} {shlex.quote(url)}"
            f" ; echo \" $(head -c 300 {WORK}/body 2>/dev/null | tr -d '\\n')\"")


def _setup(files: dict[str, str]) -> str:
    """Script prefix: the work folder (0700) with `files` written from heredocs (stdin)."""
    out = [f"set -u; umask 077; mkdir -p {WORK}; cd {WORK}"]
    for name, text in files.items():
        out.append(f"cat > {WORK}/{name} <<'LABEOF'\n{text.rstrip()}\nLABEOF")
    return "\n".join(out) + "\n"


def c8(topology: Topology, paths: Paths, ips: dict[str, str]) -> Case:
    case = Case("C8", "Caddy do NAS responde pelo IP da tailnet; pela LAN e pela gerência não")
    domain, nas = topology.domain, ips["nas"]
    lan = topology.node("nas").lan.ip
    url = f"https://{lab_house.PANEL_HOST}.{domain}/api/status"
    res = remote(topology, paths, "nas", "sudo ss -Htln '( sport = :443 or sport = :80 )' "
                 "| awk '{print $4}' | sort -u | tr '\\n' ' '; echo; "
                 "curl -sS -o /dev/null --max-time 5 -k https://10.0.2.15/ 2>/dev/null; "
                 "echo \"curl saiu com $?\"")
    lines = res.stdout.splitlines() + ["", ""]
    listens = lines[0].split()
    case.note(f"nas$ ss -tln sport :443/:80 -> {' '.join(listens) or '(nada)'}")
    only_tailnet = bool(listens) and all(item.startswith(nas + ":") for item in listens)
    case.note(f"nas$ curl -k https://10.0.2.15/ (wan0, a interface da gerência) -> {lines[1]}")
    mgmt_closed = lines[1].strip() == "curl saiu com 7"  # 7: could not connect
    probes = {"tailnet": nas, "lan": lan}
    script = _setup({}) + "\n".join(
        f"echo \"{label}: $({_curl(url, f'--resolve {lab_house.PANEL_HOST}.{domain}:443:{ip}')}"
        f" 2>&1)\"" for label, ip in probes.items())
    res = remote(topology, paths, "desktop", script + f"\nrm -rf {WORK}")
    found = dict(line.split(": ", 1) for line in res.stdout.splitlines() if ": " in line)
    for label, ip in probes.items():
        case.note(f"desktop$ curl {url} --resolve ...:{ip} ({label}) -> "
                  f"{found.get(label, res.stderr.strip()[-120:])[:160]}")
    tail_ok = found.get("tailnet", "")[:3] in ("401", "200")
    lan_closed = found.get("lan", "").startswith("000")
    case.note("gerência: o lab só encaminha a 22 do NAS (hostfwd); a 443 não tem caminho do host")
    case.passed = only_tailnet and mgmt_closed and tail_ok and lan_closed
    return case


def c11(topology: Topology, paths: Paths, ips: dict[str, str]) -> Case:
    case = Case("C11", "o desktop resolve os nomes do lab (MagicDNS da tailnet e AdGuard do NAS)")
    domain, nas = topology.domain, ips["nas"]
    lan = topology.node("nas").lan.ip
    name = f"{lab_house.PANEL_HOST}.{domain}"
    queries = [f"{lan}@{name}", f"{lan}@adguard.{domain}", f"{lan}@vpn.{domain}",
               f"{lan}@debian.org", f"{nas}@{name}"]
    script = (f"getent hosts {name} | awk '{{print \"getent=\" $1}}'\n"
              f"python3 - {' '.join(queries)} <<'PY'\n{DNS_QUERY}\nPY")
    res = remote(topology, paths, "desktop", script)
    found = dict(line.split("=", 1) for line in res.stdout.splitlines() if "=" in line)
    case.note(f"desktop$ getent hosts {name} (MagicDNS, 100.100.100.100) -> "
              f"{found.get('getent', '(nada)')}")
    for query in queries:
        server, qname = query.split("@")
        case.note(f"desktop$ DNS A {qname} @{server} -> {found.get(f'{qname}@{server}', '?')}")
    case.note("a 53 do NAS pela tailnet não está na ACL de tag:homedesktop (só 22, 443 e Syncthing): "
              "o desktop usa o AdGuard pela LAN, como em casa")
    case.passed = (found.get("getent") == nas and found.get(f"{name}@{lan}") == nas
                   and found.get(f"vpn.{domain}@{lan}") == "10.0.2.100"
                   and found.get(f"debian.org@{lan}", "").count(".") >= 3)
    return case


def c13(topology: Topology, paths: Paths) -> Case:
    case = Case("C13", "pedido sem certificado de cliente ao painel é recusado")
    base = f"https://{lab_house.PANEL_HOST}.{topology.domain}"
    script = _setup({}) + "\n".join(f"echo \"{path}: $({_curl(base + path)})\""
                                    for path in ("/api/status", "/api/alerts")) + f"\nrm -rf {WORK}"
    res = remote(topology, paths, "desktop", script)
    found = dict(line.split(": ", 1) for line in res.stdout.splitlines() if ": " in line)
    for path in ("/api/status", "/api/alerts"):
        case.note(f"desktop$ curl {base}{path} (sem certificado) -> {found.get(path, '?')[:160]}")
    case.passed = all(found.get(path, "").startswith("401") for path in ("/api/status", "/api/alerts"))
    return case


class Enrollment:
    """The device of the test: key and CSR on the desktop VM, certificate by the API."""

    def __init__(self, topology: Topology, paths: Paths):
        self.topology, self.paths = topology, paths
        self.nonce = secrets.token_urlsafe(18)
        self.device = f"lab-celular-{self.nonce[:6].lower()}"
        self.base = f"https://{lab_house.PANEL_HOST}.{topology.domain}"
        self.serial = ""

    def run(self, script: str, files: dict[str, str] | None = None) -> dict[str, str]:
        res = remote(self.topology, self.paths, "desktop", _setup(files or {}) + script)
        found = dict(line.split(": ", 1) for line in res.stdout.splitlines() if ": " in line)
        if not found:
            found["erro"] = (res.stderr or res.stdout).strip()[-200:]
        return found

    def create(self, case: Case) -> str | None:
        """Key, CSR and `POST /api/enroll`; returns the CSR PEM when the API answered 201."""
        script = f"""openssl ecparam -name prime256v1 -genkey -noout -out dev.key
openssl req -new -key dev.key -subj /CN={self.device} -out dev.csr
jq -n --rawfile csr dev.csr --arg nonce {self.nonce} --arg device {self.device} \\
  '{{csr: $csr, nonce: $nonce, device: $device}}' > enroll.json
echo "enroll: $({_curl(self.base + '/api/enroll', "-H 'Content-Type: application/json' --data-binary @enroll.json")})"
echo "csr: $(base64 -w0 dev.csr)"
"""
        found = self.run(script)
        case.note(f"desktop$ openssl req (chave P-256, CN {self.device}); curl -X POST "
                  f"{self.base}/api/enroll -> {found.get('enroll', found.get('erro', '?'))[:120]}")
        if not found.get("enroll", "").startswith("201") or "csr" not in found:
            return None
        return base64.b64decode(found["csr"]).decode("ascii")

    def approve(self, case: Case, csr: str) -> bool:
        pem, self.serial = lab_house.sign_csr(self.paths, csr, self.device)
        case.note(f"host$ admin.py --ca-dir <estado do lab>/keys/painel sign -> série {self.serial}")
        ca_dir = lab_house.panel_ca_dir(self.paths)
        files = {"admin.pem": (ca_dir / "admin.pem").read_text(encoding="utf-8"),
                 "admin.key": (ca_dir / "admin.key").read_text(encoding="utf-8"),
                 "cert.json": json.dumps({"certificate": pem})}
        url = f"{self.base}/api/enroll/{self.nonce}/approve"
        script = f"""echo "sem-admin: $({_curl(url, "-H 'Content-Type: application/json' --data-binary @cert.json")})"
echo "approve: $({_curl(url, "--cert admin.pem --key admin.key -H 'Content-Type: application/json' --data-binary @cert.json")})"
rm -f admin.pem admin.key cert.json
echo "poll: $({_curl(f'{self.base}/api/enroll/{self.nonce}')})"
curl -sS --max-time 15 {self.base}/api/enroll/{self.nonce} | jq -r .certificate > dev.pem
echo "dev: $(openssl x509 -in dev.pem -noout -serial -subject 2>&1 | tr '\\n' ' ')"
"""
        found = self.run(script, files)
        case.note(f"desktop$ POST /api/enroll/<nonce>/approve sem certificado de admin -> "
                  f"{found.get('sem-admin', '?')[:100]}")
        case.note(f"desktop$ POST /api/enroll/<nonce>/approve com admin.pem (CN painel-admin) -> "
                  f"{found.get('approve', found.get('erro', '?'))[:100]}")
        case.note(f"desktop$ GET /api/enroll/<nonce> -> {found.get('poll', '?')[:60]}...; "
                  f"certificado instalado: {found.get('dev', '?')[:120]}")
        match = re.match(r"serial=([0-9A-Fa-f]+)", found.get("dev", ""))
        return (found.get("approve", "").startswith("200")
                and '"approved"' in found.get("approve", "")
                and bool(match) and int(match.group(1), 16) == int(self.serial, 16))

    def call(self, path: str, extra: str = "") -> str:
        cert = "--cert dev.pem --key dev.key"
        return self.run(f"echo \"r: $({_curl(self.base + path, f'{cert} {extra}')})\"").get("r", "?")

    def cleanup(self) -> None:
        remote(self.topology, self.paths, "desktop", f"rm -rf {WORK}")


def enrollment(topology: Topology, paths: Paths, device: Enrollment) -> Case:
    case = Case("E1", "enrollment pela API a partir do desktop VM e GET /api/status 200 em mTLS")
    csr = device.create(case)
    ok = csr is not None and device.approve(case, csr)
    if ok:
        status = device.call("/api/status")
        case.note(f"desktop$ curl --cert dev.pem {device.base}/api/status -> {status[:200]}")
        ok = status.startswith("200") and '"nas"' in status
    case.passed = ok
    return case


def alerts(device: Enrollment, ready: bool) -> Case:
    case = Case("ALERTAS", "GET /api/alerts responde em mTLS com o certificado do aparelho")
    if not ready:
        case.note("não exercitado: o enrollment não passou")
        return case
    got = device.call("/api/alerts?limit=5")
    case.note(f"desktop$ curl --cert dev.pem {device.base}/api/alerts?limit=5 -> {got[:200]}")
    case.note("vigia central (PAINEL_AGENTS e ntfy) não exercitado: o lab não sobe o ntfy nesta fatia")
    case.passed = got.startswith("200") and '"alerts"' in got
    return case


def heartbeat(topology: Topology, paths: Paths, device: Enrollment, ready: bool) -> Case:
    """sec-096: the agent certificate posts heartbeat and reads nothing; the device one cannot post."""
    case = Case("HB", "heartbeat de agente (CN painel-agent-nas) e separação dos certificados")
    cert, key = lab_house.agent_certificate(paths, "nas")
    base = device.base
    files = {"agent.pem": cert.read_text(encoding="utf-8"),
             "agent.key": key.read_text(encoding="utf-8"),
             "hb.json": json.dumps({"agent": "1", "state": {"uptime_s": 1}})}
    auth = "--cert agent.pem --key agent.key"
    script = _setup(files) + f"""echo "hb: $({_curl(base + '/api/heartbeat', f"{auth} -H 'Content-Type: application/json' --data-binary @hb.json")})"
echo "status: $({_curl(base + '/api/status', auth)})"
rm -rf {WORK}
"""
    res = remote(topology, paths, "nas", script)
    found = dict(line.split(": ", 1) for line in res.stdout.splitlines() if ": " in line)
    case.note(f"nas$ curl --cert agent.pem (CN painel-agent-nas) -X POST {base}/api/heartbeat -> "
              f"{found.get('hb', res.stderr.strip()[-120:])[:120]}")
    case.note(f"nas$ curl --cert agent.pem {base}/api/status -> {found.get('status', '?')[:120]}")
    ok = found.get("hb", "").startswith("200") and found.get("status", "").startswith("403")
    if ready:
        got = device.call("/api/heartbeat", "-H 'Content-Type: application/json' --data '{}'")
        case.note(f"desktop$ curl --cert dev.pem (aparelho) -X POST {base}/api/heartbeat -> {got[:120]}")
        ok &= got.startswith("403")
    case.passed = ok
    return case


def c14(topology: Topology, paths: Paths, device: Enrollment, ready: bool) -> Case:
    case = Case("C14", "revogar o certificado do aparelho devolve 401")
    if not ready:
        case.note("não exercitado: o enrollment não passou")
        return case
    lab_house.revoke(paths, device.serial)
    case.note(f"host$ admin.py --ca-dir <estado do lab>/keys/painel revoke {device.serial}")
    changes = lab_house.ensure_panel(topology, paths)
    case.note(f"host$ prepare-deploy.sh (PANEL_CA_DIR no lab) -> {'; '.join(changes) or 'sem mudança'}")
    result = lab_apply.deploy_once(topology, paths, "nas", "panel", ("--tags", "panel"))
    case.note(f"host$ redemoinho deploy nas --tags panel -> "
              f"{'ok' if result.good else 'FALHOU'} changed={result.changed}")
    got = device.call("/api/status")
    case.note(f"desktop$ curl --cert dev.pem {device.base}/api/status -> {got[:160]}")
    case.passed = result.good and got.startswith("401") and "revogado" in got
    return case


def run(topology: Topology, paths: Paths) -> int:
    ips = lab_instance.tailnet_ips(paths)
    missing = [n for n in ("nas", "desktop") if n not in ips]
    if missing:
        say(f"sem endereço da tailnet para {', '.join(missing)}; rode `redemoinho lab apply` antes")
        return 1
    say("cliente: o desktop VM (nó da tailnet do lab); o controlador do host não entra (C6)")
    device = Enrollment(topology, paths)
    cases = [c8(topology, paths, ips), c11(topology, paths, ips), c13(topology, paths)]
    try:
        first = enrollment(topology, paths, device)
        cases += [first, alerts(device, first.passed),
                  heartbeat(topology, paths, device, first.passed),
                  c14(topology, paths, device, first.passed)]
    finally:
        device.cleanup()
    for case in cases:
        say(f"{case.ident} {case.title}: {'passou' if case.passed else 'NÃO PASSOU'}")
        for line in case.evidence:
            say(f"    {line}")
    failed = [c.ident for c in cases if not c.passed]
    say("")
    say("resultado: " + ("todos os casos passaram" if not failed else
                         f"não passaram: {', '.join(failed)}"))
    say("C12 completo (celular Waydroid) é da fatia 5: o backend acima é o que o app usa")
    return 1 if failed else 0
