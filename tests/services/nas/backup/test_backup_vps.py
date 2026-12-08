"""Testes do backup da VPS feito pelo NAS: bin/backup-vps.sh e bin/backup-vps-remote.py.

Nada toca a VPS nem a rede: o ssh é um stub numa pasta temporária que entra na frente do PATH. O stub
exige que o NAS NÃO mande comando remoto (o comando é forçado na VPS) e roda o lado remoto localmente,
contra uma árvore falsa de /srv/vpn e /etc/infra/secrets com bancos sqlite de verdade. O age é de
verdade (chave de teste gerada na hora).

Rodar (venv de scratch; pytest não vem no sistema):
    uv run --no-project --with pytest --with pyyaml python -m pytest -q tests/services/nas/backup
"""

from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import stat
import subprocess
import tarfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[4]                  # raiz do checkout
BACKUP_ROOT = REPO / "services" / "nas" / "backup"                  # código do stack (services/<local>/<stack>)
BACKUP = BACKUP_ROOT / "bin" / "backup-vps.sh"
REMOTE = BACKUP_ROOT / "bin" / "backup-vps-remote.py"
RECIPIENT_FILE = BACKUP_ROOT / "vps-age-recipient.txt"
SOPS_CFG = REPO / "dotfiles" / ".sops.yaml"

NAMES = {
    "db/authelia.sqlite3",
    "db/headscale.sqlite",
    "keys/noise_private.key",
    "keys/derp_server_private.key",
    "secrets/authelia_oidc_jwk.pem",
    "secrets/authelia_storage_key",
    "authelia/users.yml",
    "MANIFEST.sha256",
}

# ssh de teste: exige host como último argumento (o NAS não manda comando remoto) e roda o lado
# remoto localmente, com as pastas falsas do ambiente.
SSH_STUB = """\
last="${@: -1}"
[[ "$last" == admin@* ]] || { echo "stub: NAS mandou comando remoto: $last" >&2; exit 9; }
exec python3 -I "$REMOTE_SCRIPT" --vpn-root "$VPN_ROOT" --secrets "$SECRETS_ROOT"
"""


def _stub(bindir: Path, name: str, body: str) -> None:
    path = bindir / name
    path.write_text("#!/usr/bin/env bash\n" + body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def _age_keypair(tmp: Path) -> tuple[Path, str]:
    ident = tmp / "age-id.txt"
    out = subprocess.run(["age-keygen", "-o", str(ident)], check=True, capture_output=True, text=True)
    recipient = next(
        line.split(": ", 1)[1].strip()
        for line in (out.stdout + out.stderr).splitlines()
        if line.startswith("Public key:")
    )
    return ident, recipient


@pytest.fixture()
def vpn_tree(tmp_path: Path) -> dict[str, Path]:
    """Árvore falsa de /srv/vpn e /etc/infra/secrets, com bancos sqlite de verdade."""
    vpn = tmp_path / "srv-vpn"
    sec = tmp_path / "etc-secrets"
    for d in ("authelia", "headscale"):
        (vpn / d).mkdir(parents=True)
    (sec / "authelia").mkdir(parents=True)
    for db in (vpn / "authelia" / "db.sqlite3", vpn / "headscale" / "db.sqlite"):
        con = sqlite3.connect(db)
        con.execute("create table t (v text)")
        con.execute("insert into t values ('dado-de-teste')")
        con.commit()
        con.close()
    (vpn / "headscale" / "noise_private.key").write_text("noise-teste\n")
    (vpn / "headscale" / "derp_server_private.key").write_text("derp-teste\n")
    (sec / "authelia" / "authelia_oidc_jwk.pem").write_text("jwk-teste\n")
    (sec / "authelia" / "authelia_storage_key").write_text("storage-teste\n")
    (vpn / "authelia" / "users.yml").write_text("users: {}\n")
    return {"vpn": vpn, "sec": sec}


@pytest.fixture()
def bin_stubs(tmp_path: Path) -> Path:
    bindir = tmp_path / "stubs"
    bindir.mkdir()
    _stub(bindir, "ssh", SSH_STUB)
    return bindir


def _env(bindir: Path, vpn_tree: dict[str, Path], out_dir: Path, recipient_file: Path, **extra: str) -> dict[str, str]:
    env = dict(os.environ)
    env["VPS_SSH"] = "admin@192.0.2.2"
    env["PATH"] = f"{bindir}{os.pathsep}{env['PATH']}"
    env.update({
        "BACKUP_DIR": str(out_dir),
        "BACKUP_RECIPIENT_FILE": str(recipient_file),
        "HD_MOUNT": "/",                      # "/" é ponto de montagem: o teste não tem HD
        "KNOWN_HOSTS": str(bindir / "known_hosts"),
        "SSH_KEY": str(bindir / "chave-falsa"),
        "REMOTE_SCRIPT": str(REMOTE),
        "VPN_ROOT": str(vpn_tree["vpn"]),
        "SECRETS_ROOT": str(vpn_tree["sec"]),
    })
    (bindir / "known_hosts").write_text("192.0.2.2 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFAKE\n", encoding="utf-8")
    (bindir / "chave-falsa").write_text("nao-usada\n", encoding="utf-8")
    env.update(extra)
    return env


def _run_backup(env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(BACKUP)], env=env, capture_output=True, text=True)


def _recipient_file(tmp: Path, recipient: str) -> Path:
    f = tmp / "recipient.txt"
    f.write_text(recipient + "\n", encoding="utf-8")
    return f


def test_chave_publica_do_backup_e_a_do_sops():
    """A chave de destino no NAS é a mesma de dotfiles/.sops.yaml (a pública; não é segredo)."""
    if not SOPS_CFG.is_file():
        pytest.skip("dotfiles/.sops.yaml é da instância (privado); a chave pública está no repo")
    sops = set(re.findall(r"age1[0-9a-z]{50,}", SOPS_CFG.read_text(encoding="utf-8")))
    here = set(re.findall(r"age1[0-9a-z]{50,}", RECIPIENT_FILE.read_text(encoding="utf-8")))
    assert here and here == sops


def test_backup_roundtrip_decifra_e_confere_manifesto(tmp_path, vpn_tree, bin_stubs):
    ident, recipient = _age_keypair(tmp_path)
    out_dir = tmp_path / "VPS"
    res = _run_backup(_env(bin_stubs, vpn_tree, out_dir, _recipient_file(tmp_path, recipient)))
    assert res.returncode == 0, res.stderr

    backups = list(out_dir.glob("vps-*.tar.gz.age"))
    assert len(backups) == 1
    assert oct(backups[0].stat().st_mode & 0o777) == "0o600"
    # Nada em claro no disco: o arquivo é o stream cifrado.
    raw = backups[0].read_bytes()
    assert b"dado-de-teste" not in raw and b"storage-teste" not in raw

    clear = tmp_path / "clear.tar.gz"
    subprocess.run(["age", "-d", "-i", str(ident), "-o", str(clear), str(backups[0])], check=True)
    dest = tmp_path / "restaurado"
    dest.mkdir()
    with tarfile.open(clear, "r:gz") as tar:
        assert {m.name for m in tar.getmembers()} == NAMES
        tar.extractall(dest, filter="data")

    for db in ("db/authelia.sqlite3", "db/headscale.sqlite"):
        con = sqlite3.connect(dest / db)
        assert con.execute("pragma integrity_check").fetchone()[0] == "ok"
        assert con.execute("select v from t").fetchone()[0] == "dado-de-teste"
        con.close()
    assert (dest / "secrets" / "authelia_storage_key").read_text() == "storage-teste\n"
    assert (dest / "keys" / "noise_private.key").read_text() == "noise-teste\n"

    for line in (dest / "MANIFEST.sha256").read_text().splitlines():
        digest, name = line.split("  ", 1)
        assert hashlib.sha256((dest / name).read_bytes()).hexdigest() == digest


def test_backup_falha_sem_arquivo_e_nao_grava_parcial(tmp_path, vpn_tree, bin_stubs):
    _, recipient = _age_keypair(tmp_path)
    (vpn_tree["sec"] / "authelia" / "authelia_storage_key").unlink()  # some a storage key
    out_dir = tmp_path / "VPS"
    res = _run_backup(_env(bin_stubs, vpn_tree, out_dir, _recipient_file(tmp_path, recipient)))
    assert res.returncode != 0
    assert "ausente" in res.stderr
    assert list(out_dir.glob("vps-*")) == []
    assert list(out_dir.glob(".vps-*")) == []  # o parcial é apagado pelo trap


def test_backup_sem_hd_montado_nao_grava(tmp_path, vpn_tree, bin_stubs):
    _, recipient = _age_keypair(tmp_path)
    out_dir = tmp_path / "VPS"
    res = _run_backup(_env(bin_stubs, vpn_tree, out_dir, _recipient_file(tmp_path, recipient),
                           HD_MOUNT=str(tmp_path / "nao-montado")))
    assert res.returncode != 0
    assert "não montado" in res.stderr
    assert not out_dir.exists()


def test_backup_retencao_mantem_os_mais_recentes(tmp_path, vpn_tree, bin_stubs):
    _, recipient = _age_keypair(tmp_path)
    out_dir = tmp_path / "VPS"
    out_dir.mkdir()
    old = []
    for i in range(3):
        f = out_dir / f"vps-2026010{i}T000000Z.tar.gz.age"
        f.write_bytes(b"antigo")
        os.utime(f, (1_700_000_000 + i, 1_700_000_000 + i))
        old.append(f)
    res = _run_backup(_env(bin_stubs, vpn_tree, out_dir, _recipient_file(tmp_path, recipient),
                           BACKUP_KEEP="2"))
    assert res.returncode == 0, res.stderr
    remaining = sorted(p.name for p in out_dir.glob("vps-*.tar.gz.age"))
    assert len(remaining) == 2
    assert old[0].name not in remaining
    assert any(name not in {o.name for o in old} for name in remaining)


def test_backup_remoto_recusa_banco_ausente(tmp_path):
    res = subprocess.run(
        ["python3", "-I", str(REMOTE), "--vpn-root", str(tmp_path / "nada"), "--secrets", str(tmp_path)],
        capture_output=True,
    )
    assert res.returncode != 0
    assert b"ausente" in res.stderr
