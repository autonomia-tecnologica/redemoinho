"""Testes da senha do sudo no deploy.sh da VPS (item 310; decisão: senha lida uma vez, em memória).

Não executam sudo nem falam com a VPS: o `ssh` vira um falso no PATH, que grava argv e stdin.
Conferem: todo `sudo` remoto é `sudo -S -p ''`; a senha nunca vai em argv; no stdin ela vem
primeiro (a linha do sudo -S) e os dados depois; `check_sudo_password` para com senha recusada;
e sem terminal o deploy não pede a senha.
Rodar: pytest ansible/scripts/vps/tests
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

DEPLOY = Path(__file__).resolve().parents[1] / "deploy.sh"
SECRET = "senha-de-teste-9xq"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="precisa de bash")


def _code_lines() -> list[str]:
    return [
        line for line in DEPLOY.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def test_every_remote_sudo_is_sudo_s() -> None:
    # Nenhum comando `sudo` remoto sem -S: sem isso o sudo pediria senha num stdin sem terminal.
    # Só conta `sudo` na posição de comando (início, aspas, pipe, `{`), não a palavra em mensagens.
    bad = [
        line for line in _code_lines()
        if re.search(r"(?:^|[\"'|{;&(]\s*)sudo\b(?! (?:-k )?-S -p '')", line.strip())
    ]
    assert bad == []


def test_password_is_read_silently() -> None:
    text = DEPLOY.read_text(encoding="utf-8")
    assert "read -rsp" in text


def test_no_sudo_password_in_argv_shape() -> None:
    # A senha só aparece como printf (stdin) ou dentro da variável; nunca como argumento de ssh.
    for line in _code_lines():
        if "SUDO_PW" in line and "ssh" in line:
            assert line.lstrip().startswith("printf") or "| ssh" in line, line


@pytest.fixture()
def fake_env(tmp_path: Path) -> dict[str, str]:
    """ssh falso: grava argv (uma por linha) e stdin, e sai com $FAKE_RC."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    argv_file = tmp_path / "argv.txt"
    in_file = tmp_path / "stdin.txt"
    fake = bindir / "ssh"
    fake.write_text(
        "#!/usr/bin/env bash\n"
        f"printf '%s\\n' \"$@\" > '{argv_file}'\n"
        f"cat > '{in_file}'\n"
        "printf '%s\\n' \"${FAKE_SSH_ERR:-}\" >&2\n"
        "case \"${@: -1}\" in *sudo*) exit \"${FAKE_SUDO_RC:-0}\" ;; esac\n"
        "exit \"${FAKE_SSH_RC:-0}\"\n",
        encoding="utf-8",
    )
    fake.chmod(0o755)
    pub = tmp_path / "id.pub"
    pub.write_text("ssh-ed25519 AAAA teste\n", encoding="utf-8")
    (tmp_path / "id").write_text("chave-privada-de-teste\n", encoding="utf-8")
    checkout = tmp_path / "checkout"
    (checkout / "instance").mkdir(parents=True)
    (checkout / "instance" / "redemoinho.conf").write_text(
        "values:\n"
        "  VPS: 198.51.100.10\n"
        "  DOMAIN: example.test\n"
        "  VPS_TAILNET_IP: 198.51.100.11\n"
        "  VPS_PUBLIC_IP: 198.51.100.12\n"
        "  TAILNET_IP_PC: 198.51.100.13\n"
        "  TAILNET_IP_NAS: 198.51.100.14\n"
        "  VPS_ADMIN_USERS: [alice]\n"
        "  VPS_GUEST_USERS: [bob]\n"
        "  VPS_SUITE_APPS: []\n",
        encoding="utf-8",
    )
    config = tmp_path / "config.yaml"
    config.write_text("manage: false\n", encoding="utf-8")
    env = dict(os.environ)
    env.update(
        PATH=f"{bindir}{os.pathsep}{env['PATH']}",
        DEPLOY_SOURCE_ONLY="1",
        PUBKEY_FILE=str(pub),
        SUDO_PW=SECRET,
        ARGV_FILE=str(argv_file),
        IN_FILE=str(in_file),
        REDEMOINHO_ROOT=str(checkout),
        AT_WS_CONFIG=str(config),
    )
    env.pop("FAKE_RC", None)
    env.pop("FAKE_SSH_RC", None)
    env.pop("FAKE_SUDO_RC", None)
    return env


def _run(env: dict[str, str], script: str, stdin: str = "",
         pw: str = SECRET) -> subprocess.CompletedProcess:
    # set -- zera os argumentos antes do source: o deploy.sh lê $1 como opção.
    # A senha entra depois do source, porque o deploy.sh zera SUDO_PW ao carregar.
    return subprocess.run(
        ["bash", "-c", f"set --; source '{DEPLOY}'; SUDO_PW='{pw}'; {script}"],
        env=env, input=stdin, capture_output=True, text=True, check=False,
    )


def test_sudo_cmd_sends_password_as_first_stdin_line(fake_env, tmp_path) -> None:
    proc = _run(fake_env, 'sudo_cmd "/srv/infra/cloud-init/bootstrap.sh status"')
    assert proc.returncode == 0, proc.stderr
    stdin = Path(fake_env["IN_FILE"]).read_text(encoding="utf-8")
    argv = Path(fake_env["ARGV_FILE"]).read_text(encoding="utf-8")
    assert stdin == SECRET + "\n"
    assert "sudo -k -S -p '' env VPN_DOMAIN=example.test VPS_TAILNET_IP=198.51.100.11 /srv/infra/cloud-init/bootstrap.sh status" in argv
    assert SECRET not in argv


def test_sudo_pipe_puts_password_before_data(fake_env) -> None:
    proc = _run(fake_env, "printf 'dados-do-tar' | sudo_pipe 'tar -C / -xf -'")
    assert proc.returncode == 0, proc.stderr
    stdin = Path(fake_env["IN_FILE"]).read_text(encoding="utf-8")
    argv = Path(fake_env["ARGV_FILE"]).read_text(encoding="utf-8")
    assert stdin == SECRET + "\ndados-do-tar"
    assert "sudo -k -S -p '' tar -C / -xf -" in argv
    assert SECRET not in argv


def test_check_sudo_password_stops_on_refusal(fake_env) -> None:
    env = dict(fake_env, FAKE_SUDO_RC="1")
    proc = _run(env, "check_sudo_password")
    assert proc.returncode != 0
    assert "recusada" in proc.stderr


def test_check_sudo_password_distinguishes_ssh_failure(fake_env) -> None:
    env = dict(fake_env, FAKE_SSH_RC="1")
    proc = _run(env, "check_sudo_password")
    assert proc.returncode != 0
    assert "SSH" in proc.stderr
    assert "recusada" not in proc.stderr


def test_check_sudo_password_names_unauthorized_key(fake_env) -> None:
    env = dict(fake_env, FAKE_SSH_RC="1",
               FAKE_SSH_ERR="admin@vps: Permission denied (publickey).")
    proc = _run(env, "check_sudo_password")
    assert proc.returncode != 0
    assert "autorizada" in proc.stderr


def test_check_sudo_password_names_tailnet_route(fake_env) -> None:
    env = dict(fake_env, FAKE_SSH_RC="1",
               FAKE_SSH_ERR="ssh: connect to host 198.51.100.10 port 22: Connection timed out")
    proc = _run(env, "check_sudo_password")
    assert proc.returncode != 0
    assert "tailnet" in proc.stderr


def test_check_sudo_password_names_missing_private_key(fake_env) -> None:
    Path(fake_env["PUBKEY_FILE"]).with_suffix("").unlink()
    env = dict(fake_env, FAKE_SSH_RC="1", FAKE_SSH_ERR="no such file")
    proc = _run(env, "check_sudo_password")
    assert proc.returncode != 0
    assert "chave privada" in proc.stderr


def test_check_sudo_password_passes_when_accepted(fake_env) -> None:
    proc = _run(fake_env, "check_sudo_password")
    assert proc.returncode == 0, proc.stderr
    argv = Path(fake_env["ARGV_FILE"]).read_text(encoding="utf-8")
    assert "sudo -S -p '' -v" in argv


def test_ask_password_refuses_without_terminal(fake_env) -> None:
    # Sem terminal (stdin não é tty), o deploy recusa em vez de ler a senha de um pipe.
    env = dict(fake_env, SUDO_PW="")
    proc = _run(env, "ask_sudo_password", stdin="")
    assert proc.returncode != 0
    assert "terminal" in proc.stderr
    assert not Path(fake_env["ARGV_FILE"]).exists()
