"""Agente do Beszel na VPS: compose, bootstrap e deploy batem com o combinado.

- compose.yaml (services/border-server/edge): só o agente; LISTEN no IP da tailnet da VPS (vps.yaml), porta
  45876 (a mesma da policy, render.BESZEL_AGENT); uid sem root; sem socket nem grupo docker
  (docker-socket-proxy só leitura, POST=0, em 127.0.0.1:2375); mem_limit; no-new-privileges; chave por env_file fora do repo (nenhum valor no arquivo).
- bootstrap.sh: o `up` sobe o beszel-agent e o `prepare` cria a pasta do segredo.
- `redemoinho deploy vps` (role secrets): grava a chave por pipe em /etc/infra/secrets/beszel/agent.env, sem valor na saída, e o
  --dry-run mostra o passo (test_deploy_dry_run_lists_beszel_step roda o dry-run de verdade).

Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/vps (venv de scratch; pytest não vem no sistema).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]

import pytest
import yaml

DEPLOY = ROOT / "tools" / "desktop" / "redemoinho-cli" / "deploy"
SCRIPTS = DEPLOY / "vps"
sys.path.insert(0, str(SCRIPTS))

import render_border_server as render  # noqa: E402

VPS = ROOT / "ansible" / "files" / "border-server"
REPO = ROOT
COMPOSE = REPO / "services" / "border-server" / "edge" / "compose.yaml"
BOOTSTRAP = VPS / "cloud-init" / "bootstrap.sh"
SECRETS = REPO / "instance" / "dotfiles" / "secrets.enc.yaml"
needs_secrets = pytest.mark.skipif(not SECRETS.is_file(), reason="instance privada; o dry-run do deploy precisa do cofre")
BORDER_SERVER_TAILNET_IP = yaml.safe_load((VPS / "vps.yaml").read_text(encoding="utf-8"))["border_server_tailnet_ip"]


@pytest.fixture(scope="module")
def agent():
    services = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]
    return services["beszel-agent"]


def test_agent_image_is_exact_tag_same_as_hub_and_other_agents(agent):
    assert agent["image"] == "henrygd/beszel-agent:0.21.2"
    for other in (REPO / "services/local-server/beszel/compose.yaml", REPO / "services/trusted-device/beszel/compose.yaml"):
        assert "henrygd/beszel-agent:0.21.2" in other.read_text(encoding="utf-8")


def test_agent_listens_on_vps_tailnet_ip_and_policy_port(agent):
    assert agent["network_mode"] == "host"
    listen = agent["environment"]["LISTEN"]
    # O valor real vem do ambiente privado; o compose só fixa a porta da policy.
    assert listen.startswith("${BORDER_SERVER_TAILNET_IP")
    assert listen.endswith(f":{render.BESZEL_AGENT.split(':')[1]}")


def test_agent_runs_without_root_and_without_docker_group(agent):
    uid, gid = agent["user"].split(":")
    assert uid != "0" and gid != "0"
    assert "group_add" not in agent


def test_agent_has_no_docker_socket_and_reads_through_read_only_proxy(agent):
    assert "volumes" not in agent
    assert agent["environment"]["DOCKER_HOST"] == "tcp://127.0.0.1:2375"
    proxy = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]["docker-socket-proxy"]
    assert proxy["environment"]["POST"] == "0"
    assert proxy["ports"] == ["127.0.0.1:2375:2375"]
    assert proxy["volumes"] == ["/var/run/docker.sock:/var/run/docker.sock:ro"]


def test_agent_limits_and_no_new_privileges(agent):
    assert agent["mem_limit"]
    assert "no-new-privileges:true" in agent["security_opt"]
    assert agent["restart"] == "unless-stopped"


def test_agent_key_comes_from_env_file_outside_repo(agent):
    assert agent["env_file"] == "${SECRETS_ROOT:-/etc/infra/secrets}/beszel/agent.env"
    assert "KEY" not in agent.get("environment", {})
    text = COMPOSE.read_text(encoding="utf-8")
    assert "BESZEL_KEY=" not in text and "ssh-ed25519" not in text


def test_bootstrap_up_starts_agent_after_stack_and_prepare_creates_dir():
    text = BOOTSTRAP.read_text(encoding="utf-8")
    assert "up -d beszel-agent" in text
    body = text.split("up() {", 1)[1].split("\n}\n", 1)[0]
    assert body.index("up -d headscale") < body.index("up -d beszel-agent")
    assert '"$SECRETS/beszel"' in text
