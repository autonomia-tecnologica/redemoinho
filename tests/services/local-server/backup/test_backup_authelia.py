"""Testes do backup do Authelia no NAS (arch-328): bin/backup-authelia.sh.

Sem root e sem HD: `mountpoint` e `install` falsos (o falso tira o dono root, que só o root pode pôr) e as
pastas em tmp. Confere o tar (dump consistente do banco, os três segredos do banco, MANIFEST), a falha
fechada sem um segredo e o "nada a fazer" antes da migração.
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
import stat
import subprocess
import tarfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[4]
SCRIPT = REPO / "services" / "local-server" / "backup" / "bin" / "backup-authelia.sh"
KEYS = ("authelia_storage_key", "authelia_oidc_hmac_secret", "authelia_oidc_jwk.pem")


def _stub(bindir: Path, name: str, body: str) -> None:
    path = bindir / name
    path.write_text("#!/usr/bin/env bash\n" + body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


@pytest.fixture()
def tree(tmp_path: Path) -> dict[str, Path]:
    apps, secrets, hd = tmp_path / "apps", tmp_path / "secrets", tmp_path / "hd"
    (apps / "authelia").mkdir(parents=True)
    secrets.mkdir()
    (hd / "Media").mkdir(parents=True)
    con = sqlite3.connect(apps / "authelia" / "db.sqlite3")
    con.execute("create table totp_configurations (username text)")
    con.execute("insert into totp_configurations values ('fulano')")
    con.commit()
    con.close()
    (apps / "authelia" / "users.yml").write_text("users: {}\n")
    (apps / "authelia" / "notifications.txt").write_text("aviso\n")
    for key in KEYS:
        (secrets / key).write_text(f"{key}-teste\n")
    bindir = tmp_path / "stubs"
    bindir.mkdir()
    _stub(bindir, "mountpoint", "exit 0\n")
    _stub(bindir, "install", 'args=(); skip=0\nfor a in "$@"; do\n  if ((skip)); then skip=0; continue; fi\n'
          '  case "$a" in -o|-g) skip=1 ;; *) args+=("$a") ;; esac\ndone\nexec /usr/bin/install "${args[@]}"\n')
    return {"apps": apps, "secrets": secrets, "hd": hd, "bin": bindir}


def _run(tree: dict[str, Path]) -> subprocess.CompletedProcess:
    env = {"PATH": f"{tree['bin']}:{os.environ.get('PATH', '/usr/bin:/bin')}", "APPS_ROOT": str(tree["apps"]),
           "AUTHELIA_SECRETS": str(tree["secrets"]), "BACKUP_HD": str(tree["hd"])}
    return subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=60)


def test_backup_has_the_db_dump_and_the_keys_it_needs(tmp_path, tree):
    res = _run(tree)
    assert res.returncode == 0, res.stderr
    backups = list((tree["hd"] / "Authelia").glob("authelia-*.tar.gz"))
    assert len(backups) == 1
    assert backups[0].stat().st_mode & 0o777 == 0o600
    dest = tmp_path / "restaurado"
    with tarfile.open(backups[0], "r:gz") as tar:
        names = {m.name for m in tar.getmembers() if m.isfile()}
        tar.extractall(dest, filter="data")
    assert names == {"data/db.sqlite3", "data/users.yml", "data/notifications.txt", "MANIFEST.sha256",
                     *(f"secrets/{k}" for k in KEYS)}
    con = sqlite3.connect(dest / "data" / "db.sqlite3")
    assert con.execute("pragma integrity_check").fetchone()[0] == "ok"
    assert con.execute("select username from totp_configurations").fetchone()[0] == "fulano"
    con.close()
    for line in (dest / "MANIFEST.sha256").read_text().splitlines():
        digest, name = line.split("  ", 1)
        assert hashlib.sha256((dest / name).read_bytes()).hexdigest() == digest
    for key in KEYS:
        assert f"{key}-teste" not in res.stdout + res.stderr, "segredo nunca no log"
    # O de hoje já existe: não refaz.
    again = _run(tree)
    assert again.returncode == 0 and "não refaço" in again.stdout


def test_missing_storage_key_fails_without_writing(tree):
    (tree["secrets"] / "authelia_storage_key").unlink()
    res = _run(tree)
    assert res.returncode != 0
    assert "authelia_storage_key" in res.stderr
    assert not (tree["hd"] / "Authelia").exists()


def test_before_the_migration_there_is_nothing_to_do(tree):
    for path in sorted((tree["apps"] / "authelia").iterdir()):
        path.unlink()
    (tree["apps"] / "authelia").rmdir()
    res = _run(tree)
    assert res.returncode == 0, res.stderr
    assert "nada a fazer" in res.stdout
    assert not (tree["hd"] / "Authelia").exists()
