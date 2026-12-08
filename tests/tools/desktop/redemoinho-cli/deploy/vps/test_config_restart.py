"""Reinício por mudança de config (cloud-init/config-restart.sh), sem VPS.

- Estático: bash -n da biblioteca e do bootstrap; up() chama restart_changed depois do compose;
  a ordem é authelia antes de headscale; caddy nunca é reiniciado.
- Comportamento: diretórios temporários no lugar de /srv e /etc, `docker` e `curl` falsos (scripts
  que só registram chamadas). Confere: hash por conteúdo (não por caminho), reinício só do que
  mudou, primeira vez reinicia, sem mudança não reinicia nada, registro só depois de saudável,
  e conteúdo de segredo nunca aparece na saída nem no log dos comandos.
Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/vps
"""

from __future__ import annotations

import os
import re
import stat
import subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]

import pytest

VPS = ROOT / "ansible" / "files" / "vps"
LIB = VPS / "cloud-init" / "config-restart.sh"
BOOT = VPS / "cloud-init" / "bootstrap.sh"

SECRET_MARKER = "SEGREDO-NAO-PODE-VAZAR-12345"  # gitleaks:allow (valor falso de teste)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def _fake_cmd(path: Path, body: str) -> Path:
    path.write_text("#!/usr/bin/env bash\nset -u\n" + body)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


@pytest.fixture()
def env_tree(tmp_path: Path) -> dict:
    """Árvore falsa com a mesma forma da VPS: repo, /srv/vpn, /etc/infra/secrets, registro."""
    infra = tmp_path / "srv" / "infra"
    vpn = tmp_path / "srv" / "vpn"
    secrets = tmp_path / "etc" / "secrets"
    _write(infra / "edge" / "authelia" / "configuration.yml", "server: {}\n")
    _write(infra / "host" / "headscale" / "config.yaml", "listen_addr: x\n")
    _write(infra / "host" / "headscale" / "policy.hujson", '{"acls": []}\n')
    _write(vpn / "authelia" / "users.yml", "users: {}\n")
    _write(vpn / "caddy" / "Caddyfile", ":443 {}\n")
    _write(vpn / "caddy" / "internal.caddy", "vpn.x { }\n")
    for name in ("authelia_session_secret", "authelia_storage_key", "authelia_reset_jwt_secret",
                 "authelia_oidc_hmac_secret", "authelia_oidc_jwk.pem",
                 "headscale_oidc_client_secret_digest", "authelia_redis_password"):
        _write(secrets / "authelia" / name, f"{SECRET_MARKER} {name}\n")
    _write(secrets / "headscale" / "headscale_oidc_client_secret", f"{SECRET_MARKER} hs\n")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "calls.log"
    docker = _fake_cmd(
        bin_dir / "docker",
        'printf "docker %s\\n" "$*" >> "$FAKE_LOG"\nexit 0\n',
    )
    curl = _fake_cmd(
        bin_dir / "curl",
        'printf "curl %s\\n" "$*" >> "$FAKE_LOG"\n'
        'case "$*" in *"${FAKE_CURL_FAIL:-@nada@}"*) exit 22 ;; esac\nexit 0\n',
    )
    return {
        "infra": infra,
        "vpn": vpn,
        "secrets": secrets,
        "state": vpn / ".state",
        "docker": docker,
        "curl": curl,
        "log": log,
    }


def _env(tree: dict, **extra: str) -> dict:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "INFRA": str(tree["infra"]),
        "VPN_ROOT": str(tree["vpn"]),
        "SECRETS": str(tree["secrets"]),
        "CONFIG_STATE_DIR": str(tree["state"]),
        "DOCKER": str(tree["docker"]),
        "CURL": str(tree["curl"]),
        "HEALTH_TRIES": "2",
        "HEALTH_SLEEP": "0",
        "FAKE_LOG": str(tree["log"]),
    }
    env.update(extra)
    return env


def _run_bash(tree: dict, script: str, **extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", "-c", script],
        env=_env(tree, **extra),
        capture_output=True,
        text=True,
        timeout=60,
    )


def _restart_changed(tree: dict, **extra: str) -> subprocess.CompletedProcess:
    # Mesmo jeito que o up() chama: dentro de `||`, com set -euo pipefail no script.
    script = (
        'set -euo pipefail\n'
        f'. "{LIB}"\n'
        'restart_changed || exit 7\n'
    )
    return _run_bash(tree, script, **extra)


def _calls(tree: dict) -> list[str]:
    if not tree["log"].exists():
        return []
    return tree["log"].read_text().splitlines()


def _restarts(tree: dict) -> list[str]:
    return [c.split()[-1] for c in _calls(tree) if c.startswith("docker restart")]


def _reset_log(tree: dict) -> None:
    tree["log"].unlink(missing_ok=True)


# ---------- estático ----------


def test_scripts_parse_with_bash_n():
    for path in (LIB, BOOT):
        subprocess.run(["bash", "-n", str(path)], check=True)


def test_up_restarts_after_compose_and_sources_library():
    text = BOOT.read_text()
    up = re.search(r"^up\(\) \{\n(.*?)^\}\n", text, re.S | re.M)
    assert up, "função up não encontrada"
    body = up.group(1)
    last_compose = body.rindex("headscale apps")
    assert body.index("config-restart.sh") > last_compose
    assert body.index("restart_changed") > body.index("config-restart.sh")
    assert "restart_changed || die" in body


def test_library_restarts_authelia_before_headscale_and_never_caddy():
    text = LIB.read_text()
    m = re.search(r"for svc in ([a-z ]+); do", text)
    assert m, "lista de serviços não encontrada"
    order = m.group(1).split()
    assert order.index("authelia") < order.index("headscale")
    assert "docker restart caddy" not in text
    assert '"$DOCKER" restart "$svc"' in text


def test_library_never_reads_secret_content_into_output():
    text = LIB.read_text()
    # Só sha256sum lê arquivos de segredo; cat só lê o registro de estado.
    assert not re.search(r"\bcat\b[^\n]*\$SECRETS", text)


# ---------- comportamento ----------


def test_first_run_restarts_authelia_then_headscale_and_records(env_tree):
    result = _restart_changed(env_tree)
    assert result.returncode == 0, result.stderr
    assert _restarts(env_tree) == ["authelia", "headscale"]
    assert "config authelia: sem-registro; docker restart authelia" in result.stdout
    assert "config headscale: sem-registro; docker restart headscale" in result.stdout
    assert (env_tree["state"] / "authelia.manifest").is_file()
    assert (env_tree["state"] / "headscale.manifest").is_file()
    assert stat.S_IMODE(env_tree["state"].stat().st_mode) == 0o700


def test_second_run_without_change_restarts_nothing(env_tree):
    assert _restart_changed(env_tree).returncode == 0
    _reset_log(env_tree)
    result = _restart_changed(env_tree)
    assert result.returncode == 0, result.stderr
    assert _restarts(env_tree) == []
    assert "config authelia: sem mudança, não reinicia" in result.stdout
    assert "config headscale: sem mudança, não reinicia" in result.stdout


@pytest.mark.parametrize(
    "target",
    [
        "infra/host/headscale/policy.hujson",
        "infra/host/headscale/config.yaml",
        "secrets/headscale/headscale_oidc_client_secret",
    ],
)
def test_change_in_headscale_files_restarts_only_headscale(env_tree, target):
    assert _restart_changed(env_tree).returncode == 0
    _reset_log(env_tree)
    root, _, rest = target.partition("/")
    (env_tree[root] / rest).write_text("novo conteudo\n")
    result = _restart_changed(env_tree)
    assert result.returncode == 0, result.stderr
    assert _restarts(env_tree) == ["headscale"]


@pytest.mark.parametrize(
    "target",
    [
        "edge/authelia/configuration.yml",
        "vpn/authelia/users.yml",
        "secrets/authelia/authelia_session_secret",
        "secrets/authelia/authelia_oidc_hmac_secret",
        "secrets/authelia/headscale_oidc_client_secret_digest",
        "secrets/authelia/authelia_redis_password",
    ],
)
def test_change_in_authelia_files_restarts_only_authelia(env_tree, target):
    assert _restart_changed(env_tree).returncode == 0
    _reset_log(env_tree)
    base = {"host": env_tree["infra"] / "host", "edge": env_tree["infra"] / "edge",
            "vpn": env_tree["vpn"], "secrets": env_tree["secrets"]}
    root, _, rest = target.partition("/")
    path = base[root] / rest
    path.write_text("novo conteudo\n")
    result = _restart_changed(env_tree)
    assert result.returncode == 0, result.stderr
    assert _restarts(env_tree) == ["authelia"]
    assert "mudou: " in result.stdout
    assert path.name in result.stdout


def test_authelia_health_uses_tailnet_ip(env_tree):
    """O compose publica o Authelia só no IP da tailnet; 127.0.0.1:9091 não existe."""
    result = _restart_changed(env_tree, VPS_TAILNET_IP="192.0.2.10")
    assert result.returncode == 0, result.stderr
    curls = [c for c in _calls(env_tree) if c.startswith("curl")]
    assert any("192.0.2.10:9091/api/health" in c for c in curls), curls
    assert not any("127.0.0.1:9091" in c for c in curls), curls


def test_change_names_only_the_changed_file(env_tree):
    assert _restart_changed(env_tree).returncode == 0
    (env_tree["vpn"] / "authelia" / "users.yml").write_text("users: {x: 1}\n")
    result = _restart_changed(env_tree)
    assert "config authelia: mudou: users.yml; docker restart authelia" in result.stdout


def test_caddy_change_is_reloaded_not_restarted(env_tree):
    assert _restart_changed(env_tree).returncode == 0
    _reset_log(env_tree)
    result = _restart_changed(env_tree)
    assert "config caddy: sem mudança, não recarrega" in result.stdout
    assert not env_tree["log"].exists() or "caddy reload" not in env_tree["log"].read_text()
    (env_tree["vpn"] / "caddy" / "Caddyfile").write_text(":8443 {}\n")
    result = _restart_changed(env_tree)
    assert result.returncode == 0, result.stderr
    assert _restarts(env_tree) == []
    assert "docker exec caddy caddy reload --config /etc/caddy/Caddyfile" in env_tree["log"].read_text()
    assert "config caddy: recarregado; registro gravado" in result.stdout


def test_failed_health_keeps_old_record_and_stops_before_headscale(env_tree):
    result = _restart_changed(env_tree, FAKE_CURL_FAIL="9091")
    assert result.returncode == 7
    assert "não ficou saudável" in result.stderr
    assert _restarts(env_tree) == ["authelia"]
    assert not (env_tree["state"] / "authelia.manifest").exists()
    assert not (env_tree["state"] / "headscale.manifest").exists()

    # Próxima subida, saudável: como não há registro, reinicia de novo e grava.
    _reset_log(env_tree)
    result = _restart_changed(env_tree)
    assert result.returncode == 0, result.stderr
    assert _restarts(env_tree) == ["authelia", "headscale"]
    assert (env_tree["state"] / "authelia.manifest").is_file()


def test_failed_health_after_change_does_not_overwrite_record(env_tree):
    assert _restart_changed(env_tree).returncode == 0
    saved = (env_tree["state"] / "headscale.manifest").read_text()
    _reset_log(env_tree)
    (env_tree["infra"] / "host" / "headscale" / "policy.hujson").write_text('{"x": 1}\n')
    result = _restart_changed(env_tree, FAKE_CURL_FAIL="8080")
    assert result.returncode == 7
    assert _restarts(env_tree) == ["headscale"]
    assert (env_tree["state"] / "headscale.manifest").read_text() == saved

    # Ainda diferente do registro: a próxima subida saudável reinicia o headscale de novo.
    _reset_log(env_tree)
    result = _restart_changed(env_tree)
    assert result.returncode == 0, result.stderr
    assert _restarts(env_tree) == ["headscale"]
    assert "mudou: policy.hujson" in result.stdout


def test_secret_content_never_appears_in_output_or_command_log(env_tree):
    result = _restart_changed(env_tree)
    assert result.returncode == 0, result.stderr
    assert SECRET_MARKER not in result.stdout
    assert SECRET_MARKER not in result.stderr
    assert SECRET_MARKER not in "\n".join(_calls(env_tree))
    # Nem no registro: só nomes e sha256.
    for state_file in env_tree["state"].glob("*.manifest"):
        assert SECRET_MARKER not in state_file.read_text()


def test_missing_file_is_recorded_as_absent_and_does_not_crash(env_tree):
    (env_tree["secrets"] / "authelia" / "authelia_oidc_jwk.pem").unlink()
    result = _restart_changed(env_tree)
    assert result.returncode == 0, result.stderr
    manifest = (env_tree["state"] / "authelia.manifest").read_text()
    assert "authelia_oidc_jwk.pem ausente" in manifest


def test_manifest_depends_on_content_not_on_root_path(tmp_path):
    """Duas árvores com o mesmo conteúdo mas caminhos diferentes dão o mesmo total."""
    totals = []
    for label in ("a", "b"):
        root = tmp_path / label
        infra, vpn, secrets = root / "infra", root / "vpn", root / "secrets"
        _write(infra / "host" / "authelia" / "configuration.yml", "same\n")
        _write(vpn / "authelia" / "users.yml", "same\n")
        for name in ("authelia_session_secret", "authelia_storage_key", "authelia_reset_jwt_secret",
                     "authelia_oidc_hmac_secret", "authelia_oidc_jwk.pem",
                     "headscale_oidc_client_secret_digest", "authelia_redis_password"):
            _write(secrets / "authelia" / name, "same\n")
        tree = {"infra": infra, "vpn": vpn, "secrets": secrets, "state": root / "state",
                "docker": tmp_path / "bin" / "docker", "curl": tmp_path / "bin" / "curl",
                "log": root / "log"}
        result = _run_bash(
            tree,
            f'set -euo pipefail\n. "{LIB}"\ncr_manifest authelia\n',
        )
        assert result.returncode == 0, result.stderr
        totals.append(result.stdout.splitlines()[0])
    assert totals[0] == totals[1]
