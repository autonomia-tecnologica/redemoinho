"""Lint das portas internas (`internal_ports` do catálogo): só passam em loopback.

Rodar: python3 -m pytest ansible/files/trusted-device -q -p no:cacheprovider
"""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[5] / "tools" / "desktop" / "redemoinho-cli" / "deploy" / "desktop"))

import render  # noqa: E402
from catalog_fixtures import REAL_ENABLED, MINIMAL, REAL_CATALOG, write_catalog  # noqa: E402

INTERNAL = MINIMAL + """internal_ports:
  - name: proxy
    port: 2375
    reason: proxy de socket só leitura, só loopback.
"""


def make_infra(tmp_path: Path, ports_block: str, name: str = "demo") -> Path:
    infra = tmp_path / "services"
    stack = infra / name
    stack.mkdir(parents=True)
    (stack / "compose.yaml").write_text(textwrap.dedent(f"""
        services:
          proxy:
            image: tecnativa/docker-socket-proxy:v0.5.0
            ports:
              {ports_block}
        """), encoding="utf-8")
    return infra


def catalog_ports(tmp_path: Path, text: str = INTERNAL) -> tuple[set[int], set[int]]:
    catalog = render.load_catalog(write_catalog(tmp_path, text))
    return ({s["port"] for s in catalog["services"]},
            {p["port"] for p in catalog["internal_ports"]})


def test_internal_port_on_loopback_passes(tmp_path):
    ports, internal = catalog_ports(tmp_path)
    infra = make_infra(tmp_path, '- "127.0.0.1:2375:2375"')
    assert render.lint(ports, infra, internal) == []


def test_internal_port_on_loopback_long_syntax_passes(tmp_path):
    ports, internal = catalog_ports(tmp_path)
    infra = make_infra(tmp_path, '- target: 2375\n                published: 2375\n                host_ip: 127.0.0.1')
    assert render.lint(ports, infra, internal) == []


@pytest.mark.parametrize("bind", ['"0.0.0.0:2375:2375"', '"192.0.2.8:2375:2375"', '"2375:2375"', '"[::]:2375:2375"'])
def test_internal_port_not_on_loopback_is_refused(tmp_path, bind):
    ports, internal = catalog_ports(tmp_path)
    infra = make_infra(tmp_path, f"- {bind}")
    problems = render.lint(ports, infra, internal)
    assert len(problems) == 1
    assert "porta 2375 é interna" in problems[0]
    assert "só pode ser publicada em 127.0.0.1" in problems[0]


def test_internal_port_long_syntax_all_interfaces_is_refused(tmp_path):
    ports, internal = catalog_ports(tmp_path)
    infra = make_infra(tmp_path, '- target: 2375\n                published: 2375\n                host_ip: 0.0.0.0')
    problems = render.lint(ports, infra, internal)
    assert len(problems) == 1 and "porta 2375 é interna" in problems[0]


def test_undeclared_port_is_refused_even_on_loopback(tmp_path):
    ports, internal = catalog_ports(tmp_path)
    infra = make_infra(tmp_path, '- "127.0.0.1:7777:80"')
    problems = render.lint(ports, infra, internal)
    assert len(problems) == 1
    assert "porta 7777 sem entrada no catálogo" in problems[0]


def test_declared_internal_port_does_not_relax_other_ports(tmp_path):
    ports, internal = catalog_ports(tmp_path)
    infra = make_infra(tmp_path, '- "127.0.0.1:2375:2375"\n              - "0.0.0.0:7777:80"')
    problems = render.lint(ports, infra, internal)
    assert len(problems) == 1
    assert "porta 7777 sem entrada no catálogo" in problems[0]


def test_internal_port_not_declared_is_refused_without_argument(tmp_path):
    ports, _ = catalog_ports(tmp_path)
    infra = make_infra(tmp_path, '- "127.0.0.1:2375:2375"')
    problems = render.lint(ports, infra)
    assert len(problems) == 1 and "porta 2375 sem entrada no catálogo" in problems[0]


def test_cli_lint_passes_with_loopback_internal_port(tmp_path):
    infra = make_infra(tmp_path, '- "127.0.0.1:2375:2375"')
    code = render.main(["--lint", "--catalog", str(write_catalog(tmp_path, INTERNAL)), "--infra-dir", str(infra)])
    assert code == 0


def test_cli_lint_fails_with_public_internal_port(tmp_path):
    infra = make_infra(tmp_path, '- "0.0.0.0:2375:2375"')
    code = render.main(["--lint", "--catalog", str(write_catalog(tmp_path, INTERNAL)), "--infra-dir", str(infra)])
    assert code == 1


def test_internal_port_colliding_with_service_is_rejected(tmp_path):
    text = MINIMAL + "internal_ports:\n  - name: x\n    port: 8096\n    reason: colide.\n"
    with pytest.raises(render.CatalogError, match="já é de um serviço"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_internal_port_without_reason_is_rejected(tmp_path):
    text = MINIMAL + "internal_ports:\n  - name: x\n    port: 2375\n"
    with pytest.raises(render.CatalogError, match="exige `reason`"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_internal_port_duplicate_is_rejected(tmp_path):
    text = MINIMAL + ("internal_ports:\n  - name: x\n    port: 2375\n    reason: a\n"
                      "  - name: y\n    port: 2375\n    reason: b\n")
    with pytest.raises(render.CatalogError, match="repetida"):
        render.load_catalog(write_catalog(tmp_path, text))


def test_real_catalog_declares_only_docker_socket_proxy_as_internal():
    catalog = render.load_catalog(REAL_CATALOG, enabled=REAL_ENABLED)
    assert [(p["name"], p["port"]) for p in catalog["internal_ports"]] == [("docker-socket-proxy", 2375)]
    assert catalog["internal_ports"][0]["reason"].strip()


def test_real_catalog_without_section_still_loads(tmp_path):
    catalog = render.load_catalog(write_catalog(tmp_path, MINIMAL))
    assert catalog["internal_ports"] == []
