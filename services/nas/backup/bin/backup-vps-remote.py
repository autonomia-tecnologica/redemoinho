#!/usr/bin/env python3
"""Lado da VPS do backup diário (itens 56/63 e 126). Roda NA VPS, não no NAS.

O deploy.sh copia este arquivo para /srv/infra/backup/backup-vps-remote.py. A chave do NAS em
/home/admin/.ssh/authorized_keys força o comando (só este; sem shell):

    command="sudo -n /usr/bin/python3 -I /srv/infra/backup/backup-vps-remote.py --vpn-root /srv/vpn --secrets /etc/infra/secrets",from="192.0.2.6",restrict <chave>

O backup-vps.sh do NAS lê o stdout (tar.gz) e cifra com age. Escreve um tar.gz no stdout com:
  db/authelia.sqlite3          banco do Authelia (snapshot pela API de backup do sqlite)
  db/headscale.sqlite          banco do Headscale (idem)
  keys/noise_private.key       chave Noise do Headscale
  keys/derp_server_private.key chave do DERP embutido
  secrets/authelia_oidc_jwk.pem JWK do Authelia (assina os tokens OIDC)
  secrets/authelia_storage_key chave que cifra o TOTP no banco do Authelia (sem ela o 2FA não abre)
  authelia/users.yml           usuários do Authelia (hashes de senha)
  MANIFEST.sha256              sha256sum de cada arquivo acima (confere com `sha256sum -c`)

Só biblioteca padrão. Não imprime conteúdo de segredo. Qualquer arquivo ausente faz o script sair
com erro (nada parcial sai como se fosse backup: o lado do desktop descarta o resultado).
Não grava nada na VPS: lê os arquivos e escreve no stdout.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import sqlite3
import sys
import tarfile
import tempfile
import time


def die(msg: str) -> None:
    print(f"backup-vps-remote: {msg}", file=sys.stderr)
    sys.exit(1)


def sqlite_snapshot(path: str, tmpdir: str) -> bytes:
    """Cópia consistente de um banco sqlite (WAL incluído), pela API de backup."""
    if not os.path.isfile(path):
        die(f"banco ausente: {path}")
    dst_path = os.path.join(tmpdir, os.path.basename(path) + ".snap")
    src = sqlite3.connect(path)
    try:
        dst = sqlite3.connect(dst_path)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    with open(dst_path, "rb") as fh:
        return fh.read()


def plain_file(path: str) -> bytes:
    if not os.path.isfile(path):
        die(f"arquivo ausente: {path}")
    with open(path, "rb") as fh:
        return fh.read()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--vpn-root", default="/srv/vpn")
    ap.add_argument("--secrets", default="/etc/infra/secrets")
    args = ap.parse_args()

    vpn = args.vpn_root.rstrip("/")
    sec = args.secrets.rstrip("/")
    files: dict[str, bytes] = {}
    with tempfile.TemporaryDirectory(prefix="vps-backup-") as tmpdir:
        files["db/authelia.sqlite3"] = sqlite_snapshot(f"{vpn}/authelia/db.sqlite3", tmpdir)
        files["db/headscale.sqlite"] = sqlite_snapshot(f"{vpn}/headscale/db.sqlite", tmpdir)
        files["keys/noise_private.key"] = plain_file(f"{vpn}/headscale/noise_private.key")
        files["keys/derp_server_private.key"] = plain_file(f"{vpn}/headscale/derp_server_private.key")
        files["secrets/authelia_oidc_jwk.pem"] = plain_file(f"{sec}/authelia/authelia_oidc_jwk.pem")
        files["secrets/authelia_storage_key"] = plain_file(f"{sec}/authelia/authelia_storage_key")
        files["authelia/users.yml"] = plain_file(f"{vpn}/authelia/users.yml")

    manifest = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(files.items())
    )
    files["MANIFEST.sha256"] = manifest.encode("ascii")

    now = int(time.time())
    with tarfile.open(fileobj=sys.stdout.buffer, mode="w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            info.mode = 0o600
            info.mtime = now
            tar.addfile(info, io.BytesIO(data))
    sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
