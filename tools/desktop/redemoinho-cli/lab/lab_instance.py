"""Synthetic instance of `redemoinho lab`: the layout of the real `instance/`, born in the lab state.

The single owner of what the lab hands to `redemoinho deploy`: the AT_WS_CONFIG (`config/config.yaml`,
with an absolute `deploy.root` and every host over SSH), the unified `redemoinho.yaml`, the inventory
with `group_vars`/`host_vars`, the NAS manifest, the desktop package list and the sops vault opened by
an age key generated here. Every value comes from the topology or is generated; nothing is read from
the real `instance/`, from `~/.config` or from the person's keys.

Deterministic files are rewritten on every call, so a code change reaches a lab already up. The age
key and the vault are generated once and survive `down`/`up`; they go away with `destroy`.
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

import lab_pki
import lab_reuse
import lab_state
from lab_state import Paths
from lab_topology import EDGE_PUBLIC_IP, Topology

REPO = Path(__file__).resolve().parents[4]
# Folders inside the lab VMs (same places the roles use in production).
VM_PATHS = json.loads((Path(__file__).with_name("vm_paths.json")).read_text(encoding="utf-8"))
MARKER_VALUE = "redemoinho-lab"
VALUES_FILE = "redemoinho.yaml"
VAULT = Path("dotfiles") / "secrets.enc.yaml"
INVENTORY = Path("ansible") / "inventory"
DESKTOP_INVENTORY = Path("hosts") / "desktop" / "ansible" / "inventory"
NAS_MANIFEST = Path("hosts") / "nas" / "deploy.yaml"
DESKTOP_PKGLIST = Path("dotfiles") / "pkg" / "pkglist.txt"
# The probe secret proves the community.sops path end to end: vault -> controller -> 0400 on the VPS.
PROBE_KEY = "lab_probe"
PROBE_DEST = "/etc/redemoinho-lab/probe"
ARTIFACT_ROOT = VM_PATHS["artifact_root"]
VPS_ARTIFACT = f"{ARTIFACT_ROOT}/ansible/files/border-server"
# Before the VPS joins the tailnet of the lab its deploy connects through the management port: the
# conf value BORDER_SERVER_TAILNET_IP becomes `ansible_host` (deploy_vars), so it is the loopback then. Once
# the lab records the tailnet addresses (`lab.json`, key `tailnet`), every value is the real one.
VPS_MANAGEMENT_HOST = "127.0.0.1"
TAILNET_PLACEHOLDER = {"vps": VPS_MANAGEMENT_HOST, "nas": "100.64.0.10", "desktop": "100.64.0.20"}
NAS_PACKAGES = ["ca-certificates", "curl", "jq", "nftables", "openssl", "python3-yaml", "rsync"]
# Slice 4: the stacks of the house the lab runs (services/local-server); the rest of the real manifest is
# hardware or services the lab cases do not exercise.
NAS_STACKS = ("adguard", "caddy")
APPS_ROOT = VM_PATHS["apps_root"]
# Slice 5: the public base list (dotfiles/pkg/arch-base.txt, read on the controller as the role does)
# plus what the lab desktop needs on top: the tools of the earlier slices and the phone (Waydroid,
# from the Arch `extra` repository, as in the real pkglist of the instance).
DESKTOP_PACKAGES = ["git", "jq", "rsync", "tailscale", "waydroid"]
DESKTOP_BASE_LIST = REPO / "dotfiles" / "pkg" / "arch-base.txt"
# The checkout of the desktop VM: the default `trusted_device_checkout` of the roles (~/Repos/redemoinho),
# published by the lab from the working tree (lab_desktop), as the NAS gets its artifact.
DESKTOP_CHECKOUT = "Repos/redemoinho"
DESKTOP_FEATURES = ["bootstrap", "trusted_device_packages", "trusted_device_dotfiles", "trusted_device_theme"]
# Hardware of the real NAS the lab never declares (docs/tools/redemoinho-lab.md, fora do escopo).
NAS_EXCLUDED = ("crypttab", "nut", "cups", "smartctl")
# (host, playbook, inventory relative to the instance); every host goes over SSH.
DEPLOY_HOSTS = (
    ("vps", "ansible/playbooks/site.yml", INVENTORY),
    ("nas", "ansible/playbooks/nas.yml", INVENTORY),
    ("desktop", "ansible/playbooks/site.yml", DESKTOP_INVENTORY),
)
AGE_RECIPIENT = re.compile(r"^# public key: (age1[0-9a-z]{58})$", re.MULTILINE)
HEADER = "# Gerado pelo redemoinho lab; reescrito a cada `up` e `apply`. Instância sintética do lab.\n"
# Edge of the VPS (slice 3): the paths production uses (docs/ansible/vps/host.md).
VPN_ROOT = VM_PATHS["vpn_root"]
SECRETS_ROOT = "/etc/infra/secrets"
STACKS_ENV_ROOT = "/etc/infra/env"
EDGE_STACKS = ["redis", "authelia", "caddy", "headscale"]
TLS_DIR = f"{VPN_ROOT}/caddy/tls"
VAULT_KEYS = ("lab_probe", "lab_tls_cert", "lab_tls_key", "authelia_users_yml")


class InstanceError(RuntimeError):
    """The synthetic instance could not be generated; the message is for the person."""


def tailnet_ips(paths: Paths) -> dict[str, str]:
    """Tailnet addresses the lab recorded (`lab.json`, key `tailnet`): node -> IPv4."""
    raw = lab_state.read_state(paths).get("tailnet", {})
    return {k: v for k, v in raw.items() if isinstance(v, str)} if isinstance(raw, dict) else {}


def instance_values(topology: Topology, tailnet: dict[str, str] | None = None) -> dict:
    """`redemoinho.yaml`: the house values the deploy and the roles read, all synthetic."""
    nas = topology.node("nas")
    ips = {**TAILNET_PLACEHOLDER, **(tailnet or {})}
    return {
        "values": {
            "DOMAIN": topology.domain,
            # The deploy requires them; with TLS `static` the module only builds, no token is used.
            "DNS_PROVIDER": "cloudflare",
            "DNS_MODULE_VERSION": "v0.2.4",
            "DNS_TOKEN_VAULT_KEY": "lab_dns_token",
            "BORDER_SERVER_TAILNET_IP": ips["vps"],
            "VPS_PUBLIC_IP": EDGE_PUBLIC_IP,
            "TAILNET_IP_PC": ips["desktop"],
            "TAILNET_IP_NAS": ips["nas"],
            "BORDER_SERVER_ADMIN_USERS": [topology.user],
            "BORDER_SERVER_GUEST_USERS": [lab_pki.GUEST_USER],
            "BORDER_SERVER_SUITE_APPS": [],
            "LAN_NET": topology.lan_cidr,
            "LOCAL_SERVER_LAN_IP": nas.lan.ip if nas.lan else "",
            "APPS_ROOT": APPS_ROOT,
        },
        "env": {},
        "extensions": [],
    }


def deploy_config(paths: Paths) -> dict:
    """AT_WS_CONFIG: absolute `deploy.root` in the lab state; no host with `ssh: false`.

    `dir: ""` and the absolute inventory keep `deploy_cmd.settings` from mixing a default host with
    the legacy `<root>/hosts/<name>` layout.
    """
    hosts = {}
    for name, playbook, inventory in DEPLOY_HOSTS:
        hosts[name] = {
            "dir": "",
            "ssh": True,
            "playbook": playbook,
            "inventory": str(paths.instance / inventory),
            "workdir": "ansible",
            "limit": name,
        }
    return {"deploy": {"root": str(paths.instance), "hosts": hosts}}


def check_config(paths: Paths, config: dict) -> None:
    """Refuse a config that could resolve the deploy to the person's machine or instance."""
    deploy = config.get("deploy", {})
    root = Path(deploy.get("root", ""))
    if not root.is_absolute() or not _inside(root, paths.root):
        raise InstanceError("deploy.root do lab precisa ser absoluto e dentro do estado do lab")
    for name, spec in deploy.get("hosts", {}).items():
        if spec.get("ssh") is not True:
            raise InstanceError(f"host {name} sem ssh: true; o deploy cairia no host da pessoa")
        if not _inside(Path(spec.get("inventory", "")), paths.instance):
            raise InstanceError(f"inventário de {name} fora da instância do lab")


def _inside(path: Path, root: Path) -> bool:
    try:
        return path.is_absolute() and os.path.commonpath([path, root]) == str(root)
    except ValueError:
        return False


def nas_manifest(topology: Topology) -> dict:
    """NAS manifest of the lab: the core artifact, packages, sshd, the Caddy sync and the house stacks.

    Without `crypttab`, NUT, CUPS and `smartctl`. The `sudoers` section stays out because the role's
    template carries the `smartctl` allowlist. The units, the drop-in and the stacks are the entries of
    the real manifest (`ansible/files/local-server/deploy.example.yaml`) with the lab user's home.
    """
    user = topology.user
    units_dir = f"/home/{user}/.config/systemd/user"
    sync = "ansible/files/trusted-device/systemd/caddy-sync"
    return {
        "version": 1,
        "ssh": "nas",
        "package_manager": "apt",
        "packages": list(NAS_PACKAGES),
        "repos": [{"name": "core", "local": ".", "path": ARTIFACT_ROOT, "owner": user,
                   "group": user}],
        "system_files": [{
            "name": "sshd-sem-senha",
            "repo": "core",
            "source": "ansible/files/local-server/etc/ssh/sshd_config.d/10-sem-senha.conf",
            "dest": "/etc/ssh/sshd_config.d/10-sem-senha.conf",
            "mode": "0644",
            "validate": "sshd -t -f %s",
            "reload": "ssh",
        }],
        "units": [
            {"name": "caddy-sync.service", "repo": "core", "source": f"{sync}.service",
             "dest": f"{units_dir}/caddy-sync.service", "scope": "user", "link": True,
             "enable": False, "start": False, "restart": False},
            {"name": "caddy-sync.timer", "repo": "core", "source": f"{sync}.timer",
             "dest": f"{units_dir}/caddy-sync.timer", "scope": "user", "link": True,
             "enable": True, "start": True, "restart": True},
        ],
        "dropins": [{
            "name": "caddy-sync-nas", "repo": "core",
            "source": "ansible/files/local-server/systemd/user/caddy-sync.service.d/nas.conf",
            "dest": f"{units_dir}/caddy-sync.service.d/nas.conf", "scope": "user",
            "owner": user, "group": user, "mode": "0644", "restart": False,
        }],
        "stacks": [{"name": name, "repo": "core", "file": f"services/local-server/{name}/compose.yaml",
                    "project": name} for name in NAS_STACKS],
    }


def vps_features() -> list[str]:
    """The feature list of the real VPS, in its order (docs/ansible/vps.md)."""
    return ["bootstrap", "border_server_sync", "base", "secrets", "border_server_host", "firewall", "stacks",
            "tailnet", "ssh_lock"]


def vps_edge_vars(topology: Topology, paths: Paths) -> dict:
    """Edge of the VPS: base dirs, secrets, the Caddy TLS swap point, stacks, tailnet and ssh_lock.

    The house values reach the render and the roles through the deploy's extra-vars (deploy_vars),
    as Jinja references, exactly as the real instance does; nothing here is a value of a person.
    """
    render = REPO / "tools" / "desktop" / "redemoinho-cli" / "deploy" / "vps" / "render_border_server.py"
    vault = str(paths.instance / VAULT)
    # $VPN_ROOT/redis is left to the container: the redis image hands it to its own user.
    dirs = [VPN_ROOT, f"{VPN_ROOT}/caddy", f"{VPN_ROOT}/caddy-data", f"{VPN_ROOT}/headscale",
            f"{VPN_ROOT}/apps", f"{VPN_ROOT}/run", f"{VPN_ROOT}/run/headscale",
            "/var/log/infra", "/var/log/infra/caddy"]
    secret_dirs = [SECRETS_ROOT] + [f"{SECRETS_ROOT}/{d}" for d in ("caddy", "authelia",
                                                                     "headscale", "redis")]
    return {
        "border_server_sync_services_src": str(REPO / "services" / "border-server"),
        "base_dirs": ([{"path": d, "mode": "0711" if d == VPN_ROOT else "0755"} for d in dirs]
                      + [{"path": d, "mode": "0700"} for d in secret_dirs]
                      + [{"path": f"{VPN_ROOT}/authelia", "mode": "0700"}]),
        "secrets_files": [
            {"key": PROBE_KEY, "dest": PROBE_DEST, "mode": "0400", "newline": True},
            {"key": "lab_tls_cert", "dest": f"{TLS_DIR}/server.crt", "mode": "0444"},
            {"key": "lab_tls_key", "dest": f"{TLS_DIR}/server.key", "mode": "0400"},
            {"key": "authelia_users_yml", "dest": f"{VPN_ROOT}/authelia/users.yml",
             "mode": "0400"},
        ],
        "secrets_generated": (
            [{"dest": f"{SECRETS_ROOT}/authelia/{name}", "kind": "hex"}
             for name in ("authelia_session_secret", "authelia_storage_key",
                          "authelia_reset_jwt_secret", "authelia_oidc_hmac_secret")]
            + [{"dest": f"{SECRETS_ROOT}/authelia/authelia_oidc_jwk.pem", "kind": "rsa"}]),
        "secrets_env_files": [{"dest": f"{STACKS_ENV_ROOT}/{stack}/.env",
                               "plain": {"VPN_ROOT": VPN_ROOT}} for stack in EDGE_STACKS],
        "border_server_host_src_dir": VPS_ARTIFACT,
        "border_server_host_vpn_root": VPN_ROOT,
        "border_server_host_secrets_root": SECRETS_ROOT,
        "border_server_host_admin_user": topology.user,
        "border_server_host_local_server_ip": "{{ border_server_local_server_tailnet_ip }}",
        # TLS swap point of the Caddy (border_server_host): the lab serves the certificate of its own CA.
        "border_server_host_caddy_tls": "static",
        # The real rules minus the 80/443 rate limit, written by lab_edge.prepare (one source IP).
        "firewall_src": "/etc/infra/lab/infra.nft",
        "stacks_src_dir": VPS_ARTIFACT,
        "stacks_selected": list(EDGE_STACKS),
        "stacks_env_root": STACKS_ENV_ROOT,
        "stacks_secrets_root": SECRETS_ROOT,
        # The Headscale container trusts the CA store of the host (the lab CA is installed there).
        "stacks_compose_overrides": [f"{ARTIFACT_ROOT}/services/border-server/edge/compose.trust-host.yaml"],
        "stacks_render_script": str(render),
        "stacks_render_environment": {
            "VPN_DOMAIN": "{{ border_server_domain }}",
            "BORDER_SERVER_TAILNET_IP": "{{ BORDER_SERVER_TAILNET_IP }}",
            "VPS_PUBLIC_IP": "{{ vps_public_ip }}",
            "TRUSTED_DEVICE_TAILNET_IP": "{{ vps_desktop_tailnet_ip }}",
            "LOCAL_SERVER_TAILNET_IP": "{{ border_server_local_server_tailnet_ip }}",
            "VPN_ADMIN_USERS_JSON": "{{ vps_admin_users | to_json }}",
            "VPN_GUEST_USERS_JSON": "{{ vps_guest_users | to_json }}",
            "BORDER_SERVER_SUITE_APPS_JSON": "{{ vps_suite_apps | to_json }}",
        },
        "stacks_render_outputs": [
            {"src": "internal.caddy", "dest": f"{VPN_ROOT}/caddy/internal.caddy"},
            {"src": "policy.hujson", "dest": f"{VPS_ARTIFACT}/host/headscale/policy.hujson"},
            {"src": "config.yaml", "dest": f"{VPS_ARTIFACT}/host/headscale/config.yaml"},
            {"src": "extra-records.json", "dest": f"{VPN_ROOT}/headscale/extra-records.json"},
            {"src": "apps.json", "dest": f"{VPN_ROOT}/apps/apps.json"},
        ],
        "stacks_config_restart_script": f"{VPS_ARTIFACT}/cloud-init/config-restart.sh",
        "tailnet_domain": topology.domain,
        "tailnet_user": topology.user,
        "tailnet_hostname": "vps",
        "tailnet_tag": "tag:proxy",
        "ssh_lock_tag": "tag:proxy",
        "border_server_recovery_path": ("lab descartável: sem console; `redemoinho lab destroy` e `up` "
                              "recriam a VPS do zero"),
        # The controller is a userspace tailscaled (no tun): the probe is a fresh SSH connection
        # through the inventory, which reaches the VPS only by its tailnet address.
        "ssh_lock_controller_probe": "connection",
    }


def host_vars(topology: Topology, paths: Paths) -> dict[str, dict[str, dict]]:
    """`host_vars/<node>/{features,vars}.yml` of each node: the required variables of its roles."""
    user = topology.user
    pubkey = str(paths.ssh_key.with_suffix(".pub"))
    inst = paths.instance
    return {
        "vps": {
            "features": {"redemoinho_features": vps_features()},
            "vars": {
                "bootstrap_admin_user": user,
                "bootstrap_pubkey_file": pubkey,
                "bootstrap_admin_groups": ["sudo"],
                "border_server_sync_dest": VPS_ARTIFACT,
                "base_src_dir": VPS_ARTIFACT,
                "base_admin_user": user,
                "secrets_sops_file": str(inst / VAULT),
                **vps_edge_vars(topology, paths),
            },
        },
        "nas": {
            "vars": {
                "local_server_manifest_file": str(inst / NAS_MANIFEST),
                "local_server_values_file": str(inst / VALUES_FILE),
                "local_server_user": user,
                "local_server_home": f"/home/{user}",
                "admin_user_name": user,
                # Slice 4: the Redemoinho API (role `api`) and the static side of the TLS swap point of
                # the NAS Caddy (arch-301): the certificate of the lab CA, never DNS-01.
                "api_enabled": True,
                "api_ca_dir": str(paths.keys / "api"),
                "api_src_dir": f"{ARTIFACT_ROOT}/apps/redemoinho/backend",
                "local_server_caddy_tls": "static",
            },
        },
        "desktop": {
            "features": {"redemoinho_features": list(DESKTOP_FEATURES)},
            "vars": {
                "bootstrap_admin_user": user,
                "bootstrap_pubkey_file": pubkey,
                "bootstrap_admin_groups": ["wheel"],
                "trusted_device_home": f"/home/{user}",
                "trusted_device_checkout": f"/home/{user}/{DESKTOP_CHECKOUT}",
                "trusted_device_packages_files": [str(inst / DESKTOP_PKGLIST)],
                # The role reads the lists on the controller (production: the desktop itself); in
                # the lab the controller is the host, so the base list is the one of this checkout.
                "trusted_device_packages_base_files": [str(DESKTOP_BASE_LIST)],
                # `redemoinho theme` of the published checkout (production links ~/.local/bin by
                # `redemoinho harness update`); no reload: the apply runs outside the Sway session.
                "trusted_device_theme_command": (f"/home/{user}/{DESKTOP_CHECKOUT}/tools/desktop/"
                                          "redemoinho-cli/redemoinho"),
                "trusted_device_theme_reload": False,
            },
        },
    }


def proxy_command(paths: Paths) -> str:
    """SSH ProxyCommand through the controller's userspace tailscaled (lab_controller owns it)."""
    import lab_controller

    return lab_controller.proxy_command(paths)


def connection(topology: Topology, paths: Paths, port: int, tailnet_ip: str | None = None) -> dict:
    """How the controller reaches a node now: by its tailnet address through the controller's
    userspace tailscaled once the lab recorded one, otherwise the management port on 127.0.0.1."""
    if tailnet_ip:
        return {"ansible_host": tailnet_ip, "ansible_port": 22, "ansible_user": topology.user,
                "ansible_ssh_common_args": f"-o ProxyCommand={json.dumps(proxy_command(paths))}"}
    conn = {"ansible_host": "127.0.0.1", "ansible_port": port, "ansible_user": topology.user}
    if topology_vps_known(paths, topology, port):
        # The VPS deploy forces ansible_host to BORDER_SERVER_TAILNET_IP (extra var), which is the recorded
        # tailnet address once known: by management, the relay pipes SSH to 127.0.0.1:<port>
        # whatever host ssh was given.
        relay = f"{sys.executable} -I {Path(__file__).resolve().parent / 'redemoinho-lab'}"
        conn["ansible_ssh_common_args"] = f"-o ProxyCommand={json.dumps(f'{relay} relay {port}')}"
    return conn


def topology_vps_known(paths: Paths, topology: Topology, port: int) -> bool:
    """True when `port` is the VPS management port and the VPS already has a tailnet address."""
    state = lab_state.read_state(paths)
    return (state.get("nodes", {}).get("vps", {}).get("port") == port
            and "vps" in tailnet_ips(paths) and "vps" in topology.names())


def write_yaml(path: Path, data: dict) -> None:
    """Write `data` with the CLI's YAML subset, checked to read back the same, mode 0600."""
    yaml_min = lab_reuse.yaml_min()
    text = yaml_min.dumps(data)
    if yaml_min.loads(text) != data:
        raise InstanceError(f"YAML de {path.name} não relê igual")
    write_text(path, HEADER + text)


def write_text(path: Path, text: str) -> None:
    lab_state.ensure_private_dir(path.parent)
    tmp = path.with_name(f".{path.name}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(tmp, path)


def _inventory(paths: Paths, root: Path, hosts: list[str], topology: Topology) -> None:
    write_yaml(root / "hosts.yml", {"all": {"hosts": {name: {} for name in hosts}}})
    write_yaml(root / "group_vars" / "all.yml", {"redemoinho_instance_marker": MARKER_VALUE})
    for name in hosts:
        for kind, data in host_vars(topology, paths)[name].items():
            write_yaml(root / "host_vars" / name / f"{kind}.yml", data)


def write_connections(topology: Topology, paths: Paths, ports: dict[str, int],
                      via_tailnet: dict[str, str] | None = None) -> None:
    """`host_vars/<node>/connection.yml` from the current management ports (they change on `up`)
    or, for the nodes in `via_tailnet`, from their tailnet address."""
    via_tailnet = via_tailnet or {}
    for name, port in ports.items():
        base = paths.instance / (DESKTOP_INVENTORY if name == "desktop" else INVENTORY)
        write_yaml(base / "host_vars" / name / "connection.yml",
                   connection(topology, paths, port, via_tailnet.get(name)))


# --- age key and vault ----------------------------------------------------------------------

def age_recipient(paths: Paths) -> str:
    match = AGE_RECIPIENT.search(paths.age_key.read_text(encoding="utf-8"))
    if not match:
        raise InstanceError(f"chave age do lab sem a linha de chave pública: {paths.age_key}")
    return match.group(1)


def sops_env(paths: Paths, base: dict[str, str] | None = None) -> dict[str, str]:
    """Environment for sops: the lab age key only; the person's SOPS_* never pass."""
    env = {k: v for k, v in (os.environ if base is None else base).items()
           if not k.startswith("SOPS_")}
    env["SOPS_AGE_KEY_FILE"] = str(paths.age_key)
    return env


def probe_file(paths: Paths) -> Path:
    return paths.keys / "probe.txt"


def vault_plain(topology: Topology, paths: Paths) -> dict[str, str]:
    """Every value of the lab vault, read from the generated files in `keys/` (all `0600`)."""
    probe = probe_file(paths)
    if not probe.is_file():
        write_text(probe, secrets.token_hex(16) + "\n")
    users = lab_pki.users_dir(paths) / "users.yml"
    if not users.is_file():
        write_text(users, lab_pki.users_yaml(topology, lab_pki.ensure_passwords(topology, paths)))
    plain = {
        "lab_probe": probe.read_text(encoding="utf-8").strip(),
        "lab_tls_cert": lab_pki.server_cert(paths).read_text(encoding="utf-8"),
        "lab_tls_key": lab_pki.server_key(paths).read_text(encoding="utf-8"),
        "authelia_users_yml": users.read_text(encoding="utf-8"),
    }
    assert tuple(plain) == VAULT_KEYS
    return plain


def vault_stamp(plain: dict[str, str]) -> str:
    """sha256 of the vault content; a change (new key, new certificate) re-encrypts the vault."""
    return hashlib.sha256(json.dumps(plain, sort_keys=True).encode()).hexdigest()


def ensure_age_key(paths: Paths) -> bool:
    lab_state.ensure_private_dir(paths.keys)
    if paths.age_key.exists():
        return False
    result = subprocess.run(["age-keygen", "-o", str(paths.age_key)], capture_output=True,
                            text=True, stdin=subprocess.DEVNULL)
    if result.returncode != 0:
        raise InstanceError(f"age-keygen falhou: {result.stderr.strip()[-300:]}")
    paths.age_key.chmod(0o600)
    return True


def ensure_vault(topology: Topology, paths: Paths) -> bool:
    """Generate the lab age key once and (re)encrypt the sops vault when its content changed.

    True when something was created. The plaintext goes by a `0600` JSON file in the `0700` state,
    never by argv or environment, and is deleted right after; a vault without the `sops:` block or
    with any value in it is deleted and the call fails.
    """
    created = ensure_age_key(paths)
    vault = paths.instance / VAULT
    stamp_file = paths.keys / "vault.sha256"
    plain = vault_plain(topology, paths)
    stamp = vault_stamp(plain)
    if vault.exists() and stamp_file.is_file() and \
            stamp_file.read_text(encoding="utf-8").strip() == stamp:
        return created
    recipient = age_recipient(paths)
    lab_state.ensure_private_dir(paths.tmp)
    lab_state.ensure_private_dir(vault.parent)
    plain_file = paths.tmp / "vault.plain.json"
    try:
        write_text(plain_file, json.dumps(plain, indent=2) + "\n")
        result = subprocess.run(
            ["sops", "--encrypt", "--age", recipient, "--input-type", "json", "--output-type",
             "yaml", "--output", str(vault), str(plain_file)],
            capture_output=True, text=True, stdin=subprocess.DEVNULL, cwd=str(paths.root),
            env=sops_env(paths))
    finally:
        plain_file.unlink(missing_ok=True)
    if result.returncode != 0 or not vault.is_file():
        vault.unlink(missing_ok=True)
        raise InstanceError(f"sops falhou ao cifrar o cofre do lab: {result.stderr.strip()[-300:]}")
    text = vault.read_text(encoding="utf-8")
    leaked = [key for key, value in plain.items()
              if any(line.strip() and line.strip() in text for line in value.splitlines()
                     if len(line.strip()) >= 16)]
    if leaked or "\nsops:" not in "\n" + text:
        vault.unlink(missing_ok=True)
        raise InstanceError("o cofre do lab não saiu cifrado pelo sops; apaguei")
    vault.chmod(0o600)
    write_text(stamp_file, stamp + "\n")
    return True


# --- entry ----------------------------------------------------------------------------------

def ensure(topology: Topology, paths: Paths, ports: dict[str, int] | None = None,
           via_tailnet: dict[str, str] | None = None) -> bool:
    """Write the whole synthetic instance and the AT_WS_CONFIG; True when the vault was created.

    `via_tailnet` (node -> tailnet address) switches those nodes' connection to the tailnet.
    """
    for directory in (paths.instance, paths.config_dir, paths.ws_state, paths.keys, paths.tmp):
        lab_state.ensure_private_dir(directory)
    run_id = lab_state.read_state(paths).get("run_id") or "000000000000"
    lab_pki.ensure(topology, paths, run_id)
    config = deploy_config(paths)
    check_config(paths, config)
    write_yaml(paths.config_file, config)
    write_yaml(paths.instance / VALUES_FILE, instance_values(topology, tailnet_ips(paths)))
    names = topology.names()
    _inventory(paths, paths.instance / INVENTORY, [n for n in ("vps", "nas") if n in names],
               topology)
    if "desktop" in names:
        _inventory(paths, paths.instance / DESKTOP_INVENTORY, ["desktop"], topology)
    write_yaml(paths.instance / NAS_MANIFEST, nas_manifest(topology))
    write_text(paths.instance / DESKTOP_PKGLIST,
               "# Acréscimo do desktop do lab ao dotfiles/pkg/arch-base.txt público (fatia 5).\n"
               + "".join(f"{name}\n" for name in DESKTOP_PACKAGES))
    created = ensure_vault(topology, paths)
    if ports:
        write_connections(topology, paths, ports, via_tailnet)
    return created
