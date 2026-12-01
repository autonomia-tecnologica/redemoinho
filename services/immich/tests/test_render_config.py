"""Testes do render-config.sh do Immich: config só SSO, sem rede e sem segredo real.

O `ssh` falso no PATH devolve um segredo inventado; o HOME temporário isola
~/.config/immich. Rodar: pytest services/immich/tests (o pytest não vem no python
do sistema; use `uv run --with pytest ...`, como o Makefile/CI fazem).
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
from pathlib import Path

import pytest  # noqa: F401 (as fixtures abaixo são do pytest; o Makefile/CI detectam a suíte por este import)

SCRIPT = Path(__file__).resolve().parents[1] / "render-config.sh"
SECRET = "segredo-oidc-de-teste"


def _env(tmp_path: Path) -> dict[str, str]:
    """Fake `ssh` (só imprime o segredo) e HOME temporário com a chave dedicada."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    ssh = fake_bin / "ssh"
    ssh.write_text(f"#!/usr/bin/env bash\nprintf '%s\\n' '{SECRET}'\n", encoding="utf-8")
    ssh.chmod(0o755)
    home = tmp_path / "home"
    (home / ".ssh").mkdir(parents=True)
    pub = home / ".ssh" / "agent_ed25519.pub"
    pub.write_text("ssh-ed25519 AAAA chave-de-teste\n", encoding="utf-8")
    env = os.environ.copy()
    env.update(
        HOME=str(home),
        PATH=f"{fake_bin}:{env['PATH']}",
        VPN_DOMAIN="example.test",
        PUBKEY_FILE=str(pub),
    )
    return env


def _dest(tmp_path: Path) -> Path:
    return tmp_path / "home" / ".config" / "immich" / "immich.json"


def _run(env: dict[str, str], *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(SCRIPT), *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )


def test_render_config_writes_sso_only(tmp_path):
    """OAuth ligado, senha local desligada e o storageTemplate, em 0600 na pasta 0700."""
    proc = _run(_env(tmp_path))
    assert proc.returncode == 0, proc.stderr
    dest = _dest(tmp_path)
    assert stat.S_IMODE(dest.stat().st_mode) == 0o600
    assert stat.S_IMODE(dest.parent.stat().st_mode) == 0o700
    cfg = json.loads(dest.read_text(encoding="utf-8"))
    assert cfg["oauth"]["enabled"] is True
    assert cfg["oauth"]["issuerUrl"] == "https://auth.example.test"
    assert cfg["oauth"]["clientSecret"] == SECRET
    assert cfg["passwordLogin"]["enabled"] is False
    assert cfg["storageTemplate"]["enabled"] is True


def test_render_config_is_idempotent(tmp_path):
    """A segunda rodada não reescreve o arquivo (mesmo inodo e mesma data)."""
    env = _env(tmp_path)
    first = _run(env)
    assert first.returncode == 0, first.stderr
    dest = _dest(tmp_path)
    before = dest.stat()
    second = _run(env)
    assert second.returncode == 0, second.stderr
    after = dest.stat()
    assert "sem mudança" in second.stdout
    assert (before.st_ino, before.st_mtime_ns) == (after.st_ino, after.st_mtime_ns)


def test_dry_run_needs_no_secret_and_writes_nothing(tmp_path):
    proc = _run(_env(tmp_path), "--dry-run")
    assert proc.returncode == 0, proc.stderr
    assert not _dest(tmp_path).exists()
