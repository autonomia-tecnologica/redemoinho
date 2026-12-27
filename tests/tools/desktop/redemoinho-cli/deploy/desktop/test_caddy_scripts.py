"""Testes dos scripts do Caddy de nó (bin/caddy-env.sh e bin/caddy-sync.sh), com stubs.

Os stubs de sops, docker, tailscale e python3 ficam numa pasta temporária que entra na frente do
PATH. Nada toca o cofre real, o Docker real nem o tailscale real.

Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/desktop (venv de scratch; pytest não vem no sistema).
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import textwrap
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]

import pytest

DESKTOP_PC = ROOT / "ansible" / "files" / "trusted-device"
ENV_SCRIPT = DESKTOP_PC / "bin" / "caddy-env.sh"
SYNC_SCRIPT = DESKTOP_PC / "bin" / "caddy-sync.sh"
FAKE_TOKEN = "token-de-teste-nao-real-123"

# Público: só tags/node_tags/formato, sem nome. Os nomes reais vêm do `instance/redemoinho.yaml`.
PEOPLE = textwrap.dedent("""
    tags:
      "tag:homedesktop": [admins]
""")

# Privado (valor da instância): quem é admin e quem é guest; e os serviços do catálogo ligados.
INSTANCE = textwrap.dedent("""
    values:
      DNS_TOKEN_VAULT_KEY: chave_de_teste
      BORDER_SERVER_ADMIN_USERS: [Fulano]
      BORDER_SERVER_GUEST_USERS: [joao]
      SERVICES_ENABLED: [radicale, vaultwarden, languagetool, lute, adguard, api]
""")


def _stub(bindir: Path, name: str, body: str) -> None:
    path = bindir / name
    path.write_text("#!/usr/bin/env bash\n" + body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def _env(bindir: Path, **extra: str) -> dict[str, str]:
    env = dict(os.environ, DNS_PROVIDER="exemplo")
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


def _run_env(bindir: Path, dest: Path, instance: str = INSTANCE, **extra: str) -> subprocess.CompletedProcess:
    config = bindir.parent / "redemoinho.yaml"
    config.write_text(instance, encoding="utf-8")
    return subprocess.run(
        ["bash", str(ENV_SCRIPT)],
        env=_env(bindir, CADDY_ENV_FILE=str(dest), VAULT_FILE=str(dest.parent / "vault.yaml"),
                 INSTANCE_CONFIG=str(config), **extra),
        capture_output=True, text=True, check=False,
    )


def test_env_writes_token_0600_without_argv_leak(tmp_path, sops_bin):
    bindir, argv_log = sops_bin
    dest = tmp_path / "home" / ".config" / "caddy" / ".env"
    proc = _run_env(bindir, dest)
    assert proc.returncode == 0, proc.stderr
    assert dest.read_text(encoding="utf-8") == f"DNS_API_TOKEN={FAKE_TOKEN}\n"
    assert stat.S_IMODE(dest.stat().st_mode) == 0o600
    # o token nunca aparece em argv (nem do sops, nem do python) nem na saída do script
    assert FAKE_TOKEN not in argv_log.read_text(encoding="utf-8")
    assert FAKE_TOKEN not in proc.stdout + proc.stderr
    assert '["chave_de_teste"]' in argv_log.read_text(encoding="utf-8")


def test_env_without_vault_key_name_fails_before_the_vault(tmp_path, sops_bin):
    bindir, argv_log = sops_bin
    dest = tmp_path / ".env"
    proc = _run_env(bindir, dest, instance="values: {}\n")
    assert proc.returncode == 1
    assert "DNS_TOKEN_VAULT_KEY" in proc.stderr
    assert not dest.exists() and not argv_log.exists()


def test_env_script_text_has_no_token_value():
    assert FAKE_TOKEN not in ENV_SCRIPT.read_text(encoding="utf-8")


def test_env_replaces_existing_file_and_leaves_no_temp(tmp_path, sops_bin):
    bindir, _ = sops_bin
    dest = tmp_path / ".env"
    dest.write_text("DNS_API_TOKEN=antigo\n", encoding="utf-8")
    assert _run_env(bindir, dest).returncode == 0
    assert dest.read_text(encoding="utf-8") == f"DNS_API_TOKEN={FAKE_TOKEN}\n"
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".env.")]


def test_env_failure_keeps_old_file_and_writes_nothing_new(tmp_path, sops_bin):
    bindir, _ = sops_bin
    dest = tmp_path / ".env"
    dest.write_text("DNS_API_TOKEN=antigo\n", encoding="utf-8")
    proc = _run_env(bindir, dest, SOPS_STUB_MODE="fail")
    assert proc.returncode != 0
    assert dest.read_text(encoding="utf-8") == "DNS_API_TOKEN=antigo\n"
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".env.")]


@pytest.mark.parametrize("value", ["", "dois valores", "linha1\nlinha2"])
def test_env_refuses_empty_or_malformed_token(tmp_path, sops_bin, value):
    bindir, _ = sops_bin
    dest = tmp_path / ".env"
    proc = _run_env(bindir, dest, SOPS_STUB_VALUE=value)
    assert proc.returncode != 0
    assert not dest.exists()


# ---------------------------------------------------------------- caddy-sync.sh


@pytest.fixture
def sync_env(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    docker_log = tmp_path / "docker.log"
    status = tmp_path / "status.json"
    people = tmp_path / "people.yaml"
    people.write_text(PEOPLE, encoding="utf-8")
    config = tmp_path / "redemoinho.yaml"
    config.write_text(INSTANCE, encoding="utf-8")
    site = tmp_path / "site"
    site.mkdir()
    # O role `api` instala os TLS do Redemoinho no site; o caddy-sync os copia
    # para o stage antes de validar (conteúdo não importa: o docker é stub).
    (site / "redemoinho-ca.pem").write_text("stub\n", encoding="utf-8")
    _stub(bindir, "tailscale", f'cat "{status}"\n')
    _stub(bindir, "docker", f"""
echo "$*" >> "{docker_log}"
case "$1" in
  run) exit "${{DOCKER_RUN_RC:-0}}" ;;
  inspect) echo "${{DOCKER_RUNNING:-true false}}" ;;
  exec) exit 0 ;;
esac
""")
    return {"bindir": bindir, "docker_log": docker_log, "status": status,
            "people": people, "config": config, "site": site}


def status_doc(Fulano_ip: str = "192.0.2.9", joao_ip: str = "192.0.2.10") -> dict:
    return {
        "Self": {"TailscaleIPs": ["192.0.2.8"], "UserID": 99, "Tags": ["tag:homedesktop"]},
        "User": {"1": {"LoginName": "Fulano@"}, "2": {"LoginName": "joao@"},
                 "99": {"LoginName": "tagged-devices"}},
        "Peer": {
            "a": {"TailscaleIPs": [Fulano_ip], "UserID": 1, "Tags": []},
            "b": {"TailscaleIPs": [joao_ip], "UserID": 2, "Tags": []},
        },
    }


def _run_sync(env: dict, node: str = "", **extra: str) -> subprocess.CompletedProcess:
    command = ["bash", str(SYNC_SCRIPT)]
    if node:
        command += ["--node", node]
    return subprocess.run(
        command,
        env=_env(env["bindir"], PEOPLE_TEMPLATE=str(env["people"]), INSTANCE_CONFIG=str(env["config"]),
                 CADDY_SITE_DIR=str(env["site"]), **extra),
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
    assert (sync_env["site"] / "admin-ips.caddy").read_text() == "remote_ip 192.0.2.8 192.0.2.9\n"
    assert not (sync_env["site"] / "files-ips.caddy").exists()   # fatia 68: sem gate de arquivos
    assert _docker_calls(sync_env, "run") == 1          # validação com a imagem
    assert _docker_calls(sync_env, "exec") == 1         # reload


def test_sync_node_nas_writes_node_file_and_reloads_it(sync_env):
    sync_env["status"].write_text(json.dumps(status_doc()), encoding="utf-8")
    proc = subprocess.run(
        ["bash", str(SYNC_SCRIPT), "--node", "nas"],
        env=_env(sync_env["bindir"], PEOPLE_TEMPLATE=str(sync_env["people"]),
                 INSTANCE_CONFIG=str(sync_env["config"]), CADDY_SITE_DIR=str(sync_env["site"])),
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert (sync_env["site"] / "desktop-nas.caddy").is_file()
    assert not (sync_env["site"] / "desktop.caddy").exists()
    log = sync_env["docker_log"].read_text(encoding="utf-8")
    assert "/etc/caddy/desktop-nas.caddy" in log


def test_sync_merges_every_extra_catalog_separated_by_colon(sync_env, tmp_path):
    """`EXTRAS_CATALOG` com dois caminhos: o host dos dois catálogos entra no Caddyfile."""
    sync_env["status"].write_text(json.dumps(status_doc()), encoding="utf-8")
    def extra(name: str, port: int) -> Path:
        path = tmp_path / f"{name}.yaml"
        path.write_text(
            "services:\n"
            f"  - name: {name}\n"
            "    node: nas\n"
            f"    host: {name}\n"
            f"    port: {port}\n"
            "    exposure: guest\n"
            "    login: none\n"
            "    note: teste do catálogo extra\n",
            encoding="utf-8",
        )
        return path
    first = extra("extra-um", 8097)
    second = extra("extra-dois", 8098)
    proc = _run_sync(sync_env, "nas", EXTRAS_CATALOG=f"{first}:{second}",
                     REDEMOINHO_SERVICES_ENABLED='["extra-um","extra-dois"]')
    assert proc.returncode == 0, proc.stdout + proc.stderr
    text = (sync_env["site"] / "desktop-nas.caddy").read_text(encoding="utf-8")
    assert "extra-um.example.test {" in text
    assert "extra-dois.example.test {" in text


def test_sync_reads_house_env_file(sync_env, tmp_path):
    """O domínio/IPs da casa vêm do caddy.env gerado do instance/redemoinho.yaml."""
    sync_env["status"].write_text(json.dumps(status_doc()), encoding="utf-8")
    env_file = tmp_path / "caddy.env"
    env_file.write_text(
        "VPN_DOMAIN=casa.example\n"
        "TRUSTED_DEVICE_TAILNET_IP=192.0.2.18\n"
        "LOCAL_SERVER_TAILNET_IP=192.0.2.19\n"
        "BORDER_SERVER_TAILNET_IP=192.0.2.20\n",
        encoding="utf-8",
    )
    proc = subprocess.run(
        ["bash", str(SYNC_SCRIPT), "--node", "nas"],
        env=_env(sync_env["bindir"], PEOPLE_TEMPLATE=str(sync_env["people"]),
                 INSTANCE_CONFIG=str(sync_env["config"]), CADDY_SITE_DIR=str(sync_env["site"]),
                 CADDY_ENV_FILE=str(env_file)),
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    text = (sync_env["site"] / "desktop-nas.caddy").read_text(encoding="utf-8")
    assert "bind 192.0.2.19" in text
    assert "casa.example" in text


def test_sync_validates_with_the_instance_provider_and_stops_without_it(sync_env):
    sync_env["status"].write_text(json.dumps(status_doc()), encoding="utf-8")
    proc = _run_sync(sync_env, "nas", DNS_PROVIDER="")
    assert proc.returncode != 0
    assert "DNS_PROVIDER" in proc.stderr
    assert not (sync_env["site"] / "desktop-nas.caddy").exists()
    assert _run_sync(sync_env, "nas").returncode == 0
    assert "-e DNS_PROVIDER=exemplo -e DNS_API_TOKEN=" in sync_env["docker_log"].read_text(encoding="utf-8")


def test_sync_unknown_option_is_refused(sync_env):
    proc = subprocess.run(
        ["bash", str(SYNC_SCRIPT), "--foo"],
        env=_env(sync_env["bindir"], PEOPLE_TEMPLATE=str(sync_env["people"]),
                 INSTANCE_CONFIG=str(sync_env["config"]), CADDY_SITE_DIR=str(sync_env["site"])),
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
    doc["Peer"]["c"] = {"TailscaleIPs": ["192.0.2.2"], "UserID": 1, "Tags": []}   # novo celular do Fulano
    sync_env["status"].write_text(json.dumps(doc), encoding="utf-8")
    proc = _run_sync(sync_env)
    assert proc.returncode == 0
    assert "192.0.2.2" in (sync_env["site"] / "admin-ips.caddy").read_text()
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


def test_sync_restarting_container_writes_files_without_reload(sync_env):
    """Container em laço de reinício (Running e Restarting): o `docker exec` falharia; sem reload."""
    sync_env["status"].write_text(json.dumps(status_doc()), encoding="utf-8")
    proc = _run_sync(sync_env, DOCKER_RUNNING="true true")
    assert proc.returncode == 0, proc.stdout + proc.stderr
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
