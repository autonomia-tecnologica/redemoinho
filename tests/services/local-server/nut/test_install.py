"""Testes do install.sh do NUT: só o modo `--render-to`, sem root, sem pacote e sem serviço.

O modo de instalação real (pacman/apt, systemctl) não roda em teste; ele é conferido na máquina, pela
verificação final do próprio script (`upsc`). Rodar: `uv run --with pytest pytest
tests/services/local-server/nut` (o pytest não vem no python do sistema).
"""

from __future__ import annotations

import os
import re
import stat
import subprocess
from pathlib import Path

import pytest

STACK = Path(__file__).resolve().parents[4] / "services" / "local-server" / "nut"
SCRIPT = STACK / "bin" / "install.sh"
FILES = ["nut.conf", "ups.conf", "upsd.conf", "upsd.users", "upsmon.conf"]
CLIENT_FILES = ["nut.conf", "upsmon.conf"]
SERVER_IP = "192.0.2.87"
SECONDARY_PASS = "senha-de-teste-do-secondary-0123456789"


def run(*args: str, stdin: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(SCRIPT), *args], input=stdin, capture_output=True, text=True, check=False
    )


def render(out: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return run("--name", "nobreak-nas", "--render-to", str(out), *extra)


def password(out: Path) -> str:
    match = re.search(r"^MONITOR \S+ 1 upsmon (\S+) primary$", (out / "upsmon.conf").read_text(), re.M)
    assert match, "MONITOR sem senha"
    return match.group(1)


def test_script_is_valid_bash() -> None:
    assert subprocess.run(["bash", "-n", str(SCRIPT)], check=False).returncode == 0


def test_render_writes_five_files_with_mode_0640(tmp_path: Path) -> None:
    result = render(tmp_path / "etc")
    assert result.returncode == 0, result.stderr
    for name in FILES:
        path = tmp_path / "etc" / name
        assert path.is_file(), name
        assert stat.S_IMODE(path.stat().st_mode) == 0o640, name


def test_render_leaves_no_placeholder(tmp_path: Path) -> None:
    render(tmp_path / "etc")
    for name in FILES:
        assert "{{" not in (tmp_path / "etc" / name).read_text(), name


def test_name_and_description_are_substituted(tmp_path: Path) -> None:
    out = tmp_path / "etc"
    result = run("--name", "nobreak-pc", "--desc", "APC BX1500 & cia", "--render-to", str(out))
    assert result.returncode == 0, result.stderr
    ups = (out / "ups.conf").read_text()
    assert "[nobreak-pc]" in ups
    assert 'desc = "APC BX1500 & cia"' in ups  # `&` literal, não o trecho casado
    assert "MONITOR nobreak-pc@localhost 1 upsmon " in (out / "upsmon.conf").read_text()


def test_driver_is_usbhid_and_shutdown_delays_are_ordered(tmp_path: Path) -> None:
    render(tmp_path / "etc")
    ups = (tmp_path / "etc" / "ups.conf").read_text()
    assert "driver = usbhid-ups" in ups
    off = int(re.search(r"^\s*offdelay = (\d+)$", ups, re.M).group(1))  # type: ignore[union-attr]
    on = int(re.search(r"^\s*ondelay = (\d+)$", ups, re.M).group(1))  # type: ignore[union-attr]
    assert on > off


def test_upsd_listens_only_on_loopback(tmp_path: Path) -> None:
    render(tmp_path / "etc")
    listens = re.findall(r"^LISTEN (\S+) ", (tmp_path / "etc" / "upsd.conf").read_text(), re.M)
    assert listens == ["127.0.0.1"]


def test_vendorid_is_pinned_only_when_given(tmp_path: Path) -> None:
    render(tmp_path / "sem")
    assert not re.search(r"^\s*vendorid = ", (tmp_path / "sem" / "ups.conf").read_text(), re.M)
    render(tmp_path / "com", "--vendorid", "051d")
    assert re.search(r"^\s*vendorid = 051d$", (tmp_path / "com" / "ups.conf").read_text(), re.M)


def client(out: Path, *extra: str, stdin: str = SECONDARY_PASS + "\n") -> subprocess.CompletedProcess[str]:
    return run(
        "--mode", "netclient", "--name", "nobreak", "--server", SERVER_IP,
        "--pass-stdin", "--render-to", str(out), *extra, stdin=stdin,
    )


def test_password_is_random_shared_and_not_in_repo(tmp_path: Path) -> None:
    render(tmp_path / "a")
    render(tmp_path / "b")
    pass_a, pass_b = password(tmp_path / "a"), password(tmp_path / "b")
    assert len(pass_a) >= 24 and pass_a != pass_b
    assert f"password = {pass_a}" in (tmp_path / "a" / "upsd.users").read_text()
    for path in STACK.rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts:
            text = path.read_text(errors="ignore")
            assert pass_a not in text and pass_b not in text, path


def test_rerun_reuses_the_existing_password(tmp_path: Path) -> None:
    out = tmp_path / "etc"
    render(out)
    first = password(out)
    render(out)
    assert password(out) == first
    assert f"password = {first}" in (out / "upsd.users").read_text()


def test_foreign_upsmon_conf_does_not_donate_its_password(tmp_path: Path) -> None:
    out = tmp_path / "etc"
    out.mkdir()
    (out / "upsmon.conf").write_text("MONITOR x@localhost 1 upsmon senha-alheia primary\n")
    render(out)
    assert password(out) != "senha-alheia"


@pytest.mark.parametrize(
    "args",
    [
        ["--name", "com espaço"],
        ["--name", "-comeca-com-hifen"],
        ["--name", "ok", "--desc", 'tem "aspas"'],
        ["--name", "ok", "--vendorid", "zzzz"],
        ["--name", "ok", "--vendorid", "051"],
        ["--desc", "sem nome"],
        ["--name", "ok", "--mode", "bogus"],
        ["--name", "ok", "--listen", "abc"],
        ["--name", "ok", "--listen", "10.0.0.1.2"],
        ["--name", "ok", "--server", "x"],
        ["--name", "ok", "--pass-stdin"],
        ["--name", "ok", "--mode", "netclient", "--pass-stdin"],
        ["--name", "ok", "--mode", "netclient", "--server", "x"],
        ["--name", "ok", "--mode", "netclient", "--server", "x", "--pass-stdin", "--listen", "10.0.0.1"],
        ["--name", "ok", "--mode", "netclient", "--server", "x", "--pass-stdin", "--vendorid", "051d"],
        ["--name"],
        ["--inexistente"],
    ],
)
def test_invalid_arguments_are_rejected(args: list[str], tmp_path: Path) -> None:
    result = run(*args, "--render-to", str(tmp_path / "etc"))
    assert result.returncode != 0
    assert not (tmp_path / "etc").exists()


@pytest.mark.skipif(os.geteuid() == 0, reason="o teste supõe usuário sem root")
def test_install_mode_refuses_without_root() -> None:
    result = run("--name", "nobreak-nas")
    assert result.returncode != 0
    assert "root" in result.stderr


def test_without_listen_there_is_no_secondary(tmp_path: Path) -> None:
    render(tmp_path / "etc")
    assert "[secondary]" not in (tmp_path / "etc" / "upsd.users").read_text()
    assert not (tmp_path / "etc" / "secondary.pass").exists()


def test_listen_adds_ip_and_secondary_user(tmp_path: Path) -> None:
    out = tmp_path / "etc"
    assert render(out, "--listen", SERVER_IP).returncode == 0
    listens = re.findall(r"^LISTEN (\S+) 3493$", (out / "upsd.conf").read_text(), re.M)
    assert listens == ["127.0.0.1", SERVER_IP]
    users = (out / "upsd.users").read_text()
    secret = (out / "secondary.pass").read_text().strip()
    assert len(secret) >= 24 and secret != password(out)
    assert f"[secondary]\n  password = {secret}\n  upsmon secondary" in users
    assert "upsmon primary" in users
    assert stat.S_IMODE((out / "secondary.pass").stat().st_mode) == 0o600


def test_rerun_reuses_the_secondary_password(tmp_path: Path) -> None:
    out = tmp_path / "etc"
    render(out, "--listen", SERVER_IP)
    first = (out / "secondary.pass").read_text()
    render(out, "--listen", SERVER_IP)
    assert (out / "secondary.pass").read_text() == first


def test_secondary_password_is_not_in_repo(tmp_path: Path) -> None:
    out = tmp_path / "etc"
    render(out, "--listen", SERVER_IP)
    secret = (out / "secondary.pass").read_text().strip()
    for path in STACK.rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts:
            assert secret not in path.read_text(errors="ignore"), path


def test_netclient_renders_only_monitor_files(tmp_path: Path) -> None:
    out = tmp_path / "etc"
    result = client(out)
    assert result.returncode == 0, result.stderr
    assert sorted(p.name for p in out.iterdir()) == sorted(CLIENT_FILES)
    assert "MODE=netclient" in (out / "nut.conf").read_text()
    for name in CLIENT_FILES:
        assert stat.S_IMODE((out / name).stat().st_mode) == 0o640, name
        assert "{{" not in (out / name).read_text(), name


def test_netclient_monitors_the_server_as_secondary(tmp_path: Path) -> None:
    out = tmp_path / "etc"
    client(out)
    line = re.search(r"^MONITOR .*$", (out / "upsmon.conf").read_text(), re.M)
    assert line
    assert line.group(0) == f"MONITOR nobreak@{SERVER_IP} 1 secondary {SECONDARY_PASS} secondary"


def test_netclient_password_never_reaches_output(tmp_path: Path) -> None:
    result = client(tmp_path / "etc")
    assert SECONDARY_PASS not in result.stdout + result.stderr


@pytest.mark.parametrize("stdin", ["", "\n", "curta\n", "tem espaco no meio 0123456789\n"])
def test_netclient_rejects_a_bad_password(stdin: str, tmp_path: Path) -> None:
    result = client(tmp_path / "etc", stdin=stdin)
    assert result.returncode != 0
    assert not (tmp_path / "etc" / "upsmon.conf").exists()


NTFY_TOKEN = "tk_TesteDeTokenDoNtfy0123456789"
NOTIFY_FLAGS = ["ONLINE", "ONBATT", "LOWBATT", "FSD", "SHUTDOWN", "COMMBAD", "REPLBATT", "COMMOK", "NOCOMM"]


def render_ntfy(out: Path, *extra: str, stdin: str = NTFY_TOKEN + "\n") -> subprocess.CompletedProcess[str]:
    return run(
        "--name", "nobreak", "--ntfy-token-stdin", "--render-to", str(out), *extra, stdin=stdin
    )


def test_without_ntfy_token_upsmon_only_logs(tmp_path: Path) -> None:
    out = tmp_path / "etc"
    render(out)
    conf = (out / "upsmon.conf").read_text()
    assert "+EXEC" not in conf
    assert not re.search(r"^NOTIFYCMD ", conf, re.M)
    assert not (out / "ntfy.token").exists()


def test_ntfy_token_turns_on_the_notifier(tmp_path: Path) -> None:
    out = tmp_path / "etc"
    result = render_ntfy(out)
    assert result.returncode == 0, result.stderr
    conf = (out / "upsmon.conf").read_text()
    assert "NOTIFYCMD /usr/local/sbin/redemoinho-nut-notify\n" in conf
    for flag in NOTIFY_FLAGS:
        assert f"NOTIFYFLAG {flag} SYSLOG+WALL+EXEC\n" in conf, flag
    assert (out / "ntfy.token").read_text() == NTFY_TOKEN + "\n"
    assert stat.S_IMODE((out / "ntfy.token").stat().st_mode) == 0o640
    assert "{{" not in conf


def test_ntfy_token_stays_out_of_output_and_repo(tmp_path: Path) -> None:
    result = render_ntfy(tmp_path / "etc")
    assert NTFY_TOKEN not in result.stdout + result.stderr
    for path in STACK.rglob("*"):  # a fonte do stack, não os testes (que carregam o token falso)
        if path.is_file() and "__pycache__" not in path.parts and "tests" not in path.parts:
            assert NTFY_TOKEN not in path.read_text(errors="ignore"), path


def test_rerun_without_the_flag_keeps_the_notifier(tmp_path: Path) -> None:
    out = tmp_path / "etc"
    render_ntfy(out)
    render(out)
    assert (out / "ntfy.token").read_text() == NTFY_TOKEN + "\n"
    assert "NOTIFYFLAG ONBATT SYSLOG+WALL+EXEC\n" in (out / "upsmon.conf").read_text()


@pytest.mark.parametrize("stdin", ["", "\n", "sem-prefixo\n", "tk_com espaco\n", "tk_\n"])
def test_bad_ntfy_token_is_rejected(stdin: str, tmp_path: Path) -> None:
    result = render_ntfy(tmp_path / "etc", stdin=stdin)
    assert result.returncode != 0
    assert not (tmp_path / "etc" / "upsmon.conf").exists()


def test_netclient_has_no_notifier(tmp_path: Path) -> None:
    result = run(
        "--mode", "netclient", "--name", "n", "--server", SERVER_IP, "--pass-stdin",
        "--ntfy-token-stdin", "--render-to", str(tmp_path / "etc"), stdin=SECONDARY_PASS + "\n",
    )
    assert result.returncode != 0
    out = tmp_path / "etc2"
    client(out)
    assert "+EXEC" not in (out / "upsmon.conf").read_text()
    assert not (out / "ntfy.token").exists()
