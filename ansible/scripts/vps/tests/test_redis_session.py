"""Sessão do Authelia no Redis: compose, redis.conf, config e scripts.

- services/vps/edge/compose.yaml: serviço `redis` (tag exata), rede do host, AOF em `$VPN_ROOT/redis`, `mem_limit`,
  `no-new-privileges`, conf e snippet `requirepass` montados `:ro`, healthcheck que lê a senha do
  snippet (nunca em argv) e o Authelia esperando `service_healthy`.
- `host/redis/redis.conf`: só loopback, AOF com `everysec`, `noeviction`, `include` do snippet
  (nenhum valor de senha no arquivo).
- `services/vps/edge/authelia/configuration.yml`: `session.redis` em `127.0.0.1:6379`, senha por `secret`.
- `bootstrap.sh`: `prepare` cria as pastas, `gen` gera o raw e deriva o snippet, `up` recria o
  Redis antes do Authelia; `deploy.sh` lista os dois gerados e `config-restart.sh` reinicia o
  Authelia quando a senha muda.
- Nenhum valor de senha no repo: `requirepass` seguido de hex não aparece em arquivo nenhum.

Rodar: pytest ansible/scripts/vps/tests (venv de scratch; pytest não vem no sistema).
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
import yaml

SCRIPTS = Path(__file__).resolve().parents[1]
VPS = Path(__file__).resolve().parents[1].parents[1] / "files" / "vps"
REPO = SCRIPTS.parents[2]
COMPOSE = REPO / "services" / "vps" / "edge" / "compose.yaml"
REDIS_CONF = VPS / "host" / "redis" / "redis.conf"
AUTHELIA_CONFIG = REPO / "services" / "vps" / "edge" / "authelia" / "configuration.yml"
BOOTSTRAP = VPS / "cloud-init" / "bootstrap.sh"
CONFIG_RESTART = VPS / "cloud-init" / "config-restart.sh"
DEPLOY = SCRIPTS / "deploy.sh"

# `requirepass` seguido de um valor hex (o bug que este teste existe para pegar).
LEAKED_PASSWORD = re.compile(r"requirepass[ \t]+[0-9a-fA-F]{16,}")
SCAN_SKIP = {".git", "__pycache__", "node_modules", ".venv", "venv", ".mypy_cache",
             ".pytest_cache", ".ruff_cache", "build", "dist", "instance", "extras", "media", "games"}


def _func_body(text: str, header: str) -> str:
    """Corpo de uma função bash `nome() {` até a linha `}` no início."""
    start = text.index(header) + len(header)
    end = text.index("\n}\n", start)
    return text[start:end]


@pytest.fixture(scope="module")
def services() -> dict:
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]


@pytest.fixture(scope="module")
def redis(services) -> dict:
    assert "redis" in services, "serviço redis ausente no compose"
    return services["redis"]


@pytest.fixture(scope="module")
def redis_conf() -> str:
    return REDIS_CONF.read_text(encoding="utf-8")


# ---------- compose ----------


def test_redis_image_uses_exact_tag(redis):
    assert re.fullmatch(r"redis:\d+\.\d+\.\d+-alpine", redis["image"]), redis["image"]


def test_redis_is_on_host_network_and_does_not_publish_ports(redis):
    assert redis["network_mode"] == "host"
    assert "ports" not in redis
    assert redis["container_name"] == "redis"


def test_redis_restarts_and_has_limits_and_no_new_privileges(redis):
    assert redis["restart"] == "unless-stopped"
    assert redis["mem_limit"]
    assert "no-new-privileges:true" in redis["security_opt"]


def test_redis_mounts_conf_secret_and_data(redis):
    assert redis["volumes"] == [
        "${MACHINE_CONFIG:?defina MACHINE_CONFIG}/redis/redis.conf:/usr/local/etc/redis/redis.conf:ro",
        "${SECRETS_ROOT:-/etc/infra/secrets}/redis/requirepass.conf:/run/secrets/redis_requirepass.conf:ro",
        "${VPN_ROOT:-/srv/vpn}/redis:/data",
    ]


def test_redis_runs_the_repo_conf_and_has_a_healthcheck_without_password_in_argv(redis):
    assert redis["command"] == ["redis-server", "/usr/local/etc/redis/redis.conf"]
    health = redis["healthcheck"]
    assert health["test"][0] == "CMD-SHELL"
    cmd = health["test"][1]
    # A senha vem do snippet por substituição de comando, nunca literal.
    assert "REDISCLI_AUTH" in cmd and "redis-cli ping" in cmd
    assert "/run/secrets/redis_requirepass.conf" in cmd
    assert not LEAKED_PASSWORD.search(cmd)
    for key in ("interval", "timeout", "retries"):
        assert key in health


def test_authelia_waits_for_a_healthy_redis(services):
    depends = services["authelia"]["depends_on"]
    assert depends["redis"]["condition"] == "service_healthy"


# ---------- redis.conf ----------


@pytest.mark.parametrize(
    "directive",
    [
        r"bind 127\.0\.0\.1",
        r"protected-mode yes",
        r"port 6379",
        r"dir /data",
        r"appendonly yes",
        r"appendfsync everysec",
        r'save ""',
        r"maxmemory 64mb",
        r"maxmemory-policy noeviction",
        r"include /run/secrets/redis_requirepass\.conf",
    ],
)
def test_redis_conf_directives(redis_conf, directive):
    assert re.search(rf"(?m)^{directive}$", redis_conf), directive


def test_redis_conf_listens_only_on_loopback_and_has_no_password_value(redis_conf):
    assert "0.0.0.0" not in redis_conf
    assert not re.search(r"(?m)^requirepass\b", redis_conf)
    assert not LEAKED_PASSWORD.search(redis_conf)


# ---------- Authelia ----------


def test_authelia_session_uses_redis_with_secret_password():
    text = AUTHELIA_CONFIG.read_text(encoding="utf-8")
    session = text.split("\nsession:", 1)[1].split("\nstorage:", 1)[0]
    assert "  redis:" in session
    assert "host: '127.0.0.1'" in session
    assert "port: 6379" in session
    assert "password: '{{ secret \"/secrets/authelia_redis_password\" }}'" in session
    # O provider em memória é o que cai no restart; a config não pode voltar para ele.
    assert "redis" in session


# ---------- scripts ----------


def test_gen_creates_raw_and_derives_the_requirepass_snippet():
    body = _func_body(BOOTSTRAP.read_text(encoding="utf-8"), "gen() {")
    assert "$SECRETS/authelia/authelia_redis_password" in body
    assert "$SECRETS/redis/requirepass.conf" in body
    assert "openssl rand -hex 32" in body
    assert "printf 'requirepass '" in body
    # O snippet é achatado (sem quebra de linha do raw) e volta a 0444 para o usuário `redis`.
    assert "tr -d '\\n'" in body
    assert 'chmod 0444 "$SECRETS/redis/requirepass.conf"' in body


def test_prepare_creates_redis_directories():
    body = _func_body(BOOTSTRAP.read_text(encoding="utf-8"), "prepare() {")
    assert '"$SECRETS/redis"' in body
    assert "redis" in body.split("install -d -m0755 \"$VPN_ROOT\"/{", 1)[1].split("}", 1)[0]


def test_up_recreates_redis_before_authelia():
    body = _func_body(BOOTSTRAP.read_text(encoding="utf-8"), "up() {")
    redis_up = body.index("--force-recreate redis")
    authelia_up = body.index("up -d --build authelia")
    assert redis_up < authelia_up
    assert "up -d --force-recreate redis" in body


def test_deploy_lists_both_generated_names():
    text = DEPLOY.read_text(encoding="utf-8")
    generated = text.split("GENERATED=(", 1)[1].split("\n)", 1)[0]
    assert "authelia_redis_password" in generated
    assert "redis/requirepass.conf" in generated


def test_config_restart_tracks_the_redis_password():
    text = CONFIG_RESTART.read_text(encoding="utf-8")
    authelia = text.split("    authelia)", 1)[1].split(";;", 1)[0]
    assert '"$SECRETS/authelia/authelia_redis_password"' in authelia


# ---------- segredo fora do repo ----------


def _repo_files():
    """Percorre o repo podando as pastas grandes/privadas antes de descer."""
    for dirpath, dirnames, filenames in os.walk(REPO):
        dirnames[:] = [d for d in dirnames if d not in SCAN_SKIP]
        for name in filenames:
            path = Path(dirpath) / name
            if path.is_symlink():
                continue
            yield path


def test_no_redis_password_value_in_the_repo():
    leaked = []
    for path in _repo_files():
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if LEAKED_PASSWORD.search(text):
            leaked.append(path.relative_to(REPO))
    assert leaked == [], f"requirepass com valor em: {leaked}"


def test_docs_point_to_the_same_secret_files():
    host_readme = (REPO / "docs" / "ansible" / "vps" / "host.md").read_text(encoding="utf-8")
    assert "authelia_redis_password" in host_readme
    assert "redis/requirepass.conf" in host_readme
    backup_readme = (REPO / "docs" / "services" / "backup.md").read_text(encoding="utf-8")
    assert "Redis da sessão do Authelia" in backup_readme
    assert "regera a senha" in backup_readme
