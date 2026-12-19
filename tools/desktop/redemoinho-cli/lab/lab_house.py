"""House of the lab (slice 4): what the lab does around the real NAS roles.

The NAS gets AdGuard, the Caddy and the panel API from the real roles (`nas.yml`: role `nas` with the
lab manifest, role `panel`). What production gets from outside the repo, the lab does here:

- the panel CA (mTLS of devices) is the one of `apps/panel/backend/pki.py` and `admin.py`, always with
  `--ca-dir` in the lab state (`keys/painel/`); the deploy package of the `panel` role comes from the
  real `prepare-deploy.sh` with `PANEL_CA_DIR`/`PANEL_STAGE_DIR` in the lab, never from the person's
  `~/.config/painel` (`check_ca_dir` refuses it, and `XDG_CONFIG_HOME` points into the lab too). The
  CA passphrase is a lab file `0600`, fed to `admin.py` by stdin in a session without a terminal
  (getpass falls back to stdin), never by argv or environment;
- Docker from the official repository (production installed it by hand on the NAS; the VPS gets it from
  the `base` role), the login user in the `docker` group and lingering for the user units;
- the static TLS certificate of the lab in the Caddy site (`tls-server.crt`/`.key`, the `static` side of
  the swap point, arch-301), the empty `~/.config/caddy/.env` the compose requires (no Cloudflare token)
  and the writable data folders of the Caddy;
- the AdGuard configuration: production keeps it as AdGuard state, and resolves the service names by the
  public DNS (Cloudflare, arch-209); the lab writes a minimal config whose rewrites stand in for that
  public DNS (`*.<domain>` to the NAS, `apps.` to the VPS by tailnet, `vpn.`/`auth.` to the edge);
- after the NAS joins the tailnet, the first `caddy-sync` run (the timer does the next ones).

Values never go in argv: keys, certificates and scripts go by stdin.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

import lab_instance
import lab_pki
import lab_ssh
import lab_state
from lab_state import Paths
from lab_topology import EDGE_PUBLIC_IP, Topology

REPO = lab_instance.REPO
ADMIN = REPO / "apps" / "panel" / "backend" / "admin.py"
PREPARE = REPO / "ansible" / "roles" / "panel" / "files" / "prepare-deploy.sh"
PANEL_CONFIG = Path("apps") / "panel" / "config.json"
PANEL_HOST = "painel"
PANEL_FILES = ("ca.pem", "revoked.txt", "upstream.env", "netmap.json")
# The static side of the TLS swap point of the NAS Caddy (render.STATIC_TLS_FILES, arch-301).
STATIC_TLS = ("tls-server.crt", "tls-server.key")
APPS_ROOT = "/srv/apps"
ADGUARD_UID, ADGUARD_GID = 950, 944
ADGUARD_STAMP = ".redemoinho-lab.sha256"
# Config schema of adguard/adguardhome:v1.0.0 (the tag of services/nas/adguard/compose.yaml).
ADGUARD_SCHEMA = 35
SCRUB_PREFIXES = ("PANEL_", "PAINEL_", "REDEMOINHO_", "XDG_CONFIG_HOME")
SERIAL = re.compile(r"série:\s+([0-9A-Fa-f]+)")


class HouseError(RuntimeError):
    """A step of the house phase failed; the message is for the person."""


# --- panel CA (host side) -------------------------------------------------------------------

def panel_ca_dir(paths: Paths) -> Path:
    return paths.keys / "painel"


def person_panel_dirs(environ: dict[str, str] | None = None) -> list[Path]:
    """Where the person's panel CA lives (`pki.config_dir`): `~/.config/painel` and the XDG one."""
    env = os.environ if environ is None else environ
    dirs = [Path(env.get("HOME", str(Path.home()))) / ".config" / "painel"]
    if env.get("XDG_CONFIG_HOME"):
        dirs.append(Path(env["XDG_CONFIG_HOME"]) / "painel")
    return dirs


def check_ca_dir(paths: Paths, ca_dir: Path, environ: dict[str, str] | None = None) -> Path:
    """The lab panel CA is inside the lab state and is never the person's panel CA."""
    resolved = Path(os.path.realpath(ca_dir))
    root = Path(os.path.realpath(paths.root))
    if not resolved.is_absolute() or os.path.commonpath([resolved, root]) != str(root):
        raise HouseError(f"a CA do painel do lab precisa ficar no estado do lab, não em {ca_dir}")
    for person in person_panel_dirs(environ):
        real = Path(os.path.realpath(person))
        if resolved == real or os.path.commonpath([resolved, real]) == str(real):
            raise HouseError("a CA do painel do lab resolveu para a pasta da CA do painel da pessoa")
    return resolved


def stage_dir(paths: Paths) -> Path:
    return paths.instance / lab_instance.PANEL_DEPLOY


def panel_env(paths: Paths, base: dict[str, str] | None = None) -> dict[str, str]:
    """Environment of `admin.py` and `prepare-deploy.sh`: every path of the panel in the lab."""
    source = os.environ if base is None else base
    env = {k: v for k, v in source.items() if not k.startswith(SCRUB_PREFIXES)}
    env.update({
        "PANEL_CA_DIR": str(check_ca_dir(paths, panel_ca_dir(paths), source)),
        "PANEL_STAGE_DIR": str(stage_dir(paths)),
        "REDEMOINHO_PANEL_CONFIG": str(paths.instance / PANEL_CONFIG),
        # Even a default lookup of pki.config_dir() lands in the lab, never in ~/.config/painel.
        "XDG_CONFIG_HOME": str(paths.root / "xdg-config"),
        "TMPDIR": str(paths.tmp),
    })
    return env


def passphrase(paths: Paths) -> str:
    """The lab panel CA passphrase, generated once in `keys/` (0600)."""
    path = paths.keys / "painel.passphrase"
    if not path.is_file():
        lab_state.ensure_private_dir(paths.keys)
        lab_instance.write_text(path, secrets.token_urlsafe(24) + "\n")
    return path.read_text(encoding="utf-8").strip()


def _run(paths: Paths, argv: list[str], answers: int) -> subprocess.CompletedProcess:
    """Run a panel CLI with the passphrase `answers` times on stdin and no controlling terminal."""
    lab_state.ensure_private_dir(paths.tmp)
    lab_state.ensure_private_dir(paths.root / "xdg-config")
    secret = passphrase(paths)
    return subprocess.run(argv, input="".join(f"{secret}\n" for _ in range(answers)),
                          capture_output=True, text=True, env=panel_env(paths),
                          cwd=str(paths.root), start_new_session=True, timeout=300)


def admin(paths: Paths, args: list[str], answers: int = 1) -> subprocess.CompletedProcess:
    """`admin.py --ca-dir <lab> <args>`; fails with the CLI's own message."""
    ca_dir = check_ca_dir(paths, panel_ca_dir(paths))
    result = _run(paths, [sys.executable, "-I", str(ADMIN), "--ca-dir", str(ca_dir), *args],
                  answers)
    if result.returncode != 0:
        raise HouseError(f"admin.py {args[0]} falhou: {(result.stderr or result.stdout).strip()[-300:]}")
    return result


def panel_config(topology: Topology) -> dict:
    return {"api_url": f"https://{PANEL_HOST}.{topology.domain}"}


def _stage_digest(paths: Paths) -> str:
    digest = hashlib.sha256()
    for name in PANEL_FILES:
        path = stage_dir(paths) / name
        digest.update(path.read_bytes() if path.is_file() else b"-")
    return digest.hexdigest()


def _stage_current(paths: Paths, ca_dir: Path) -> bool:
    """The package has every file and carries the CA and the revocation list of the lab CA now."""
    stage = stage_dir(paths)
    if any(not (stage / name).is_file() for name in PANEL_FILES):
        return False
    return all((ca_dir / name).is_file() and (ca_dir / name).read_bytes() == (stage / name).read_bytes()
               for name in ("ca.pem", "revoked.txt"))


def ensure_panel(topology: Topology, paths: Paths) -> list[str]:
    """Panel CA of the lab, admin certificate and the deploy package of the `panel` role."""
    changes = []
    lab_instance.write_text(paths.instance / PANEL_CONFIG,
                            json.dumps(panel_config(topology), indent=2) + "\n")
    ca_dir = check_ca_dir(paths, panel_ca_dir(paths))
    lab_state.ensure_private_dir(ca_dir)
    if not (ca_dir / "ca.pem").is_file():
        admin(paths, ["init", "--common-name", "Painel CA redemoinho lab"], answers=2)
        changes.append("CA do painel do lab")
    had_admin = (ca_dir / "admin.pem").is_file()
    if had_admin and _stage_current(paths, ca_dir):
        return changes  # the script regenerates netmap.json (a timestamp): run it only when needed
    before = _stage_digest(paths)
    result = _run(paths, ["bash", str(PREPARE)], answers=1)
    if result.returncode != 0:
        raise HouseError(f"prepare-deploy.sh falhou: {(result.stderr or result.stdout).strip()[-400:]}")
    missing = [name for name in PANEL_FILES if not (stage_dir(paths) / name).is_file()]
    if missing or not (ca_dir / "admin.pem").is_file():
        raise HouseError(f"prepare-deploy.sh não deixou o pacote completo: {', '.join(missing)}")
    if not had_admin:
        changes.append("certificado de admin do painel (CN painel-admin)")
    if _stage_digest(paths) != before:
        changes.append(f"pacote do painel em {stage_dir(paths)}")
    return changes


def sign_csr(paths: Paths, csr: str, name: str) -> tuple[str, str]:
    """Sign a CSR with the lab panel CA (`admin.py sign`); returns (PEM, serial in hex)."""
    lab_state.ensure_private_dir(paths.tmp)
    csr_file = paths.tmp / f"{name}.csr"
    out = paths.tmp / f"{name}.pem"
    out.unlink(missing_ok=True)
    try:
        lab_instance.write_text(csr_file, csr)
        result = admin(paths, ["sign", str(csr_file), "--out", str(out)])
        pem = out.read_text(encoding="utf-8")
    finally:
        csr_file.unlink(missing_ok=True)
        out.unlink(missing_ok=True)
    match = SERIAL.search(result.stdout)
    if not match:
        raise HouseError("admin.py sign não mostrou a série emitida")
    return pem, match.group(1)


def revoke(paths: Paths, serial: str) -> None:
    admin(paths, ["revoke", serial])


def agent_certificate(paths: Paths, host: str) -> tuple[Path, Path]:
    """Agent certificate of `host` (CN painel-agent-<host>, sec-096), issued once by the lab CA."""
    folder = paths.keys / "painel-agents" / host
    lab_state.ensure_private_dir(folder)
    cert, key = folder / "agent.pem", folder / "agent.key"
    if cert.is_file() and key.is_file():
        return cert, key
    os.umask(0o077)
    for args in (["ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", key.name],
                 ["req", "-new", "-key", key.name, "-subj", f"/CN=painel-agent-{host}", "-out",
                  "agent.csr"]):
        done = subprocess.run(["openssl", *args], cwd=str(folder), capture_output=True, text=True)
        if done.returncode != 0:
            raise HouseError(f"openssl {args[0]} falhou: {done.stderr.strip()[-200:]}")
    pem, _ = sign_csr(paths, (folder / "agent.csr").read_text(encoding="utf-8"), f"agent-{host}")
    (folder / "agent.csr").unlink(missing_ok=True)
    lab_instance.write_text(cert, pem)
    return cert, key


# --- NAS (VM side) --------------------------------------------------------------------------

def dns_rewrites(topology: Topology, ips: dict[str, str]) -> list[tuple[str, str]]:
    """The public DNS of the lab, as AdGuard rewrites (production: Cloudflare A records)."""
    domain = topology.domain
    rows = [(f"vpn.{domain}", EDGE_PUBLIC_IP), (f"auth.{domain}", EDGE_PUBLIC_IP)]
    if ips.get("vps"):
        rows.append((f"apps.{domain}", ips["vps"]))
    if ips.get("nas"):
        rows.append((f"*.{domain}", ips["nas"]))
    return rows


def adguard_config(topology: Topology, ips: dict[str, str]) -> str:
    """Minimal AdGuardHome.yaml: DNS on the NAS LAN and tailnet addresses, web UI on loopback (the
    Caddy route), Quad9 by DoT as upstream (services/nas/adguard) and the lab rewrites."""
    nas = topology.node("nas")
    binds = [nas.lan.ip] if nas.lan else []
    if ips.get("nas"):
        binds.append(ips["nas"])
    lines = ["# Gerado pelo redemoinho lab: AdGuard do NAS do lab (a produção mantém o estado do",
             "# próprio AdGuard). As reescritas fazem o papel do DNS público (Cloudflare).",
             "http:", "  address: 127.0.0.1:3000", "users: []", "dns:", "  bind_hosts:"]
    lines += [f"    - {ip}" for ip in binds]
    lines += ["  port: 53", "  upstream_dns:", "    - tls://dns.quad9.net", "  bootstrap_dns:",
              "    - 9.9.9.9", "    - 149.112.112.112", "filtering:", "  protection_enabled: true",
              "  filtering_enabled: true", "  rewrites_enabled: true", "  rewrites:"]
    for domain, answer in dns_rewrites(topology, ips):
        lines += [f"    - domain: '{domain}'", f"      answer: {answer}", "      enabled: true"]
    # Without the schema version AdGuard migrates from version 0 and mangles the lists.
    lines.append(f"schema_version: {ADGUARD_SCHEMA}")
    return "\n".join(lines) + "\n"


def _adguard_script(topology: Topology, ips: dict[str, str]) -> str:
    """Write the AdGuard config when the lab's version changed (AdGuard rewrites the file itself,
    so the lab compares its own stamp, not the file) and restart the container if it exists."""
    text = adguard_config(topology, ips)
    stamp = hashlib.sha256(text.encode()).hexdigest()
    conf = f"{APPS_ROOT}/adguard/conf"
    return f"""
sudo install -d -m 0755 {APPS_ROOT} {APPS_ROOT}/adguard
for d in work conf; do
  if [ ! -d {APPS_ROOT}/adguard/$d ]; then
    sudo install -d -o {ADGUARD_UID} -g {ADGUARD_GID} -m 0750 {APPS_ROOT}/adguard/$d
    echo "changed: pasta {APPS_ROOT}/adguard/$d"
  fi
done
if [ "$(sudo cat {conf}/{ADGUARD_STAMP} 2>/dev/null || true)" != "{stamp}" ]; then
  sudo install -o {ADGUARD_UID} -g {ADGUARD_GID} -m 0640 /dev/stdin {conf}/AdGuardHome.yaml <<'YAML'
{text.rstrip()}
YAML
  echo "{stamp}" | sudo install -m 0644 /dev/stdin {conf}/{ADGUARD_STAMP}
  ids=$(sudo docker ps -aq --filter label=com.docker.compose.project=adguard 2>/dev/null || true)
  if [ -n "$ids" ]; then sudo docker restart $ids >/dev/null; fi
  echo "changed: configuração do AdGuard do lab"
fi"""


def prepare_script(topology: Topology, paths: Paths) -> str:
    """Idempotent script run on the NAS before the roles; one `changed: <what>` line per change."""
    user = topology.user
    home = f"/home/{user}"
    cert = lab_pki.server_cert(paths).read_text(encoding="utf-8").strip()
    key = lab_pki.server_key(paths).read_text(encoding="utf-8").strip()
    site = f"{home}/.config/caddy/site"
    ips = lab_instance.tailnet_ips(paths)
    return f"""set -euo pipefail
if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  . /etc/os-release
  sudo install -d -m 0755 /etc/apt/keyrings
  sudo curl -fsSL -o /etc/apt/keyrings/docker.asc https://download.docker.com/linux/debian/gpg
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian ${{VERSION_CODENAME}} stable" \\
    | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  sudo DEBIAN_FRONTEND=noninteractive apt-get update -qq
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq docker-ce docker-ce-cli containerd.io \\
    docker-compose-plugin >/dev/null
  sudo systemctl enable --now docker
  echo "changed: docker (repositório oficial)"
fi
if ! id -nG {user} | tr ' ' '\\n' | grep -qx docker; then
  sudo usermod -aG docker {user}
  echo "changed: {user} no grupo docker"
fi
if [ ! -e /var/lib/systemd/linger/{user} ]; then
  sudo loginctl enable-linger {user}
  echo "changed: linger de {user} (units de usuário)"
fi
# ~/.config/caddy is 0700 (stack role); the site is 0755 (panel role: the container reads it).
install -d -m 0700 {home}/.config/caddy
install -d -m 0755 {site}
if [ ! -f {home}/.config/caddy/.env ]; then
  install -m 0600 /dev/null {home}/.config/caddy/.env
  echo "changed: ~/.config/caddy/.env vazio (TLS static, sem token)"
fi
for d in {home}/.local/share/caddy {home}/.local/state/caddy; do
  if [ ! -d "$d" ] || [ "$(stat -c %a "$d")" != 770 ]; then
    install -d -m 0770 "$d"
    echo "changed: pasta $d com g+w"
  fi
done
crt=$(cat <<'PEM'
{cert}
PEM
)
if [ "$(cat {site}/{STATIC_TLS[0]} 2>/dev/null || true)" != "$crt" ]; then
  printf '%s\\n' "$crt" | install -m 0644 /dev/stdin {site}/{STATIC_TLS[0]}
  echo "changed: certificado TLS do lab no site do Caddy"
fi
key=$(cat <<'PEM'
{key}
PEM
)
if [ "$(cat {site}/{STATIC_TLS[1]} 2>/dev/null || true)" != "$key" ]; then
  printf '%s\\n' "$key" | install -m 0640 /dev/stdin {site}/{STATIC_TLS[1]}
  echo "changed: chave TLS do lab no site do Caddy"
fi
{_adguard_script(topology, ips)}
"""


def finish_script(topology: Topology, paths: Paths) -> str:
    """After the join: AdGuard with the tailnet address and one run of the real `caddy-sync`."""
    user = topology.user
    ips = lab_instance.tailnet_ips(paths)
    return f"""set -euo pipefail
{_adguard_script(topology, ips)}
uid=$(id -u {user})
export XDG_RUNTIME_DIR=/run/user/$uid
# A user manager started before the docker group was added keeps the old groups: restart it.
pid=$(pgrep -u {user} -xo systemd || true)
gid=$(getent group docker | cut -d: -f3)
if [ -n "$pid" ] && ! sudo grep -E '^Groups:' /proc/$pid/status | tr '\\t ' '\\n\\n' | grep -qx "$gid"; then
  sudo systemctl restart user@$uid
  echo "changed: gerenciador de units de {user} religado (grupo docker)"
fi
site=/home/{user}/.config/caddy/site
before=$(stat -c %Y $site/desktop-nas.caddy $site/admin-ips.caddy 2>/dev/null || true)
if ! systemctl --user start caddy-sync.service; then
  journalctl --user -u caddy-sync.service -n 30 --no-pager >&2 || true
  systemctl --user status caddy-sync.service --no-pager >&2 || true
  exit 1
fi
if [ "$(stat -c %Y $site/desktop-nas.caddy $site/admin-ips.caddy 2>/dev/null || true)" != "$before" ]; then
  echo "changed: Caddyfile do NAS gerado pelo caddy-sync"
fi
"""


def _changes(stdout: str) -> list[str]:
    return [line.split(":", 1)[1].strip() for line in stdout.splitlines()
            if line.startswith("changed:")]


def prepare(topology: Topology, paths: Paths) -> list[str]:
    """Host side (panel CA and package) and NAS side (Docker, Caddy site, AdGuard) before the roles."""
    changes = ensure_panel(topology, paths)
    result = lab_ssh.run(topology, paths, "nas", prepare_script(topology, paths), timeout=900)
    return changes + _changes(result.stdout)


def finish(topology: Topology, paths: Paths) -> list[str]:
    result = lab_ssh.run(topology, paths, "nas", finish_script(topology, paths), timeout=300)
    return _changes(result.stdout)
