"""Testes do HTML gerado: conteúdo, escape, ordem e ausência de JavaScript."""

from __future__ import annotations

from conftest import write_inputs
from netmap.load import load_network
from netmap.render import render_page


def page(tmp_path, **texts):
    return render_page(load_network(*write_inputs(tmp_path, **texts)))


def test_lists_nodes_services_and_ports(tmp_path):
    text = page(tmp_path)
    for fragment in (
        "<h2>desktop</h2>",
        "<h2>nas</h2>",
        "<h2>gateway</h2>",
        "streaming.example.test",
        "opencode.example.test",
        "apps.example.test",
        "<td><span class=\"port\">8096</span></td>",
        "<td><span class=\"port\">49374</span></td>",
        "<td><span class=\"port\">22000</span></td>",
        "Authelia (forward_auth) <code>192.0.2.10:9091</code>",
        "5 serviços",
    ):
        assert fragment in text


def test_page_has_no_javascript(tmp_path):
    text = page(tmp_path)
    assert "<script" not in text
    assert "onclick" not in text
    assert "javascript:" not in text


def test_routed_services_get_a_link_and_local_does_not(tmp_path):
    text = page(tmp_path)
    assert text.count('href="https://') == 3  # streaming, opencode e apps da VPS
    assert "loopback do nó" in text


def test_admin_gate_and_local_badges(tmp_path):
    text = page(tmp_path)
    assert "gate de IP admin" in text
    assert "local, sem rota" in text
    assert "sem login" not in text  # nenhum serviço da fixture usa login none


def test_api_is_address_text_not_link(tmp_path):
    text = page(tmp_path)
    assert '<span class="address">painel.example.test:8710</span>' in text
    assert "TLS direto na tailnet" in text


def test_notes_are_escaped(tmp_path):
    catalog = write_inputs(tmp_path)[0]
    text = catalog.read_text(encoding="utf-8").replace(
        "protocolo do Syncthing.", "atenção <b>script</b> & cia."
    )
    page_text = page(tmp_path, catalog=text)
    assert "atenção &lt;b&gt;script&lt;/b&gt; &amp; cia." in page_text
    assert "<b>script</b>" not in page_text


def test_render_is_deterministic(tmp_path):
    assert page(tmp_path) == page(tmp_path)


def test_gateway_section_is_last(tmp_path):
    text = page(tmp_path)
    assert text.index("<h2>desktop</h2>") < text.index("<h2>nas</h2>") < text.index("<h2>gateway</h2>")
