#!/usr/bin/env python3
"""Reference oracle for the isometric network dashboard.

Projects a fixture topology with the exact dimetric 2:1 matrix from
`docs/network/isometric.md`, derives the state of each node with the same
precedence the Redemoinho API must implement, and renders one static HTML file with
inline SVG and click-through detail panels. There is no JavaScript and no
network access: the page is a deterministic artifact used by the tests.

The fixture is not the real topology. Positions, ids and values are synthetic
and live only here; the product reads the Redemoinho API.
"""

from __future__ import annotations

import html
import json
from pathlib import Path

from iso_model import (
    GLYPHS,
    MIN_HIT,
    PAD,
    PROVIDER_Z,
    SHAPES,
    STALE_HARD_S,
    STATES,
    SOLID_STATES,
    STATE_LABELS,
    TW,
    Edge,
    Network,
    Node,
    Projection,
    Reading,
    derive_edge,
    fmt_age,
    observe,
)

# Reexportado para o teste conferir a precedência contra o enum da tela.
__all__ = ["STALE_HARD_S", "STATES"]

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
TOKENS = ROOT / "brand" / "tokens.json"
OUTPUT = HERE / "out" / "isometric.html"


def load_palette() -> dict[str, str]:
    tokens = json.loads(TOKENS.read_text(encoding="utf-8"))
    dark = tokens["theme"]["dark"]
    return {
        "bg": dark["bg"],
        "surface": dark["surface"],
        "text": dark["text"],
        "muted": dark["muted"],
        "line": dark["line"],
        "accent": dark["accent"],
        "ok": dark["ok"],
        "warn": dark["warn"],
        "bad": dark["bad"],
        "deep": tokens["palette"]["navy-deep"],
        "navy700": tokens["ramps"]["navy"]["700"],
        "navy800": tokens["ramps"]["navy"]["800"],
    }


def mix(color: str, other: str, amount: float) -> str:
    first = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    second = [int(other[i:i + 2], 16) for i in (1, 3, 5)]
    merged = [round(a * (1 - amount) + b * amount) for a, b in zip(first, second)]
    return "#" + "".join(f"{value:02x}" for value in merged)


def state_fill(state: str, palette: dict[str, str]) -> str | None:
    return palette[state] if state in SOLID_STATES else None


def state_stroke(state: str, palette: dict[str, str]) -> str:
    return palette[state] if state in SOLID_STATES else palette["muted"]


def state_dash(state: str) -> str | None:
    return {"unknown": "6 4", "maintenance": "2 4"}.get(state)


def shape_spec(shape: str) -> tuple[float, float, float]:
    return SHAPES.get(shape, SHAPES["generic"])


def body_z(node: Node) -> float:
    """Providers float on a mast; everything else sits on its declared base."""
    return node.z + (PROVIDER_Z if node.shape == "provider" else 0.0)


def box_polygons(node: Node, projection: Projection) -> dict[str, list[tuple[float, float]]]:
    """Three visible faces of an axis-aligned box, projected."""
    width, depth, height = shape_spec(node.shape)
    x, y, z = node.x, node.y, body_z(node)
    top = [(x, y, z + height), (x + width, y, z + height),
           (x + width, y + depth, z + height), (x, y + depth, z + height)]
    west = [(x, y, z), (x, y + depth, z), (x, y + depth, z + height), (x, y, z + height)]
    north = [(x, y, z), (x + width, y, z), (x + width, y, z + height), (x, y, z + height)]
    return {
        "top": [projection.project(*point) for point in top],
        "west": [projection.project(*point) for point in west],
        "north": [projection.project(*point) for point in north],
    }


def base_center(node: Node) -> tuple[float, float, float]:
    width, depth, _ = shape_spec(node.shape)
    return node.x + width / 2.0, node.y + depth / 2.0, node.z


def top_center(node: Node) -> tuple[float, float, float]:
    width, depth, height = shape_spec(node.shape)
    return node.x + width / 2.0, node.y + depth / 2.0, body_z(node) + height


def depth_key(node: Node) -> float:
    cx, cy, _ = base_center(node)
    return cx + cy


def draw_order(network: Network) -> list[Node]:
    """Far first (larger X+Y), near last; stable tie-break by X, Z and id."""
    return sorted(network.nodes, key=lambda n: (-depth_key(n), n.x, n.z, n.id))


def hit_box(node: Node, projection: Projection) -> tuple[float, float, float, float]:
    """Screen-space box for touch, enlarged to the 48-unit minimum."""
    points = [point for face in box_polygons(node, projection).values() for point in face]
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
    if right - left < MIN_HIT:
        grow = (MIN_HIT - (right - left)) / 2.0
        left, right = left - grow, right + grow
    if bottom - top < MIN_HIT:
        grow = (MIN_HIT - (bottom - top)) / 2.0
        top, bottom = top - grow, bottom + grow
    return left, top, right, bottom


def hit_test(network: Network, projection: Projection, point: tuple[float, float]) -> str | None:
    """Topmost node under the point: near nodes win, as in the painter's order."""
    for node in reversed(draw_order(network)):
        left, top, right, bottom = hit_box(node, projection)
        if left <= point[0] <= right and top <= point[1] <= bottom:
            return node.id
    return None


def fit(network: Network) -> tuple[Projection, float, float]:
    """Translate the origin so the whole drawing fits with padding."""
    provisional = Projection(tile_w=TW, zoom=1.0, ox=0.0, oy=0.0)
    xs: list[float] = []
    ys: list[float] = []
    for node in network.nodes:
        for face in box_polygons(node, provisional).values():
            xs.extend(point[0] for point in face)
            ys.extend(point[1] for point in face)
    ox = PAD - min(xs)
    oy = PAD - min(ys)
    width = max(xs) - min(xs) + 2 * PAD
    height = max(ys) - min(ys) + 2 * PAD
    return Projection(ox=ox, oy=oy, tile_w=TW, zoom=1.0), width, height


def _fmt(value: float) -> str:
    return f"{value:.2f}"


def _polygon(points: list[tuple[float, float]], **attrs: str) -> str:
    coords = " ".join(f"{_fmt(x)},{_fmt(y)}" for x, y in points)
    extra = " ".join(f'{key.replace("_", "-")}="{value}"' for key, value in attrs.items())
    return f'<polygon points="{coords}" {extra}/>'


def _node_svg(node: Node, projection: Projection, palette: dict[str, str]) -> str:
    fill = state_fill(node.state, palette)
    stroke = state_stroke(node.state, palette)
    dash = state_dash(node.state)
    if fill is None:
        top_fill, west_fill, north_fill = palette["navy800"], palette["surface"], palette["navy700"]
    else:
        top_fill = fill
        west_fill = mix(fill, palette["deep"], 0.35)
        north_fill = mix(fill, palette["deep"], 0.5)
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    faces = box_polygons(node, projection)
    parts = [
        _polygon(faces["top"], fill=top_fill, stroke=stroke, stroke_width="1.5", **({"stroke_dasharray": dash} if dash else {})),
        _polygon(faces["west"], fill=west_fill, stroke=stroke, stroke_width="1.5"),
        _polygon(faces["north"], fill=north_fill, stroke=stroke, stroke_width="1.5"),
    ]
    if node.shape == "provider":
        mast = _mast(node, projection, palette)
        parts.insert(0, mast)
    left, top, right, bottom = hit_box(node, projection)
    parts.append(
        f'<rect x="{_fmt(left)}" y="{_fmt(top)}" width="{_fmt(right - left)}" '
        f'height="{_fmt(bottom - top)}" fill="transparent" pointer-events="all"/>'
    )
    anchor_x, anchor_y = projection.project(*top_center(node))
    parts.append(_badge(node, anchor_x, anchor_y - 18, palette))
    base_x, base_y = projection.project(*base_center(node))
    parts.append(
        f'<text class="label" x="{_fmt(base_x)}" y="{_fmt(base_y + 22)}" '
        f'text-anchor="middle">{html.escape(node.label)}</text>'
    )
    return (
        f'<a class="node state-{node.state}" data-node="{html.escape(node.id)}" '
        f'href="#detail-{html.escape(node.id)}" aria-label="{html.escape(node.label)}">'
        + "".join(parts)
        + "</a>"
    )


def _mast(node: Node, projection: Projection, palette: dict[str, str]) -> str:
    width, depth, _ = shape_spec(node.shape)
    cx = node.x + width / 2.0
    cy = node.y + depth / 2.0
    top = projection.project(cx, cy, PROVIDER_Z)
    bottom = projection.project(cx, cy, 0.0)
    return (
        f'<line x1="{_fmt(top[0])}" y1="{_fmt(top[1])}" x2="{_fmt(bottom[0])}" '
        f'y2="{_fmt(bottom[1])}" stroke="{palette["muted"]}" stroke-width="3"/>'
    )


def _badge(node: Node, x: float, y: float, palette: dict[str, str]) -> str:
    fill = state_fill(node.state, palette)
    stroke = state_stroke(node.state, palette)
    dash = state_dash(node.state)
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    fill_attr = fill if fill else "none"
    text = palette["deep"] if fill else palette["muted"]
    return (
        f'<circle cx="{_fmt(x)}" cy="{_fmt(y)}" r="11" fill="{fill_attr}" '
        f'stroke="{stroke}" stroke-width="2"{dash_attr}/>'
        f'<text class="glyph" x="{_fmt(x)}" y="{_fmt(y + 4)}" text-anchor="middle" '
        f'fill="{text}">{GLYPHS[node.state]}</text>'
    )


def _edge_svg(edge: Edge, network: Network, projection: Projection,
              palette: dict[str, str]) -> str:
    by_id = {node.id: node for node in network.nodes}
    source = by_id[edge.source]
    target = by_id[edge.target]
    ax, ay, _ = base_center(source)
    bx, by, _ = base_center(target)
    corner = (bx, ay, 0.02)
    start = projection.project(ax, ay, 0.02)
    middle = projection.project(*corner)
    end = projection.project(bx, by, 0.02)
    stroke = state_stroke(edge.state, palette)
    dash = state_dash(edge.state)
    width = 3 if edge.state == "bad" else 2
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    label = ""
    if edge.label:
        label = (
            f'<text class="edge-label" x="{_fmt(middle[0])}" y="{_fmt(middle[1] - 6)}" '
            f'text-anchor="middle">{html.escape(edge.label)}</text>'
        )
    return (
        f'<g class="edge state-{edge.state}" data-edge="{html.escape(edge.id)}">'
        f'<polyline points="{_fmt(start[0])},{_fmt(start[1])} {_fmt(middle[0])},'
        f'{_fmt(middle[1])} {_fmt(end[0])},{_fmt(end[1])}" fill="none" '
        f'stroke="{stroke}" stroke-width="{width}" stroke-linecap="round" '
        f'stroke-linejoin="round"{dash_attr}/>{label}</g>'
    )


def _metric(value: float | None, suffix: str) -> str:
    return "desconhecido" if value is None else f"{value:g}{suffix}"


def _detail_section(node: Node, network: Network) -> str:
    neighbors = []
    for edge in network.edges:
        if node.id not in (edge.source, edge.target):
            continue
        other = edge.target if edge.source == node.id else edge.source
        neighbors.append(
            f'<li>{html.escape(other)} \u2014 {STATE_LABELS[edge.state]} '
            f'({html.escape(edge.layer)}/{html.escape(edge.transport)})</li>'
        )
    if node.services:
        services = f'{node.services["up"]} de {node.services["expected"]} no ar'
    else:
        services = "desconhecido"
    if node.metrics:
        metrics = ", ".join(f"{key} {value:g}" for key, value in sorted(node.metrics.items()))
    else:
        metrics = "desconhecido"
    actions = ", ".join(node.capabilities) if node.capabilities else "somente leitura"
    read = node.reading
    rows = [
        ("Fam\u00edlia", node.shape),
        ("Estado", f"{STATE_LABELS[node.state]} \u2014 {node.reason}"),
        ("Esperado", node.expected),
        ("Origem da leitura", node.source),
        ("Fornecedor", node.vendor or "desconhecido"),
        ("Endere\u00e7o", node.address or "n\u00e3o exposto"),
        ("\u00daltima leitura", "nunca" if read.age_s is None else f"h\u00e1 {fmt_age(read.age_s)}"),
        ("Lat\u00eancia", _metric(read.latency_ms, " ms")),
        ("Perda", _metric(read.loss_pct, "%")),
        ("Servi\u00e7os", services),
        ("M\u00e9tricas", metrics),
        ("Liga\u00e7\u00f5es", ""),
        ("A\u00e7\u00f5es", actions),
    ]
    body = []
    for term, value in rows:
        if term == "Liga\u00e7\u00f5es":
            body.append(f"<dt>{term}</dt><dd><ul class=\"neighbors\">{''.join(neighbors) or '<li>nenhuma</li>'}</ul></dd>")
        else:
            body.append(f"<dt>{term}</dt><dd>{html.escape(str(value))}</dd>")
    return (
        f'<section class="detail state-{node.state}" id="detail-{html.escape(node.id)}">'
        f'<h2>{html.escape(node.label)}</h2>'
        f'<p class="chip state-{node.state}"><span class="glyph">{GLYPHS[node.state]}</span> '
        f'{STATE_LABELS[node.state]}</p>'
        f'<dl>{"".join(body)}</dl>'
        "</section>"
    )


def render_svg(network: Network, projection: Projection, palette: dict[str, str],
               width: float, height: float) -> str:
    edges = "".join(
        _edge_svg(edge, network, projection, palette)
        for edge in sorted(network.edges, key=lambda e: e.id)
    )
    nodes = "".join(_node_svg(node, projection, palette) for node in draw_order(network))
    return (
        f'<svg viewBox="0 0 {_fmt(width)} {_fmt(height)}" role="img" '
        f'aria-label="Mapa isom\u00e9trico da rede" class="map">'
        f'<rect width="{_fmt(width)}" height="{_fmt(height)}" fill="{palette["bg"]}"/>'
        f'<g id="edges">{edges}</g><g id="nodes">{nodes}</g></svg>'
    )


def render_page(network: Network, palette: dict[str, str] | None = None) -> str:
    palette = palette or load_palette()
    projection, width, height = fit(network)
    svg = render_svg(network, projection, palette, width, height)
    details = "".join(_detail_section(node, network) for node in network.nodes)
    return f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mapa isom\u00e9trico (prot\u00f3tipo)</title>
<style>
:root {{ color-scheme: dark; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: {palette["bg"]}; color: {palette["text"]};
  font-family: "Noto Sans", system-ui, sans-serif; }}
.wrap {{ max-width: 1180px; margin: 0 auto; padding: 24px; }}
header {{ margin-bottom: 16px; }}
h1 {{ margin: 0 0 4px; font-size: 22px; }}
.lede {{ margin: 0; color: {palette["muted"]}; font-size: 14px; }}
.layout {{ display: grid; grid-template-columns: minmax(0, 1fr) 340px; gap: 24px; }}
.map {{ width: 100%; height: auto; border: 1px solid {palette["line"]};
  background: {palette["bg"]}; }}
.label {{ fill: {palette["text"]}; font-size: 13px; font-weight: 600;
  paint-order: stroke; stroke: {palette["bg"]}; stroke-width: 4px; }}
.edge-label {{ fill: {palette["muted"]}; font-size: 11px; }}
.glyph {{ font-size: 13px; font-weight: 700; }}
.detail {{ display: none; border: 1px solid {palette["line"]};
  background: {palette["surface"]}; padding: 16px; margin-bottom: 16px; }}
.detail:target {{ display: block; }}
body:has(.detail:target) #no-selection {{ display: none; }}
#no-selection {{ border: 1px dashed {palette["line"]}; padding: 16px;
  color: {palette["muted"]}; }}
h2 {{ margin: 0 0 8px; font-size: 18px; }}
.chip {{ display: inline-block; margin: 0 0 12px; padding: 2px 10px;
  border: 2px solid {palette["muted"]}; border-radius: 999px; font-size: 13px; }}
.chip.state-ok {{ border-color: {palette["ok"]}; color: {palette["ok"]}; }}
.chip.state-warn {{ border-color: {palette["warn"]}; color: {palette["warn"]}; }}
.chip.state-bad {{ border-color: {palette["bad"]}; color: {palette["bad"]}; }}
dl {{ margin: 0; display: grid; grid-template-columns: 120px 1fr; gap: 6px 12px; }}
dt {{ color: {palette["muted"]}; font-size: 12px; }}
dd {{ margin: 0; font-size: 13px; }}
.neighbors {{ margin: 0; padding-left: 16px; }}
@media (max-width: 760px) {{ .layout {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
<main class="wrap">
<header>
  <h1>Mapa isom\u00e9trico da rede</h1>
  <p class="lede">Protótipo isolado: proje\u00e7\u00e3o dim\u00e9trica 2:1 vista do noroeste, arestas
  atr\u00e1s dos n\u00f3s e detalhe ao tocar. Sem JavaScript; os dados s\u00e3o de fixture.</p>
</header>
<div class="layout">
  <div>{svg}</div>
  <aside>
    <p id="no-selection">Toque um n\u00f3 para ver estado, leitura, liga\u00e7\u00f5es e a\u00e7\u00f5es.</p>
    {details}
  </aside>
</div>
</main>
</body>
</html>
"""


def fixture() -> Network:
    """Synthetic topology that exercises every state and edge color."""
    def node(nid: str, label: str, kind: str, x: float, y: float, expected: str,
             reading: Reading, **kwargs) -> Node:
        state, reason = observe(expected, reading)
        return Node(id=nid, label=label, shape=kind, x=x, y=y, z=0.0,
                    expected=expected, reading=reading, state=state,
                    reason=reason, **kwargs)

    nodes = (
        node("provider", "PROVEDORA", "provider", 0.0, 0.0, "up",
             Reading(age_s=30.0), source="icmp"),
        node("modem", "Modem", "modem", -1.6, 0.0, "up",
             Reading(reachable=True, latency_ms=5.0, loss_pct=0.0, age_s=30.0),
             source="icmp", vendor="operadora"),
        node("router", "Roteador", "router", -3.0, 0.0, "up",
             Reading(reachable=True, latency_ms=3.0, loss_pct=0.0, age_s=30.0),
             source="icmp"),
        node("desktop", "Desktop", "desktop", -4.4, 0.0, "up",
             Reading(reachable=True, latency_ms=240.0, loss_pct=0.0, age_s=50.0),
             source="beszel", metrics={"cpu_pct": 18.0, "mem_pct": 52.0}),
        node("nas", "NAS", "nas", -5.8, 0.0, "up",
             Reading(reachable=True, latency_ms=1.2, loss_pct=0.0, services_up=4,
                     services_expected=4, age_s=40.0),
             source="beszel", metrics={"cpu_pct": 12.0, "mem_pct": 40.0, "disk_pct": 61.0},
             services={"up": 4, "expected": 4}, capabilities=("open_portal", "show_alerts")),
        node("vps", "VPS", "vps", -3.0, -2.8, "up",
             Reading(reachable=True, latency_ms=35.0, services_up=0, services_expected=2,
                     age_s=70.0),
             source="beszel", metrics={"cpu_pct": 6.0}, services={"up": 0, "expected": 2}),
        node("deco-sala", "Deco sala", "router", -4.4, -1.8, "up",
             Reading(age_s=None), source="none"),
        node("deco-quarto", "Deco quarto", "router", -4.4, 1.8, "up",
             Reading(age_s=None), source="none"),
        node("phone", "Celular", "phone", -5.6, -1.8, "up",
             Reading(reachable=True, latency_ms=20.0, age_s=80.0), source="icmp"),
        node("kvm", "KVM", "kvm", -5.8, 1.8, "off",
             Reading(reachable=False, age_s=3600.0), source="none"),
        node("printer", "Impressora", "printer", -5.8, -3.2, "maintenance",
             Reading(reachable=False, age_s=600.0), source="none"),
    )
    by_id = {item.id: item for item in nodes}
    edges = []
    for source, target, layer, transport, label in (
        ("provider", "modem", "wan", "ethernet", "WAN"),
        ("modem", "router", "physical", "ethernet", None),
        ("router", "desktop", "physical", "ethernet", None),
        ("router", "nas", "physical", "ethernet", None),
        ("router", "vps", "overlay", "tunnel", "tailnet"),
        ("router", "deco-sala", "physical", "ethernet", None),
        ("router", "deco-quarto", "physical", "ethernet", None),
        ("deco-sala", "phone", "lan", "wifi", "Wi-Fi"),
        ("router", "kvm", "physical", "ethernet", None),
        ("router", "printer", "physical", "usb", None),
    ):
        state = derive_edge(by_id[source], by_id[target])
        edges.append(Edge(id=f"{source}-{target}", source=source, target=target,
                          layer=layer, transport=transport, label=label, state=state))
    return Network(nodes=nodes, edges=tuple(edges))


def main() -> int:
    page = render_page(fixture())
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(page, encoding="utf-8")
    print(OUTPUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
