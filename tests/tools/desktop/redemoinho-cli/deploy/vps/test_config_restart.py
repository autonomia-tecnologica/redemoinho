"""Reinício por mudança de config (cloud-init/config-restart.sh), sem VPS.

- Estático: bash -n da biblioteca e do bootstrap; up() chama restart_changed depois do compose;
  só headscale reinicia (o Authelia mora no NAS, arch-328); caddy nunca é reiniciado.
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

VPS = ROOT / "ansible" / "files" / "border-server"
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
    _write(infra / "host" / "headscale" / "config.yaml", "listen_addr: x\n")
    _write(infra / "host" / "headscale" / "policy.hujson", '{"acls": []}\n')
    _write(vpn / "caddy" / "Caddyfile", ":443 {}\n")
    _write(vpn / "caddy" / "tls.caddy", "tls x\n")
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
    last_compose = body.rindex("up -d headscale")
    assert body.index("config-restart.sh") > last_compose
    assert body.index("restart_changed") > body.index("config-restart.sh")
    assert "restart_changed || die" in body


def test_library_restarts_only_headscale_and_never_caddy():
    text = LIB.read_text()
    m = re.search(r"for svc in ([a-z ]+); do", text)
    assert m, "lista de serviços não encontrada"
    assert m.group(1).split() == ["headscale", "caddy"]
    assert "authelia" not in re.sub(r"#.*", "", text), "o Authelia mora no NAS (arch-328)"
    assert "docker restart caddy" not in text
    assert '"$DOCKER" restart "$svc"' in text


def test_library_never_reads_secret_content_into_output():
    text = LIB.read_text()
    # Só sha256sum lê arquivos de segredo; cat só lê o registro de estado.
    assert not re.search(r"\bcat\b[^\n]*\$SECRETS", text)


# ---------- comportamento ----------


def test_first_run_restarts_headscale_and_records(env_tree):
    result = _restart_changed(env_tree)
    assert result.returncode == 0, result.stderr
    assert _restarts(env_tree) == ["headscale"]
    assert "config headscale: sem-registro; docker restart headscale" in result.stdout
    assert (env_tree["state"] / "headscale.manifest").is_file()
    assert stat.S_IMODE(env_tree["state"].stat().st_mode) == 0o700


def test_second_run_without_change_restarts_nothing(env_tree):
    assert _restart_changed(env_tree).returncode == 0
    _reset_log(env_tree)
    result = _restart_changed(env_tree)
    assert result.returncode == 0, result.stderr
    assert _restarts(env_tree) == []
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


def test_change_names_only_the_changed_file(env_tree):
    assert _restart_changed(env_tree).returncode == 0
    (env_tree["infra"] / "host" / "headscale" / "policy.hujson").write_text('{"y": 1}\n')
    result = _restart_changed(env_tree)
    assert "config headscale: mudou: policy.hujson; docker restart headscale" in result.stdout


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


def test_failed_health_keeps_old_record_and_stops_before_caddy(env_tree):
    result = _restart_changed(env_tree, FAKE_CURL_FAIL="8080")
    assert result.returncode == 7
    assert "não ficou saudável" in result.stderr
    assert _restarts(env_tree) == ["headscale"]
    assert not (env_tree["state"] / "headscale.manifest").exists()
    assert not (env_tree["state"] / "caddy.manifest").exists()

    # Próxima subida, saudável: como não há registro, reinicia de novo e grava.
    _reset_log(env_tree)
    result = _restart_changed(env_tree)
    assert result.returncode == 0, result.stderr
    assert _restarts(env_tree) == ["headscale"]
    assert (env_tree["state"] / "headscale.manifest").is_file()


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
    (env_tree["secrets"] / "headscale" / "headscale_oidc_client_secret").unlink()
    result = _restart_changed(env_tree)
    assert result.returncode == 0, result.stderr
    manifest = (env_tree["state"] / "headscale.manifest").read_text()
    assert "headscale_oidc_client_secret ausente" in manifest


def test_manifest_depends_on_content_not_on_root_path(tmp_path):
    """Duas árvores com o mesmo conteúdo mas caminhos diferentes dão o mesmo total."""
    totals = []
    for label in ("a", "b"):
        root = tmp_path / label
        infra, vpn, secrets = root / "infra", root / "vpn", root / "secrets"
        _write(infra / "host" / "headscale" / "config.yaml", "same\n")
        _write(infra / "host" / "headscale" / "policy.hujson", "same\n")
        _write(secrets / "headscale" / "headscale_oidc_client_secret", "same\n")
        tree = {"infra": infra, "vpn": vpn, "secrets": secrets, "state": root / "state",
                "docker": tmp_path / "bin" / "docker", "curl": tmp_path / "bin" / "curl",
                "log": root / "log"}
        result = _run_bash(
            tree,
            f'set -euo pipefail\n. "{LIB}"\ncr_manifest headscale\n',
        )
        assert result.returncode == 0, result.stderr
        totals.append(result.stdout.splitlines()[0])
    assert totals[0] == totals[1]
