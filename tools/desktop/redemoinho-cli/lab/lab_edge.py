"""Edge of the lab (slice 3): what the lab does around the real roles to stand in for the internet.

The VPS gets Headscale, Authelia and Caddy from the real roles (`redemoinho deploy vps`, lab_apply).
What production gets from outside the repo, the lab does here, in the VMs only:

- "public DNS" and trust: `vpn.<domain>` and `auth.<domain>` resolve to the VPS public address of
  the lab in `/etc/hosts` of every VM, and the lab CA goes into the system trust store of every VM
  (Debian `update-ca-certificates`, Arch `update-ca-trust`); the same line goes into the cloud-init
  hosts templates, which rewrite `/etc/hosts` at every boot;
- the `tailscale` package of the NAS (production installs it by hand; the desktop gets it from its
  package list and the VPS from the `base` role);
- the Headscale users of the lab (production creates them by the OIDC login, a browser step), the
  pre-auth keys of the NAS, the desktop and the controller (Headscale creates keys only while it
  runs, so they are made at this point, used once and deleted) and the join of those nodes.

Each node joins with its tag (`tag:homenas`, `tag:homedesktop`); the controller joins as the lab
admin user, without a tag (group:admins). Values never go in argv: keys and scripts go by stdin.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import lab_controller
import lab_instance
import lab_pki
import lab_ssh
import lab_state
from lab_state import Paths
from lab_topology import EDGE_PUBLIC_IP, Topology

HOSTS_MARK = "# redemoinho-lab: DNS público do lab"
CA_NAME = "redemoinho-lab-ca.crt"
NODE_TAGS = {"nas": "tag:homenas", "desktop": "tag:homedesktop"}
KEY_EXPIRATION = "1h"


# The real VPS rules (border_server_sync publishes the same file) minus the per-source rate limit of 80/443:
# in the lab every connection arrives from the slirp gateway 10.0.2.2, so the limit would count
# the whole lab (relay, DERP, control) as one client and cut it off. `firewall_src` points here.
LAB_FIREWALL = "/etc/infra/lab/infra.nft"
FIREWALL_RULES = lab_instance.REPO / "ansible" / "files" / "border-server" / "host" / "nftables" / "infra.nft"


def lab_firewall_rules() -> str:
    lines = FIREWALL_RULES.read_text(encoding="utf-8").splitlines()
    kept = [line for line in lines
            if not ("dport { 80, 443 }" in line and "limit rate" in line)]
    if len(lines) - len(kept) != 2:
        raise EdgeError(f"{FIREWALL_RULES}: esperava duas regras de limite da 80/443, "
                        f"achei {len(lines) - len(kept)}; reveja o firewall do lab")
    return "\n".join(kept) + "\n"


class EdgeError(RuntimeError):
    """A step of the edge phase failed; the message is for the person."""


def edge_names(topology: Topology) -> list[str]:
    return [f"vpn.{topology.domain}", f"auth.{topology.domain}"]


def prepare_script(topology: Topology, paths: Paths, node: str) -> str:
    """Idempotent script: lab CA in the trust store, edge names in /etc/hosts, tailscale present.

    Prints one `changed: <what>` line per change, nothing else on success.
    """
    ca = lab_pki.ca_cert(paths).read_text(encoding="utf-8")
    hosts_line = f"{EDGE_PUBLIC_IP} {' '.join(edge_names(topology))} {HOSTS_MARK}"
    tailscale = ""
    if node == "nas":
        tailscale = """
if ! command -v tailscale >/dev/null 2>&1; then
  . /etc/os-release
  base="https://pkgs.tailscale.com/stable/debian/${VERSION_CODENAME}"
  sudo curl -fsSL -o /usr/share/keyrings/tailscale-archive-keyring.gpg "$base.noarmor.gpg"
  sudo curl -fsSL -o /etc/apt/sources.list.d/tailscale.list "$base.tailscale-keyring.list"
  sudo DEBIAN_FRONTEND=noninteractive apt-get update -qq
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq tailscale >/dev/null
  echo "changed: pacote tailscale (repositório oficial)"
fi"""
    if node == "vps":
        tailscale = f"""
nft_lab=$(cat <<'NFT'
{lab_firewall_rules().rstrip()}
NFT
)
if [ "$(sudo cat {LAB_FIREWALL} 2>/dev/null || true)" != "$nft_lab" ]; then
  printf '%s\\n' "$nft_lab" | sudo install -D -m 0644 /dev/stdin {LAB_FIREWALL}
  echo "changed: regras do firewall do lab (sem o limite da 80/443)"
fi"""
    if node != "vps":
        tailscale += """
if ! systemctl is-enabled --quiet tailscaled || ! systemctl is-active --quiet tailscaled; then
  sudo systemctl enable --now tailscaled
  echo "changed: tailscaled ligado"
fi"""
    return f"""set -euo pipefail
ca=$(cat <<'PEM'
{ca.strip()}
PEM
)
if [ -d /usr/local/share/ca-certificates ]; then
  dest=/usr/local/share/ca-certificates/{CA_NAME}; update="update-ca-certificates"
else
  dest=/etc/ca-certificates/trust-source/anchors/{CA_NAME}; update="update-ca-trust"
fi
if [ "$(sudo cat "$dest" 2>/dev/null || true)" != "$ca" ]; then
  printf '%s\\n' "$ca" | sudo install -D -m 0644 /dev/stdin "$dest"
  sudo $update >/dev/null 2>&1
  # tailscaled (Go) reads the system roots once: a running daemon would keep refusing the CA.
  sudo systemctl try-restart tailscaled 2>/dev/null || true
  echo "changed: CA do lab no repositório de confiança"
fi
line='{hosts_line}'
if ! grep -qxF "$line" /etc/hosts; then
  grep -vF '{HOSTS_MARK}' /etc/hosts | sudo tee /etc/hosts.lab >/dev/null
  printf '%s\\n' "$line" | sudo tee -a /etc/hosts.lab >/dev/null
  sudo chmod 0644 /etc/hosts.lab && sudo mv /etc/hosts.lab /etc/hosts
  echo "changed: nomes da borda em /etc/hosts"
fi
# cloud-init (manage_etc_hosts in the seed) rewrites /etc/hosts at every boot from its template.
for tmpl in /etc/cloud/templates/hosts.*.tmpl; do
  [ -f "$tmpl" ] || continue
  if ! grep -qxF "$line" "$tmpl"; then
    grep -vF '{HOSTS_MARK}' "$tmpl" | sudo tee "$tmpl.lab" >/dev/null
    printf '%s\\n' "$line" | sudo tee -a "$tmpl.lab" >/dev/null
    sudo chmod 0644 "$tmpl.lab" && sudo mv "$tmpl.lab" "$tmpl"
    changed_tmpl=1
  fi
done
if [ -n "${{changed_tmpl:-}}" ]; then echo "changed: nomes da borda no modelo do cloud-init"; fi{tailscale}
"""


def prepare(topology: Topology, paths: Paths, node: str) -> list[str]:
    """Run the preparation on `node`; returns the changes it made."""
    result = lab_ssh.run(topology, paths, node, prepare_script(topology, paths, node))
    return [line.split(":", 1)[1].strip() for line in result.stdout.splitlines()
            if line.startswith("changed:")]


# --- Headscale (on the VPS) -----------------------------------------------------------------

def _headscale(topology: Topology, paths: Paths, args: str, timeout: float = 120) -> str:
    """`headscale <args>` inside the container of the VPS, waiting for it to answer."""
    script = f"""set -euo pipefail
for i in $(seq 1 60); do
  if out=$(sudo docker exec headscale headscale {args} 2>&1); then printf '%s' "$out"; exit 0; fi
  sleep 2
done
printf '%s' "$out" >&2
exit 1
"""
    return lab_ssh.run(topology, paths, "vps", script, timeout=timeout).stdout


def _users(topology: Topology, paths: Paths) -> dict[str, int]:
    """Headscale users (name -> id); `users list -o json` prints `null` when there is none."""
    data = json.loads(_headscale(topology, paths, "users list -o json") or "null") or []
    return {u["name"]: int(u["id"]) for u in data}


def headscale_users(topology: Topology, paths: Paths) -> dict[str, int]:
    """Create the lab users (admin and guest) when missing; returns name -> Headscale id."""
    wanted = list(lab_pki.lab_users(topology))
    users = _users(topology, paths)
    for name in wanted:
        if name not in users:
            _headscale(topology, paths, f"users create {name}")
    users = _users(topology, paths)
    missing = [name for name in wanted if name not in users]
    if missing:
        raise EdgeError(f"o Headscale do lab não criou {', '.join(missing)}")
    return users


def preauth_key(topology: Topology, paths: Paths, owner: str, user_id: int,
                tag: str | None) -> Path:
    """A single-use pre-auth key from the lab Headscale, in `keys/preauth/<owner>.key` (0600)."""
    tags = f" --tags {tag}" if tag else ""
    out = _headscale(topology, paths, f"preauthkeys create --user {user_id}{tags} "
                                      f"--expiration {KEY_EXPIRATION} -o json")
    try:
        key = json.loads(out)["key"]
    except (ValueError, KeyError, TypeError) as exc:
        raise EdgeError("o Headscale do lab não devolveu a chave de pré-registro") from exc
    folder = paths.keys / "preauth"
    lab_state.ensure_private_dir(folder)
    path = folder / f"{owner}.key"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(key)
    return path


# --- tailnet state --------------------------------------------------------------------------

def record_ip(paths: Paths, name: str, ip: str) -> None:
    state = lab_state.read_state(paths)
    tailnet = state.get("tailnet") if isinstance(state.get("tailnet"), dict) else {}
    tailnet[name] = ip
    state["tailnet"] = tailnet
    lab_state.write_state(paths, state)


def node_status(topology: Topology, paths: Paths, node: str) -> dict:
    result = lab_ssh.run(topology, paths, node, "tailscale status --json 2>/dev/null || true",
                         check=False)
    try:
        return json.loads(result.stdout or "{}")
    except ValueError:
        return {}


def node_ip(status: dict) -> str | None:
    ips = (status.get("Self") or {}).get("TailscaleIPs") or []
    v4 = [ip for ip in ips if "." in ip]
    return v4[0] if v4 else None


def join_node(topology: Topology, paths: Paths, node: str, users: dict[str, int]) -> tuple[str, bool]:
    """Join the NAS or the desktop with its tag; returns (tailnet IPv4, joined now)."""
    tag = NODE_TAGS[node]
    status = node_status(topology, paths, node)
    if status.get("BackendState") == "Running" and tag in ((status.get("Self") or {}).get("Tags")
                                                           or []):
        ip = node_ip(status)
        if ip:
            record_ip(paths, node, ip)
            return ip, False
    key = preauth_key(topology, paths, node, users[topology.user], tag)
    try:
        secret = key.read_text(encoding="utf-8").strip()
        script = f"""set -euo pipefail
f=$(sudo mktemp /run/lab-authkey.XXXXXX)
trap 'sudo rm -f "$f"' EXIT
printf '%s' '{secret}' | sudo tee "$f" >/dev/null
sudo tailscale up --login-server=https://vpn.{topology.domain} --auth-key="file:$f" \\
  --hostname={node} --accept-dns=true --timeout=120s
"""
        lab_ssh.run(topology, paths, node, script, timeout=200)
    finally:
        key.unlink(missing_ok=True)
    ip = node_ip(node_status(topology, paths, node))
    if not ip:
        raise EdgeError(f"{node} entrou na tailnet do lab mas não tem IPv4")
    record_ip(paths, node, ip)
    return ip, True


def join_controller(topology: Topology, paths: Paths, users: dict[str, int]) -> tuple[str, bool]:
    """Start the controller and join it as the lab admin (no tag); returns (IPv4, joined now)."""
    lab_controller.start(topology, paths)
    ip = lab_controller.self_ip(paths)
    if ip and lab_controller.status(paths).get("BackendState") == "Running":
        record_ip(paths, "controller", ip)
        return ip, False
    key = preauth_key(topology, paths, "controller", users[topology.user], None)
    try:
        ip = lab_controller.join(topology, paths, key)
    finally:
        key.unlink(missing_ok=True)
    record_ip(paths, "controller", ip)
    return ip, True


def vps_ip(topology: Topology, paths: Paths) -> str | None:
    """Tailnet IPv4 of the VPS once the `tailnet` role joined it with `tag:proxy`."""
    status = node_status(topology, paths, "vps")
    if "tag:proxy" not in ((status.get("Self") or {}).get("Tags") or []):
        return None
    return node_ip(status)


def refresh_instance(topology: Topology, paths: Paths) -> dict[str, str]:
    """Rewrite the synthetic instance with the recorded addresses; returns who goes by tailnet."""
    state = lab_state.read_state(paths)
    ports = {name: spec.get("port") for name, spec in state.get("nodes", {}).items()
             if isinstance(spec.get("port"), int)}
    via = lab_controller.via_tailnet(topology, paths)
    lab_instance.ensure(topology, paths, ports, via)
    return via
