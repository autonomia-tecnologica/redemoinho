"""Testes do sudoers do admin no bootstrap da VPS (item 310; molde do item 210 do NAS).

Carregam o bootstrap.sh com BOOTSTRAP_SOURCE_ONLY=1 (só define as funções) e gravam o sudoers
num diretório temporário, sem root. Conferem: tudo pede senha; a única regra sem senha é o
status de leitura, por caminho absoluto; a regra sem senha vem depois da geral (o sudo usa a
última que casa); `visudo -c` passa; o arquivo sai 0440; e o bootstrap não tem NOPASSWD:ALL.
Precisam de bash e de visudo; sem visudo, pulam.
Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/vps
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]

import pytest

BOOTSTRAP = ROOT / "ansible" / "files" / "border-server" / "cloud-init" / "bootstrap.sh"

pytestmark = pytest.mark.skipif(
    shutil.which("visudo") is None or shutil.which("bash") is None,
    reason="precisa de visudo e de bash",
)


def _write_sudoers(tmp_path: Path) -> Path:
    dst = tmp_path / "90-infra-admin"
    env = dict(os.environ, BOOTSTRAP_SOURCE_ONLY="1")
    proc = subprocess.run(
        ["bash", "-c", 'source "$1"; write_admin_sudoers "$2"', "_", str(BOOTSTRAP), str(dst)],
        env=env, capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stderr
    return dst


def _rules(path: Path) -> list[str]:
    return [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def test_sudoers_passes_visudo(tmp_path: Path) -> None:
    dst = _write_sudoers(tmp_path)
    proc = subprocess.run(["visudo", "-cf", str(dst)], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr + proc.stdout


def test_sudoers_file_mode_is_0440(tmp_path: Path) -> None:
    dst = _write_sudoers(tmp_path)
    assert oct(dst.stat().st_mode & 0o777) == "0o440"


def test_everything_requires_password_except_status(tmp_path: Path) -> None:
    rules = _rules(_write_sudoers(tmp_path))
    nopasswd = [r for r in rules if "NOPASSWD" in r]
    assert nopasswd == [
        "admin ALL=(root) NOPASSWD: /srv/infra/cloud-init/bootstrap.sh status",
    ]
    # A regra geral pede senha: não é ALL com NOPASSWD.
    general = [r for r in rules if r.startswith("admin ALL=(ALL) ")]
    assert general == ["admin ALL=(ALL) ALL"]


def test_nopasswd_commands_use_absolute_paths(tmp_path: Path) -> None:
    rules = _rules(_write_sudoers(tmp_path))
    for rule in rules:
        if "NOPASSWD" in rule:
            command = rule.split("NOPASSWD:", 1)[1].strip()
            assert command.startswith("/"), rule


def test_nopasswd_rule_comes_after_the_general_one(tmp_path: Path) -> None:
    # sudo usa a última regra que casa: a exceção sem senha precisa vir depois da geral.
    rules = _rules(_write_sudoers(tmp_path))
    general_at = rules.index("admin ALL=(ALL) ALL")
    for i, rule in enumerate(rules):
        if "NOPASSWD" in rule:
            assert i > general_at, rule


def test_bootstrap_has_no_nopasswd_all() -> None:
    text = BOOTSTRAP.read_text(encoding="utf-8")
    assert "NOPASSWD:ALL" not in text
    assert "NOPASSWD: ALL" not in text


def test_invalid_sudoers_is_not_installed(tmp_path: Path) -> None:
    # Se o conteúdo quebrar, visudo recusa e nada é trocado no destino.
    dst = tmp_path / "90-infra-admin"
    dst.write_text("ok\n", encoding="utf-8")
    env = dict(os.environ, BOOTSTRAP_SOURCE_ONLY="1")
    script = (
        'source "$1"; admin_sudoers_content() { echo "admin ALL=(ALL ALL"; }; '
        'write_admin_sudoers "$2"'
    )
    proc = subprocess.run(
        ["bash", "-c", script, "_", str(BOOTSTRAP), str(dst)],
        env=env, capture_output=True, text=True, check=False,
    )
    assert proc.returncode != 0
    assert dst.read_text(encoding="utf-8") == "ok\n"
    assert not (tmp_path / "90-infra-admin.tmp").exists()
