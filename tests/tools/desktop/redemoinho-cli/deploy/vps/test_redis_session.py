"""Sessão do Authelia no Redis, no NAS (arch-328): compose, redis.conf, config e deploy.

- services/local-server/authelia/compose.yaml: serviço `redis` (tag exata), rede do host, AOF em
  `$APPS_ROOT/authelia-redis`, `mem_limit`, `no-new-privileges`, conf e snippet `requirepass` montados `:ro`,
  healthcheck que lê a senha do snippet (nunca em argv) e o Authelia esperando `service_healthy`.
- `services/local-server/authelia/redis.conf`: só loopback, AOF com `everysec`, `noeviction`, `include` do snippet
  (nenhum valor de senha no arquivo).
- `services/local-server/authelia/configuration.yml`: `session.redis` em `127.0.0.1:6379`, senha por `secret`.
- role `nas` (tasks/sso*.yml): gera a senha (só se faltar) e o snippet 0444; mudança reinicia o stack.
- A VPS não tem mais Redis nem Authelia.
- Nenhum valor de senha no repo: `requirepass` seguido de hex não aparece em arquivo nenhum.

Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/vps (venv de scratch; pytest não vem no sistema).
"""

from __future__ import annotations

import os
import re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]

import pytest
import yaml

DEPLOY = ROOT / "tools" / "desktop" / "redemoinho-cli" / "deploy"
SCRIPTS = DEPLOY / "vps"
VPS = ROOT / "ansible" / "files" / "border-server"
REPO = ROOT
SSO = REPO / "services" / "local-server" / "authelia"
COMPOSE = SSO / "compose.yaml"
REDIS_CONF = SSO / "redis.conf"
AUTHELIA_CONFIG = SSO / "configuration.yml"
ROLE_TASKS = REPO / "ansible" / "roles" / "local_server" / "tasks"
BOOTSTRAP = VPS / "cloud-init" / "bootstrap.sh"
EDGE = REPO / "services" / "border-server" / "edge" / "compose.yaml"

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


def test_redis_restarts_and_has_limits_and_no_new_privileges(redis):
    assert redis["restart"] == "unless-stopped"
    assert redis["mem_limit"]
    assert "no-new-privileges:true" in redis["security_opt"]


def test_redis_mounts_conf_secret_and_data(redis):
    assert redis["volumes"] == [
        "./redis.conf:/usr/local/etc/redis/redis.conf:ro",
        "${HOME}/.config/authelia/secrets/redis_requirepass.conf:/run/secrets/redis_requirepass.conf:ro",
        "${APPS_ROOT}/authelia-redis:/data",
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


# ---------- deploy (role nas) ----------


def test_deploy_generates_the_password_once_and_derives_the_snippet():
    tasks = yaml.safe_load((ROLE_TASKS / "sso_secrets.yml").read_text(encoding="utf-8"))
    gen = next(t for t in tasks if t["name"].startswith("SSO: segredos do Authelia"))
    assert "authelia_redis_password" in gen["loop"]
    assert "openssl rand -hex 32" in gen["ansible.builtin.shell"]["cmd"]
    assert gen["ansible.builtin.shell"]["creates"].endswith("/{{ item }}")
    assert gen["no_log"] is True
    snippet = next(t for t in tasks if t["name"] == "SSO: snippet requirepass do Redis")
    copy = snippet["ansible.builtin.copy"]
    assert copy["content"].startswith("requirepass {{ local_server_sso_redis_pw.content | b64decode | trim }}")
    # 0444: o redis-server roda como `redis` na imagem e o arquivo é montado sozinho.
    assert copy["mode"] == "0444" and snippet["no_log"] is True
    index = yaml.safe_load((ROLE_TASKS / "sso.yml").read_text(encoding="utf-8"))
    restart = next(t for t in index if t["name"] == "SSO: reinicia o Authelia se algo mudou")
    assert "local_server_sso_redis_snippet is changed" in restart["when"]


def test_the_vps_has_no_redis_anymore():
    edge = yaml.safe_load(EDGE.read_text(encoding="utf-8"))["services"]
    assert "redis" not in edge and "authelia" not in edge
    boot = BOOTSTRAP.read_text(encoding="utf-8")
    assert "redis" not in boot and "requirepass" not in boot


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
    nas_readme = (REPO / "docs" / "ansible" / "nas.md").read_text(encoding="utf-8")
    assert "authelia_redis_password" in nas_readme
    assert "redis_requirepass.conf" in nas_readme
    backup_readme = (REPO / "docs" / "services" / "backup.md").read_text(encoding="utf-8")
    assert "Redis da sessão do Authelia" in backup_readme
    assert "regera a senha" in backup_readme
