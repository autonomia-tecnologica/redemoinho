"""Declaração do serviço do painel no NAS: role, compose, Dockerfile e README.

O deploy é da pessoa; esta suíte confere que o role `panel` instala o pacote de
`apps/panel/backend/`, que o container escuta só em loopback, que a CA e a
revogação entram somente leitura, que os tokens ficam fora do repo e que a VPS
não é mais o alvo.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parents[3]
BACKEND = ROOT / "apps" / "panel" / "backend"
ROLE = ROOT / "ansible" / "roles" / "panel"
DEFAULTS = yaml.safe_load((ROLE / "defaults" / "main.yml").read_text(encoding="utf-8"))
COMPOSE = ROLE / "templates" / "compose.yaml.j2"
DOCKERFILE = ROLE / "files" / "Dockerfile"
README = ROOT / "docs" / "ansible" / "vps" / "host" / "panel.md"
NAS_DOC = ROOT / "docs" / "ansible" / "nas.md"
VPS_DEPLOY_SH = ROOT / "ansible" / "scripts" / "vps" / "deploy.sh"
VPS_YAML = ROOT / "ansible" / "files" / "vps" / "vps.yaml"


def test_role_is_off_by_default_and_loopback():
    assert DEFAULTS["panel_enabled"] is False
    assert DEFAULTS["panel_bind"] == "127.0.0.1"
    assert DEFAULTS["panel_port"] == 8711
    assert DEFAULTS["panel_image"] == "infra/painel:0.2.0"


def test_compose_is_proxy_mode_on_loopback_and_hardened():
    text = COMPOSE.read_text(encoding="utf-8")
    assert 'PAINEL_BIND: "{{ panel_bind }}"' in text
    assert 'PAINEL_TRUST_PROXY: "1"' in text
    assert 'PAINEL_PROXY_HEADER: "X-Painel-Client-Cert"' in text
    assert "network_mode: host" in text
    assert "ports:" not in text
    assert "read_only: true" in text
    assert "cap_drop: [ALL]" in text
    assert "no-new-privileges:true" in text
    assert "mem_limit: 128m" in text


def test_ca_and_revocation_are_mounted_read_only_and_data_is_writable():
    text = COMPOSE.read_text(encoding="utf-8")
    assert '"{{ panel_root }}/certs:/certs:ro"' in text
    assert '"{{ panel_root }}/data:/data"' in text


def test_tokens_come_from_env_file_outside_the_repo():
    text = COMPOSE.read_text(encoding="utf-8")
    assert 'env_file: "{{ panel_root }}/etc/upstream.env"' in text
    assert "TK_" not in text and "token=" not in text.lower()


def test_container_is_not_root_and_copies_the_backend():
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")
    assert "USER panel" in dockerfile
    assert "--gid 10002" in dockerfile and "--uid 10002" in dockerfile
    assert '"-B", "/opt/panel/api.py"' in dockerfile
    assert '"-I"' not in dockerfile
    assert "COPY backend" in dockerfile
    # O modo proxy precisa de cryptography; o pin fica no Dockerfile, não no compose.
    assert 'pip install --no-cache-dir --only-binary=:all: "cryptography==50.0.2"' in dockerfile


def test_vps_deploy_no_longer_stages_the_panel():
    text = VPS_DEPLOY_SH.read_text(encoding="utf-8")
    assert "apps/panel/backend" not in text
    assert 'rm -rf "$out/srv/infra/host/panel"' in text
    vps = yaml.safe_load(VPS_YAML.read_text(encoding="utf-8"))
    assert "painel" not in vps


def test_role_installs_package_certs_and_caddy_tls():
    tasks = (ROLE / "tasks" / "main.yml").read_text(encoding="utf-8")
    assert "panel_src_dir" in tasks
    assert "panel_deploy_dir" in tasks
    assert "painel-ca.pem" in tasks
    assert "{src: server.pem" not in tasks
    assert "{src: server.key" not in tasks
    assert "no_log: true" in tasks


def test_deploy_folder_has_only_role_files():
    files = {path.name for path in (ROLE / "files").iterdir() if path.is_file()}
    assert files == {"Dockerfile", "prepare-deploy.sh", "dockerignore"}
    templates = {path.name for path in (ROLE / "templates").iterdir() if path.is_file()}
    assert templates == {"compose.yaml.j2"}
    for path in ROLE.rglob("*"):
        if path.is_file() and "files" not in path.parts and path.suffix in (".pem", ".key"):
            raise AssertionError(f"segredo no role: {path}")


def test_sources_stay_under_the_source_file_limit():
    for path in sorted(list(BACKEND.glob("*.py")) + list(TESTS.glob("*.py"))):
        assert len(path.read_text(encoding="utf-8").splitlines()) <= 600, path.name


def test_readme_documents_contract_and_nas_deploy():
    text = README.read_text(encoding="utf-8")
    for route in (
        "GET /api/status",
        "GET /api/alerts",
        "POST /api/enroll",
        "GET /api/enroll/<nonce>",
        "POST /api/enroll/<nonce>/approve",
    ):
        assert route in text, route
    assert "redemoinho deploy nas --tags panel" in text
    assert "admin.py approve" in text
    assert "revoked.txt" in text
    assert "X-Painel-Client-Cert" in text
    assert "\u2014" not in text and "–" not in text
    assert "painel.<dominio>" in NAS_DOC.read_text(encoding="utf-8")


def test_openapi_style_status_and_alert_fields_match_readme():
    text = README.read_text(encoding="utf-8")
    for field in ('"nas"', '"services"', '"updated_at"', '"title"', '"message"', '"level"', '"at"'):
        assert field in text, field
    assert not re.search(r"\bopenapi\b", text, re.I)
