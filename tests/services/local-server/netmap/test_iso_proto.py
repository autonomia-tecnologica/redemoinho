"""Headless checks for the isometric prototype: projection, order, color and click."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[4]
PROTO = REPO / "services" / "local-server" / "netmap" / "proto"
if str(PROTO) not in sys.path:
    sys.path.insert(0, str(PROTO))

import iso_proto as iso  # noqa: E402


def network() -> iso.Network:
    return iso.fixture()


def page() -> str:
    return iso.render_page(network())


def test_projection_is_exact_dimetric_2_to_1():
    projection = iso.Projection(ox=100.0, oy=500.0, tile_w=120.0, zoom=1.0)
    assert projection.project(0, 0, 0) == (100.0, 500.0)
    assert projection.project(1, 0, 0) == (160.0, 470.0)   # east: right and up
    assert projection.project(0, 1, 0) == (40.0, 470.0)    # south: left and up
    assert projection.project(0, 0, 1) == (100.0, 440.0)   # up: straight up
    assert projection.th == 60.0
    assert projection.zh == 60.0


def test_ground_inverse_round_trips():
    projection = iso.Projection(ox=37.0, oy=611.0, tile_w=96.0, zoom=1.5)
    for x, y in ((0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (-3.5, 2.25), (4.0, -1.5)):
        sx, sy = projection.project(x, y, 0.0)
        assert projection.unproject_ground(sx, sy) == pytest.approx((x, y))


def test_zoom_scales_the_matrix_linearly():
    base = iso.Projection(ox=0.0, oy=0.0, tile_w=120.0, zoom=1.0)
    zoomed = iso.Projection(ox=0.0, oy=0.0, tile_w=120.0, zoom=2.0)
    for x, y, z in ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)):
        assert zoomed.project(x, y, z) == pytest.approx(
            tuple(value * 2.0 for value in base.project(x, y, z))
        )


def test_painter_order_is_far_to_near():
    order = [node.id for node in iso.draw_order(network())]
    assert order[0] == "provider"      # largest X + Y, drawn first
    assert order[-1] == "printer"      # smallest X + Y, drawn last
    depths = [iso.depth_key(node) for node in iso.draw_order(network())]
    assert depths == sorted(depths, reverse=True)


def test_edges_are_drawn_before_nodes_and_nodes_far_to_near():
    text = page()
    assert text.index('<g id="edges">') < text.index('<g id="nodes">')
    assert text.index('data-node="provider"') < text.index('data-node="printer"')


def test_state_color_comes_from_the_brand_tokens():
    palette = iso.load_palette()
    for state in ("ok", "warn", "bad"):
        assert iso.state_fill(state, palette) == palette[state]
    for state in ("unknown", "off", "maintenance"):
        assert iso.state_fill(state, palette) is None
        assert iso.state_stroke(state, palette) == palette["muted"]
    assert iso.state_dash("unknown") == "6 4"
    assert iso.state_dash("maintenance") == "2 4"
    assert iso.state_dash("ok") is None


def test_every_state_appears_and_has_a_glyph():
    text = page()
    for state in iso.STATES:
        assert f"state-{state}" in text
        assert iso.GLYPHS[state]


def test_each_node_is_clickable_and_has_a_detail_api():
    net = network()
    text = page()
    for node in net.nodes:
        assert f'href="#detail-{node.id}"' in text
        assert f'id="detail-{node.id}"' in text
    assert "desconhecido" in text   # missing vendor is shown, not zeroed


def test_hit_test_returns_the_node_under_the_point():
    net = network()
    projection, _, _ = iso.fit(net)
    for wanted in ("provider", "nas", "printer"):
        node = next(item for item in net.nodes if item.id == wanted)
        point = projection.project(*iso.top_center(node))
        assert iso.hit_test(net, projection, point) == wanted
    assert iso.hit_test(net, projection, (0.0, 0.0)) is None


def test_page_has_no_javascript_and_no_external_reference():
    text = page()
    assert "<script" not in text
    assert "javascript:" not in text
    assert 'href="http' not in text
    assert "src=" not in text


def test_render_is_deterministic():
    assert page() == page()


def test_state_machine_precedence():
    cases = [
        (("up", iso.Reading(age_s=None)), "unknown"),
        (("up", iso.Reading(age_s=iso.STALE_HARD_S + 1)), "unknown"),
        (("up", iso.Reading(reachable=False, age_s=10)), "bad"),
        (("up", iso.Reading(reachable=False, age_s=400)), "warn"),
        (("up", iso.Reading(reachable=True, age_s=400)), "warn"),
        (("up", iso.Reading(reachable=True, latency_ms=5, age_s=10)), "ok"),
        (("up", iso.Reading(reachable=True, latency_ms=5, age_s=10,
                            services_up=1, services_expected=2)), "warn"),
        (("up", iso.Reading(reachable=True, age_s=10, services_up=0,
                            services_expected=2)), "bad"),
        (("up", iso.Reading(reachable=True, latency_ms=5, age_s=10,
                            critical_alert=True)), "bad"),
        (("up", iso.Reading(reachable=True, latency_ms=5, age_s=10,
                            warning_alert=True)), "warn"),
        (("off", iso.Reading(reachable=False, age_s=5)), "off"),
        (("off", iso.Reading(reachable=True, age_s=5)), "warn"),
        (("maintenance", iso.Reading(age_s=None)), "maintenance"),
    ]
    for (expected, reading), wanted in cases:
        assert iso.observe(expected, reading)[0] == wanted


def test_edge_state_is_derived_from_the_endpoints():
    by_id = {node.id: node for node in network().nodes}
    assert iso.derive_edge(by_id["modem"], by_id["router"]) == "ok"
    assert iso.derive_edge(by_id["router"], by_id["desktop"]) == "warn"
    assert iso.derive_edge(by_id["router"], by_id["vps"]) == "bad"
    assert iso.derive_edge(by_id["provider"], by_id["modem"]) == "unknown"
    assert iso.derive_edge(by_id["router"], by_id["kvm"]) == "off"


def test_fixture_covers_provider_and_all_states():
    net = network()
    ids = {node.id for node in net.nodes}
    assert "provider" in ids
    assert {node.state for node in net.nodes} == set(iso.STATES)
    assert re.search(r"PROVEDORA", page())


def test_fixture_uses_the_contract_vocabulary():
    """Shapes, layers and transports are closed enums, not free text."""
    layers = {"physical", "wan", "lan", "overlay", "service", "identity"}
    transports = {"ethernet", "wifi", "usb", "power", "hdmi", "tunnel", "loopback",
                  "internal", "unknown"}
    for node in network().nodes:
        assert node.shape in iso.SHAPES
    for edge in network().edges:
        assert edge.layer in layers
        assert edge.transport in transports


def test_unknown_shape_falls_back_to_generic_box():
    assert iso.shape_spec("nonexistent") == iso.SHAPES["generic"]


def test_shape_enum_matches_the_document():
    """docs/network/isometric.md lists exactly these families."""
    documented = {
        "provider", "modem", "router", "switch", "nas", "desktop", "vps", "kvm",
        "phone", "tv", "printer", "ups", "generic",
    }
    assert set(iso.SHAPES) == documented
