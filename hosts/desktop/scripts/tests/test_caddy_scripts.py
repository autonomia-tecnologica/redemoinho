"""Testes dos scripts do Caddy do desktop (bin/caddy-env.sh, bin/caddy-sync.sh e
bin/opencode-auth.sh), com stubs.

Os stubs de sops, docker, tailscale e python3 ficam numa pasta temporária que entra na frente do
PATH. Nada toca o cofre real, o Docker real, o tailscale real nem o service.json real do OpenCode.

Rodar: pytest hosts/desktop/scripts/tests (venv de scratch; pytest não vem no sistema).
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import stat
import subprocess
import textwrap
from pathlib import Path

import pytest

DESKTOP_PC = Path(__file__).resolve().parents[2]
ENV_SCRIPT = DESKTOP_PC / "bin" / "caddy-env.sh"
SYNC_SCRIPT = DESKTOP_PC / "bin" / "caddy-sync.sh"
AUTH_SCRIPT = DESKTOP_PC / "bin" / "opencode-auth.sh"
FAKE_TOKEN = "token-de-teste-nao-real-123"
FAKE_PASSWORD = "senha-de-teste-nao-real-9f3a"
FAKE_AUTHZ = "Basic " + base64.b64encode(("opencode:" + FAKE_PASSWORD).encode()).decode()

PEOPLE = textwrap.dedent("""
    tags:
      "tag:homedesktop": [admins]
    people:
      - name: Fulano Exemplo
        groups: [admins]
      - name: joao
        groups: [amigos]
""")


def _stub(bindir: Path, name: str, body: str) -> None:
    path = bindir / name
    path.write_text("#!/usr/bin/env bash\n" + body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def _env(bindir: Path, **extra: str) -> dict[str, str]:
    env = dict(os.environ)
    env["PATH"] = f"{bindir}{os.pathsep}{os.environ['PATH']}"
    env.update(extra)
    return env


# ---------------------------------------------------------------- caddy-env.sh


@pytest.fixture
def sops_bin(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    argv_log = tmp_path / "sops-argv.log"
    _stub(bindir, "sops", f"""
printf '%s\\n' "$@" >> "{argv_log}"
if [[ "${{SOPS_STUB_MODE:-ok}}" == "fail" ]]; then exit 1; fi
printf '%s' "${{SOPS_STUB_VALUE-{FAKE_TOKEN}}}"
""")
    return bindir, argv_log


def _run_env(bindir: Path, dest: Path, **extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(ENV_SCRIPT)],
        env=_env(bindir, CADDY_ENV_FILE=str(dest), VAULT_FILE=str(dest.parent / "vault.yaml"), **extra),
        capture_output=True, text=True, check=False,
    )


def test_env_writes_token_0600_without_argv_leak(tmp_path, sops_bin):
    bindir, argv_log = sops_bin
    dest = tmp_path / "home" / ".config" / "caddy" / ".env"
    proc = _run_env(bindir, dest)
    assert proc.returncode == 0, proc.stderr
    assert dest.read_text(encoding="utf-8") == f"CLOUDFLARE_API_TOKEN={FAKE_TOKEN}\n"
    assert stat.S_IMODE(dest.stat().st_mode) == 0o600
    # o token nunca aparece em argv (nem do sops, nem do python) nem na saída do script
    assert FAKE_TOKEN not in argv_log.read_text(encoding="utf-8")
    assert FAKE_TOKEN not in proc.stdout + proc.stderr
    assert "cloudflare_dns01_token" in argv_log.read_text(encoding="utf-8")


def test_env_script_text_has_no_token_value():
    assert FAKE_TOKEN not in ENV_SCRIPT.read_text(encoding="utf-8")


def test_env_replaces_existing_file_and_leaves_no_temp(tmp_path, sops_bin):
    bindir, _ = sops_bin
    dest = tmp_path / ".env"
    dest.write_text("CLOUDFLARE_API_TOKEN=antigo\n", encoding="utf-8")
    assert _run_env(bindir, dest).returncode == 0
    assert dest.read_text(encoding="utf-8") == f"CLOUDFLARE_API_TOKEN={FAKE_TOKEN}\n"
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".env.")]


def test_env_failure_keeps_old_file_and_writes_nothing_new(tmp_path, sops_bin):
    bindir, _ = sops_bin
    dest = tmp_path / ".env"
    dest.write_text("CLOUDFLARE_API_TOKEN=antigo\n", encoding="utf-8")
    proc = _run_env(bindir, dest, SOPS_STUB_MODE="fail")
    assert proc.returncode != 0
    assert dest.read_text(encoding="utf-8") == "CLOUDFLARE_API_TOKEN=antigo\n"
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".env.")]


@pytest.mark.parametrize("value", ["", "dois valores", "linha1\nlinha2"])
def test_env_refuses_empty_or_malformed_token(tmp_path, sops_bin, value):
    bindir, _ = sops_bin
    dest = tmp_path / ".env"
    proc = _run_env(bindir, dest, SOPS_STUB_VALUE=value)
    assert proc.returncode != 0
    assert not dest.exists()


# ---------------------------------------------------------------- opencode-auth.sh


def _write_service_file(path: Path, password: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"password": password}), encoding="utf-8")
    path.chmod(0o600)
    return path


def _auth_env(service: Path, dest: Path, bindir: Path | None = None, **extra: str) -> dict[str, str]:
    env = dict(os.environ)
    if bindir is not None:
        env["PATH"] = f"{bindir}{os.pathsep}{os.environ['PATH']}"
    env["OPENCODE_SERVICE_FILE"] = str(service)
    env["CADDY_INTERNAL_AUTH_FILE"] = str(dest)
    env.update(extra)
    return env


def _run_auth(service: Path, dest: Path, bindir: Path | None = None,
              **extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(AUTH_SCRIPT)],
        env=_auth_env(service, dest, bindir, **extra),
        capture_output=True, text=True, check=False,
    )


def test_auth_writes_header_0600_without_leaking_value(tmp_path):
    service = _write_service_file(tmp_path / "state" / "service.json", FAKE_PASSWORD)
    dest = tmp_path / "home" / ".config" / "caddy" / "internal-auth.env"
    proc = _run_auth(service, dest)
    assert proc.returncode == 0, proc.stderr
    assert dest.read_text(encoding="utf-8") == f"OPENCODE_AUTHZ={FAKE_AUTHZ}\n"
    assert stat.S_IMODE(dest.stat().st_mode) == 0o600
    # a senha e o header não aparecem na saída do script (só o caminho e a chave)
    assert FAKE_PASSWORD not in proc.stdout + proc.stderr
    assert FAKE_AUTHZ not in proc.stdout + proc.stderr
    assert proc.stdout.strip() == f"gravado: {dest} (0600), chave OPENCODE_AUTHZ"
    assert not [p for p in dest.parent.iterdir() if p.name.startswith("internal-auth.env.")]


def test_auth_preserves_other_keys(tmp_path):
    service = _write_service_file(tmp_path / "service.json", FAKE_PASSWORD)
    dest = tmp_path / "internal-auth.env"
    dest.write_text("SYNCTHING_GUI_AUTH=Basic outro\nNTFY_AUTHZ=Bearer terceiro\n", encoding="utf-8")
    assert _run_auth(service, dest).returncode == 0
    assert dest.read_text(encoding="utf-8") == (
        "SYNCTHING_GUI_AUTH=Basic outro\nNTFY_AUTHZ=Bearer terceiro\n"
        f"OPENCODE_AUTHZ={FAKE_AUTHZ}\n"
    )


def test_auth_replaces_existing_opencode_key(tmp_path):
    service = _write_service_file(tmp_path / "service.json", FAKE_PASSWORD)
    dest = tmp_path / "internal-auth.env"
    dest.write_text("OPENCODE_AUTHZ=Basic antigo\nOUTRA=1\n", encoding="utf-8")
    assert _run_auth(service, dest).returncode == 0
    text = dest.read_text(encoding="utf-8")
    assert text == f"OUTRA=1\nOPENCODE_AUTHZ={FAKE_AUTHZ}\n"
    assert text.count("OPENCODE_AUTHZ=") == 1


def test_auth_is_idempotent(tmp_path):
    service = _write_service_file(tmp_path / "service.json", FAKE_PASSWORD)
    dest = tmp_path / "internal-auth.env"
    assert _run_auth(service, dest).returncode == 0
    before = dest.stat().st_mtime_ns
    second = _run_auth(service, dest)
    assert second.returncode == 0
    assert "sem mudança" in second.stdout
    assert dest.read_text(encoding="utf-8") == f"OPENCODE_AUTHZ={FAKE_AUTHZ}\n"
    assert dest.stat().st_mtime_ns == before      # não reescreveu
    assert not [p for p in dest.parent.iterdir() if p.name.startswith("internal-auth.env.")]


@pytest.mark.parametrize("password", ["", "com espaco", "linha1\nlinha2"])
def test_auth_refuses_bad_password_and_keeps_old_file(tmp_path, password):
    service = _write_service_file(tmp_path / "service.json", password)
    dest = tmp_path / "internal-auth.env"
    dest.write_text("OPENCODE_AUTHZ=Basic antigo\nOUTRA=1\n", encoding="utf-8")
    proc = _run_auth(service, dest)
    assert proc.returncode != 0
    assert dest.read_text(encoding="utf-8") == "OPENCODE_AUTHZ=Basic antigo\nOUTRA=1\n"
    assert not [p for p in dest.parent.iterdir() if p.name.startswith("internal-auth.env.")]


def test_auth_refuses_missing_service_file(tmp_path):
    dest = tmp_path / "internal-auth.env"
    proc = _run_auth(tmp_path / "nao-existe.json", dest)
    assert proc.returncode != 0
    assert not dest.exists()


def test_auth_refuses_strange_existing_opencode_line(tmp_path):
    """Linha OPENCODE_AUTHZ sem `Basic ` (valor estranho) aborta sem gravar nem apagar o arquivo."""
    service = _write_service_file(tmp_path / "service.json", FAKE_PASSWORD)
    dest = tmp_path / "internal-auth.env"
    original = "OPENCODE_AUTHZ=Bearer errado\nOUTRA=1\n"
    dest.write_text(original, encoding="utf-8")
    proc = _run_auth(service, dest)
    assert proc.returncode != 0
    assert dest.read_text(encoding="utf-8") == original


def test_auth_never_passes_value_in_argv(tmp_path):
    """Nenhum comando externo recebe a senha nem o header: o python lê o json pelo caminho."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    argv_log = tmp_path / "argv.log"
    real_python = shutil.which("python3")
    assert real_python
    _stub(bindir, "python3", f"""
printf '%s\\n' "$@" >> "{argv_log}"
exec "{real_python}" "$@"
""")
    service = _write_service_file(tmp_path / "service.json", FAKE_PASSWORD)
    dest = tmp_path / "internal-auth.env"
    proc = _run_auth(service, dest, bindir)
    assert proc.returncode == 0, proc.stderr
    assert dest.read_text(encoding="utf-8") == f"OPENCODE_AUTHZ={FAKE_AUTHZ}\n"
    logged = argv_log.read_text(encoding="utf-8")
    assert FAKE_PASSWORD not in logged
    assert FAKE_AUTHZ not in logged
    assert str(service) in logged and str(dest) in logged


def test_auth_script_text_has_no_password_value():
    text = AUTH_SCRIPT.read_text(encoding="utf-8")
    assert FAKE_PASSWORD not in text
    assert FAKE_AUTHZ not in text


# ---------------------------------------------------------------- caddy-sync.sh


@pytest.fixture
def sync_env(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    docker_log = tmp_path / "docker.log"
    status = tmp_path / "status.json"
    people = tmp_path / "people.yaml"
    people.write_text(PEOPLE, encoding="utf-8")
    site = tmp_path / "site"
    _stub(bindir, "tailscale", f'cat "{status}"\n')
    _stub(bindir, "docker", f"""
echo "$*" >> "{docker_log}"
case "$1" in
  run) exit "${{DOCKER_RUN_RC:-0}}" ;;
  inspect) echo "${{DOCKER_RUNNING:-true}}" ;;
  exec) exit 0 ;;
esac
""")
    return {"bindir": bindir, "docker_log": docker_log, "status": status,
            "people": people, "site": site}


def status_doc(Fulano Exemplo_ip: str = "192.0.2.10", joao_ip: str = "192.0.2.10") -> dict:
    return {
        "Self": {"TailscaleIPs": ["192.0.2.10"], "UserID": 99, "Tags": ["tag:homedesktop"]},
        "User": {"1": {"LoginName": "Fulano Exemplo@"}, "2": {"LoginName": "joao@"},
                 "99": {"LoginName": "tagged-devices"}},
        "Peer": {
            "a": {"TailscaleIPs": [Fulano Exemplo_ip], "UserID": 1, "Tags": []},
            "b": {"TailscaleIPs": [joao_ip], "UserID": 2, "Tags": []},
        },
    }


def _run_sync(env: dict, **extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(SYNC_SCRIPT)],
        env=_env(env["bindir"], PEOPLE_FILE=str(env["people"]), CADDY_SITE_DIR=str(env["site"]), **extra),
        capture_output=True, text=True, check=False,
    )


def _docker_calls(env: dict, verb: str) -> int:
    log = env["docker_log"]
    if not log.exists():
        return 0
    return sum(1 for line in log.read_text(encoding="utf-8").splitlines() if line.startswith(verb))


def test_sync_first_run_installs_and_reloads(sync_env):
    sync_env["status"].write_text(json.dumps(status_doc()), encoding="utf-8")
    proc = _run_sync(sync_env)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert (sync_env["site"] / "desktop.caddy").is_file()
    assert (sync_env["site"] / "admin-ips.caddy").read_text() == "remote_ip 192.0.2.10 192.0.2.10\n"
    assert not (sync_env["site"] / "files-ips.caddy").exists()   # : sem gate de arquivos
    assert _docker_calls(sync_env, "run") == 1          # validação com a imagem
    assert _docker_calls(sync_env, "exec") == 1         # reload


def test_sync_node_nas_writes_node_file_and_reloads_it(sync_env):
    sync_env["status"].write_text(json.dumps(status_doc()), encoding="utf-8")
    proc = subprocess.run(
        ["bash", str(SYNC_SCRIPT), "--node", "nas"],
        env=_env(sync_env["bindir"], PEOPLE_FILE=str(sync_env["people"]),
                 CADDY_SITE_DIR=str(sync_env["site"])),
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert (sync_env["site"] / "desktop-nas.caddy").is_file()
    assert not (sync_env["site"] / "desktop.caddy").exists()
    log = sync_env["docker_log"].read_text(encoding="utf-8")
    assert "/etc/caddy/desktop-nas.caddy" in log


def test_sync_unknown_option_is_refused(sync_env):
    proc = subprocess.run(
        ["bash", str(SYNC_SCRIPT), "--foo"],
        env=_env(sync_env["bindir"], PEOPLE_FILE=str(sync_env["people"]),
                 CADDY_SITE_DIR=str(sync_env["site"])),
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 2


def test_sync_reloads_only_when_something_changes(sync_env):
    sync_env["status"].write_text(json.dumps(status_doc()), encoding="utf-8")
    assert _run_sync(sync_env).returncode == 0
    second = _run_sync(sync_env)
    assert second.returncode == 0
    assert "sem mudança" in second.stdout
    assert _docker_calls(sync_env, "exec") == 1         # continua 1: não recarregou de novo


def test_sync_reloads_when_a_node_joins_admin(sync_env):
    sync_env["status"].write_text(json.dumps(status_doc()), encoding="utf-8")
    _run_sync(sync_env)
    doc = status_doc()
    doc["Peer"]["c"] = {"TailscaleIPs": ["192.0.2.10"], "UserID": 1, "Tags": []}   # novo celular do Fulano Exemplo
    sync_env["status"].write_text(json.dumps(doc), encoding="utf-8")
    proc = _run_sync(sync_env)
    assert proc.returncode == 0
    assert "192.0.2.10" in (sync_env["site"] / "admin-ips.caddy").read_text()
    assert _docker_calls(sync_env, "exec") == 2


def test_sync_friend_is_not_in_gates(sync_env):
    sync_env["status"].write_text(json.dumps(status_doc()), encoding="utf-8")
    _run_sync(sync_env)
    assert "192.0.2.10" not in (sync_env["site"] / "admin-ips.caddy").read_text()


def test_sync_validation_failure_changes_nothing(sync_env):
    sync_env["status"].write_text(json.dumps(status_doc()), encoding="utf-8")
    proc = _run_sync(sync_env, DOCKER_RUN_RC="1")
    assert proc.returncode != 0
    assert not (sync_env["site"] / "desktop.caddy").exists()
    assert _docker_calls(sync_env, "exec") == 0


def test_sync_stopped_container_writes_files_without_reload(sync_env):
    sync_env["status"].write_text(json.dumps(status_doc()), encoding="utf-8")
    proc = _run_sync(sync_env, DOCKER_RUNNING="false")
    assert proc.returncode == 0
    assert (sync_env["site"] / "admin-ips.caddy").is_file()
    assert _docker_calls(sync_env, "exec") == 0
    assert "sem reload" in proc.stdout


def test_sync_tailscale_failure_keeps_previous_gates(sync_env):
    sync_env["status"].write_text(json.dumps(status_doc()), encoding="utf-8")
    _run_sync(sync_env)
    before = (sync_env["site"] / "admin-ips.caddy").read_text()
    sync_env["status"].write_text("nao e json", encoding="utf-8")
    proc = _run_sync(sync_env)
    assert proc.returncode != 0
    assert (sync_env["site"] / "admin-ips.caddy").read_text() == before
