"""Lab PKI and identities: the internal CA, the server certificate and the Authelia users.

The single owner of every key and credential the edge of the lab needs (slice 3), all generated in
the lab state and gone with `destroy`:

- an ECDSA P-256 CA, valid for 30 days and name-constrained to the lab domain, so a leaked lab CA
  cannot sign anything outside `lab.test` even where it is trusted (only the lab VMs trust it);
- the server certificate of `<domain>` and `*.<domain>`, the static certificate the Caddy of the lab
  serves in place of the DNS-01 of production (arch-296: one certificate for every service);
- one password per Authelia user of the lab and the `users.yml` with their pbkdf2-sha512 digests
  (the same format the `border_server_host` role derives for the OIDC client).

Keys and passwords are files `0600` in `keys/` (`0700`); nothing goes through argv or environment.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import subprocess
from pathlib import Path

import lab_state
from lab_state import Paths
from lab_topology import Topology

CA_DAYS = 30
CERT_DAYS = 30
PBKDF2_ITERATIONS = 310000
# Authelia users of the lab: the lab account is the admin (tailnet `vpn` and `admins`); the guest
# exists because the Headscale policy tests need one person in `group:guest`.
GUEST_USER = "convidado"


class PkiError(RuntimeError):
    """The lab CA, certificate or users could not be generated; the message is for the person."""


def pki_dir(paths: Paths) -> Path:
    return paths.keys / "pki"


def ca_cert(paths: Paths) -> Path:
    return pki_dir(paths) / "ca.crt"


def ca_key(paths: Paths) -> Path:
    return pki_dir(paths) / "ca.key"


def server_cert(paths: Paths) -> Path:
    return pki_dir(paths) / "server.crt"


def server_key(paths: Paths) -> Path:
    return pki_dir(paths) / "server.key"


def users_dir(paths: Paths) -> Path:
    return paths.keys / "authelia"


def password_file(paths: Paths, user: str) -> Path:
    return users_dir(paths) / f"{user}.password"


def lab_users(topology: Topology) -> dict[str, list[str]]:
    """Authelia user -> groups. `vpn` lets the user into the tailnet (Headscale `allowed_groups`)."""
    return {topology.user: ["vpn", "admins"], GUEST_USER: ["vpn", "guest"]}


def _openssl(args: list[str], cwd: Path) -> None:
    result = subprocess.run(["openssl", *args], capture_output=True, text=True,
                            stdin=subprocess.DEVNULL, cwd=str(cwd))
    if result.returncode != 0:
        raise PkiError(f"openssl {args[0]} falhou: {result.stderr.strip()[-300:]}")


def _private(path: Path) -> None:
    if path.exists():
        path.chmod(0o600)


def ensure_ca(topology: Topology, paths: Paths, run_id: str) -> bool:
    """Generate the lab CA once; True when created."""
    folder = pki_dir(paths)
    lab_state.ensure_private_dir(folder)
    if ca_cert(paths).is_file() and ca_key(paths).is_file():
        return False
    os.umask(0o077)
    _openssl(["req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
              "-keyout", ca_key(paths).name, "-out", ca_cert(paths).name, "-days", str(CA_DAYS),
              "-subj", f"/CN=Redemoinho lab CA {run_id}",
              "-addext", "basicConstraints=critical,CA:TRUE,pathlen:0",
              "-addext", "keyUsage=critical,keyCertSign,cRLSign",
              "-addext", f"nameConstraints=critical,permitted;DNS:{topology.domain}"], folder)
    _private(ca_key(paths))
    _private(ca_cert(paths))
    return True


def server_names(topology: Topology) -> list[str]:
    return [topology.domain, f"*.{topology.domain}"]


def ensure_server_cert(topology: Topology, paths: Paths) -> bool:
    """Issue the server certificate of the lab names once, signed by the lab CA; True when issued."""
    folder = pki_dir(paths)
    if server_cert(paths).is_file() and server_key(paths).is_file():
        return False
    os.umask(0o077)
    csr = folder / "server.csr"
    ext = folder / "server.ext"
    sans = ",".join(f"DNS:{name}" for name in server_names(topology))
    ext.write_text("basicConstraints=critical,CA:FALSE\n"
                   "keyUsage=critical,digitalSignature\n"
                   "extendedKeyUsage=serverAuth\n"
                   f"subjectAltName={sans}\n", encoding="utf-8")
    try:
        _openssl(["req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                  "-keyout", server_key(paths).name, "-out", csr.name,
                  "-subj", f"/CN={topology.domain}"], folder)
        _openssl(["x509", "-req", "-in", csr.name, "-CA", ca_cert(paths).name, "-CAkey",
                  ca_key(paths).name, "-set_serial", str(secrets.randbits(63)), "-days",
                  str(CERT_DAYS), "-sha256", "-extfile", ext.name, "-out",
                  server_cert(paths).name], folder)
    finally:
        csr.unlink(missing_ok=True)
        ext.unlink(missing_ok=True)
    _private(server_key(paths))
    _private(server_cert(paths))
    return True


def verify_server_cert(paths: Paths) -> None:
    """The server certificate chains to the lab CA (openssl verify)."""
    _openssl(["verify", "-CAfile", ca_cert(paths).name, server_cert(paths).name], pki_dir(paths))


# --- Authelia users -------------------------------------------------------------------------

def _ab64(raw: bytes) -> str:
    """Authelia's adapted base64 (passlib ab64): no padding, `+` becomes `.`."""
    return base64.b64encode(raw).decode().rstrip("=").replace("+", ".")


def pbkdf2_digest(password: str, salt: bytes | None = None,
                  iterations: int = PBKDF2_ITERATIONS) -> str:
    """`$pbkdf2-sha512$<iter>$<salt>$<hash>`, the format the `border_server_host` role writes for Authelia."""
    salt = os.urandom(16) if salt is None else salt
    digest = hashlib.pbkdf2_hmac("sha512", password.encode(), salt, iterations)
    return f"$pbkdf2-sha512${iterations}${_ab64(salt)}${_ab64(digest)}"


def ensure_passwords(topology: Topology, paths: Paths) -> dict[str, str]:
    """One random password per lab user, generated once; returns user -> password."""
    lab_state.ensure_private_dir(users_dir(paths))
    out = {}
    for user in lab_users(topology):
        path = password_file(paths, user)
        if not path.is_file():
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(secrets.token_urlsafe(18) + "\n")
        out[user] = path.read_text(encoding="utf-8").strip()
    return out


def users_yaml(topology: Topology, passwords: dict[str, str]) -> str:
    """`users.yml` of the Authelia file backend; JSON quoting keeps every value a plain scalar."""
    lines = ["# Usuários do Authelia do redemoinho lab (gerados no estado do lab).", "users:"]
    for user, groups in lab_users(topology).items():
        lines += [
            f"  {user}:",
            f"    displayname: {json.dumps(user)}",
            f"    password: {json.dumps(pbkdf2_digest(passwords[user]))}",
            f"    email: {json.dumps(f'{user}@{topology.domain}')}",
            f"    groups: {json.dumps(groups)}",
        ]
    return "\n".join(lines) + "\n"


def ensure(topology: Topology, paths: Paths, run_id: str) -> list[str]:
    """CA, server certificate and passwords; returns what was created now (for the person)."""
    created = []
    if ensure_ca(topology, paths, run_id):
        created.append("CA interna")
    if ensure_server_cert(topology, paths):
        created.append(f"certificado de {', '.join(server_names(topology))}")
    before = {user for user in lab_users(topology) if password_file(paths, user).is_file()}
    ensure_passwords(topology, paths)
    if set(lab_users(topology)) - before:
        created.append("usuários do Authelia")
    return created
