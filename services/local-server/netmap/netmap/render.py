"""Renderização do mapa em HTML estático, sem JavaScript e sem estado em tempo real."""

from __future__ import annotations

import html

from .model import SOURCE_CATALOG, SOURCE_VPS_API, SOURCE_VPS_APP, NetworkMap, Node, Service

EXPOSURE_LABELS = {"admin": "admin", "guest": "guest", "local": "local", "internal": "interno"}
LOGIN_LABELS = {
    "authelia": "Authelia",
    "oidc": "OIDC",
    "app": "login no app",
    "none": "sem login",
}

STYLE = """
:root {
  color-scheme: dark;
  --bg: #08161f; --surface: #102a3a; --surface-soft: #0d2331;
  --text: #e6f3fa; --muted: #94aebf; --line: #274b60;
  --accent: #8fd0f0; --navy: #10304b; --ok: #4ade80;
}
*, *::before, *::after { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--text);
  font-family: "Hack Nerd Font Mono", "Noto Sans Mono", monospace;
  font-size: 16px; line-height: 1.45;
}
.wrap { max-width: 1080px; margin: 0 auto; padding: 32px 20px 56px; }
header { border-bottom: 1px solid var(--line); padding-bottom: 20px; }
h1 { margin: 0 0 8px; font-size: 28px; font-weight: 600; letter-spacing: 0.02em; }
.lede { margin: 0; max-width: 70ch; color: var(--muted); }
.facts { display: flex; flex-wrap: wrap; gap: 8px 24px; margin: 18px 0 0; padding: 0; list-style: none; }
.facts li { color: var(--muted); font-size: 14px; }
.facts strong, .facts code { color: var(--text); font-weight: 500; }
nav { margin: 20px 0 8px; display: flex; flex-wrap: wrap; gap: 8px; }
nav a {
  color: var(--text); text-decoration: none; font-size: 14px;
  border: 1px solid var(--line); border-radius: 999px; padding: 3px 12px;
}
nav a:hover { border-color: var(--accent); }
nav a:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }
.node { margin-top: 36px; }
.node h2 { margin: 0; font-size: 22px; font-weight: 600; }
.meta { margin: 4px 0 14px; color: var(--muted); font-size: 14px; }
.meta code { color: var(--text); }
.role {
  display: inline-block; background: var(--navy); color: var(--accent);
  border-radius: 6px; padding: 0 8px; margin-right: 8px; font-size: 12px;
  text-transform: uppercase; letter-spacing: 0.08em;
}
.table-scroll { overflow-x: auto; }
table { width: 100%; min-width: 680px; border-collapse: collapse; }
th {
  text-align: left; padding: 8px; border-bottom: 1px solid var(--line);
  color: var(--muted); font-size: 12px; font-weight: 500;
  text-transform: uppercase; letter-spacing: 0.07em;
}
td { padding: 12px 8px; border-bottom: 1px solid var(--line); vertical-align: top; }
.service strong { display: block; font-weight: 600; }
.slug { color: var(--muted); font-size: 13px; }
a.address, .address { color: var(--accent); text-decoration: none; word-break: break-all; }
a.address:hover { text-decoration: underline; }
.port { color: var(--text); }
.badges { display: flex; flex-wrap: wrap; gap: 4px; }
.badge {
  display: inline-block; border: 1px solid var(--line); border-radius: 999px;
  padding: 0 8px; color: var(--muted); font-size: 12px; white-space: nowrap;
}
.badge.admin { border-color: var(--accent); color: var(--accent); }
.badge.local { border-color: var(--line); }
.desc { margin: 0; }
details { margin-top: 6px; }
summary { cursor: pointer; color: var(--muted); font-size: 13px; }
details p { margin: 6px 0 0; color: var(--muted); font-size: 14px; max-width: 80ch; }
footer {
  margin-top: 48px; padding-top: 16px; border-top: 1px solid var(--line);
  color: var(--muted); font-size: 13px;
}
footer code { color: var(--text); }
""".strip()


def _e(value: object) -> str:
    return html.escape(str(value), quote=True)


def _fqdn(domain: str, host: str) -> str:
    return f"{host}.{domain}"


def _badge(text: str, kind: str = "") -> str:
    css = f"badge {kind}".strip()
    return f'<span class="{css}">{_e(text)}</span>'


def _access(svc: Service) -> str:
    if svc.source == SOURCE_VPS_APP:
        return _badge("app da VPS")
    if svc.source == SOURCE_VPS_API:
        return _badge("TLS direto na tailnet")
    if svc.exposure in ("local", "internal"):
        return _badge(f"{EXPOSURE_LABELS[svc.exposure]}, sem rota")
    badges = [_badge(EXPOSURE_LABELS.get(svc.exposure or "", svc.exposure or ""), svc.exposure or "")]
    if svc.login:
        badges.append(_badge(LOGIN_LABELS.get(svc.login, svc.login)))
    if svc.gate:
        badges.append(_badge("gate de IP admin"))
    return '<div class="badges">' + "".join(badges) + "</div>"


def _address(svc: Service, domain: str) -> str:
    if svc.source == SOURCE_CATALOG and svc.exposure in ("local", "internal"):
        return '<span class="address">loopback do nó</span>'
    if svc.host is None:
        return ""
    fqdn = _fqdn(domain, svc.host)
    if svc.source == SOURCE_VPS_API:
        return f'<span class="address">{_e(fqdn)}:{svc.port}</span>'
    return f'<a class="address" href="https://{_e(fqdn)}/">{_e(fqdn)}</a>'


def _service_row(svc: Service, domain: str) -> str:
    note = (
        f'<details><summary>nota</summary><p>{_e(svc.note)}</p></details>'
        if svc.note
        else ""
    )
    description = f'<p class="desc">{_e(svc.description)}</p>' if svc.description else ""
    return (
        "<tr>"
        f'<td class="service"><strong>{_e(svc.label)}</strong>'
        f'<span class="slug">{_e(svc.name)}</span></td>'
        f'<td>{_address(svc, domain)}</td>'
        f'<td><span class="port">{svc.port}</span></td>'
        f'<td>{_access(svc)}</td>'
        f'<td>{description}{note}</td>'
        "</tr>"
    )


def _node_meta(node: Node) -> str:
    parts = [f'<span class="role">{_e(node.role_label)}</span>', f"<code>{_e(node.address)}</code>"]
    if node.tag:
        parts.append(_e(node.tag))
    if node.groups:
        parts.append("grupos: " + ", ".join(_e(group) for group in node.groups))
    return '<p class="meta">' + " · ".join(parts) + "</p>"


def _node_section(node: Node, domain: str) -> str:
    rows = "\n".join(_service_row(svc, domain) for svc in node.services)
    return f"""
<section class="node" id="node-{_e(node.name)}">
  <h2>{_e(node.name)}</h2>
  {_node_meta(node)}
  <div class="table-scroll">
    <table>
      <thead>
        <tr><th>Serviço</th><th>Endereço</th><th>Porta</th><th>Acesso</th><th>O que é</th></tr>
      </thead>
      <tbody>
{rows}
      </tbody>
    </table>
  </div>
</section>""".strip()


def render_page(network: NetworkMap) -> str:
    """HTML completo, determinístico (sem data de geração)."""
    nav = "\n".join(
        f'<a href="#node-{_e(node.name)}">{_e(node.name)}</a>' for node in network.nodes
    )
    sections = "\n\n".join(_node_section(node, network.domain) for node in network.nodes)
    authelia = f"{network.authelia_host}:{network.authelia_port}"
    return f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mapa da rede · {_e(network.domain)}</title>
<style>
{STYLE}
</style>
</head>
<body>
<main class="wrap">
<header>
  <h1>Mapa da rede</h1>
  <p class="lede">Nós, serviços e portas de <strong>{_e(network.domain)}</strong>, lidos dos YAMLs do
  repositório. Visão textual de v1, sem estado em tempo real.</p>
  <ul class="facts">
    <li>domínio <strong>{_e(network.domain)}</strong></li>
    <li>Authelia (forward_auth) <code>{_e(authelia)}</code></li>
    <li>{len(network.nodes)} nós</li>
    <li>{network.service_count} serviços</li>
  </ul>
  <nav aria-label="Nós">
{nav}
  </nav>
</header>

{sections}

<footer>
  Gerado de <code>ansible/files/trusted-device/services.yaml</code>, <code>ansible/files/border-server/people.yaml</code> e
  <code>ansible/files/border-server/vps.yaml</code> por <code>services/local-server/netmap/build.py</code>. v1 textual: sem
  checagem ao vivo e sem JavaScript.
</footer>
</main>
</body>
</html>
"""
