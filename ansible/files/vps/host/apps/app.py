#!/usr/bin/env python3
"""Página de aplicações da VPN (apps.<dominio>). Só biblioteca padrão.

Quem chega é identificado pelo IP da tailnet de origem: o Caddy da VPS repassa
`header_up X-VPN-Client-IP {remote_host}` (sobrescreve o valor do cliente). O IP vira usuário
por node-map.json (bin/node-map.sh, a partir de `headscale nodes list -o json`),
e o usuário vira grupos por apps.json (render.py, lista `people:` do catálogo).
Cada app tem `groups`; a pessoa vê o app se algum grupo dela estiver nele.
IP desconhecido ou usuário sem grupo: lista vazia.

O dado é um só: /api/apps, a lista já filtrada, em JSON. O front (static/: index.html, app.js,
app.css, sw.js, manifest e ícones) é estático e igual para todos; monta a página a partir do
JSON. O aplicativo Redemoinho (apps/redemoinho, aba Apps) abre esse mesmo front numa WebView.

Uso: app.py [--host 127.0.0.1] [--port 8700] [--data DIR]
DIR contém apps.json e node-map.json, lidos a cada requisição.
"""

from __future__ import annotations

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

UNAVAILABLE_MESSAGE = "Não foi possível carregar suas aplicações agora. Tente de novo daqui a pouco."
NOT_FOUND_PAGE = '<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>404</title><p>Não encontrado.</p>'

# A lista filtrada, em JSON: a fonte da página web e do app Android.
API_PATH = "/api/apps"

# Front estático, servido de static/ ao lado deste arquivo. Só estes caminhos; o resto é 404.
# HTML, JS, CSS, sw.js e manifest revalidam sempre (no-cache); os ícones, por um dia.
STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8", "no-cache"),
    "/index.html": ("index.html", "text/html; charset=utf-8", "no-cache"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8", "no-cache"),
    "/app.css": ("app.css", "text/css; charset=utf-8", "no-cache"),
    "/sw.js": ("sw.js", "text/javascript; charset=utf-8", "no-cache"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json", "no-cache"),
    "/icon-192.png": ("icon-192.png", "image/png", "public, max-age=86400"),
    "/icon-512.png": ("icon-512.png", "image/png", "public, max-age=86400"),
    "/icon-maskable-512.png": ("icon-maskable-512.png", "image/png", "public, max-age=86400"),
    "/apple-touch-icon.png": ("apple-touch-icon.png", "image/png", "public, max-age=86400"),
}
# Ícones dos serviços do núcleo (brand/services/own/ e upstream/) e da interface (brand/ui/*.svg),
# copiados para static/icons/: mapa fixo, sem caminho vindo da requisição, então `..` não alcança nada.
# Ícones de serviços de mídia moram no repo extras (extras/media/icons/); o deploy da VPS copia
# esse diretório para static/icons/ junto dos ícones do núcleo. Sem SVG, o front cai na letra/hue,
# sem pedir um 404.
ICONS_DIR = STATIC_DIR / "icons"
STATIC_FILES.update({
    f"/icons/{path.relative_to(ICONS_DIR).as_posix()}": (
        f"icons/{path.relative_to(ICONS_DIR).as_posix()}", "image/svg+xml",
        "public, max-age=86400",
    )
    for path in sorted(ICONS_DIR.rglob("*.svg"))
})

# CSP: só arquivos da própria origem, nada inline nem externo.
PAGE_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "connect-src 'self'; manifest-src 'self'; worker-src 'self'; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
# A CSP da resposta do sw.js vale DENTRO do worker: precisa do fetch da própria origem.
WORKER_CSP = "default-src 'none'; connect-src 'self'"


def read_json(path: Path):
    """Lê JSON; ausente ou inválido vira None."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def load_json(path: Path, default):
    """Lê JSON; arquivo ausente ou inválido vira o padrão (falha fechada)."""
    data = read_json(path)
    return default if data is None else data


def visible_apps(apps_doc: dict, node_map: dict, client_ip: str) -> list[dict]:
    """Apps que o IP de origem pode ver. IP desconhecido não vê nada."""
    user = node_map.get(client_ip)
    if not isinstance(user, str):
        return []
    groups = set((apps_doc.get("people") or {}).get(user) or [])
    if not groups:
        return []
    return [
        app for app in apps_doc.get("apps") or []
        if groups & set(app.get("groups") or [])
    ]


def api_item(app: dict) -> dict:
    """Item do /api/apps: nome de exibição, descrição (ou null), link e ícone do serviço. Sem os grupos."""
    return {
        "name": app.get("name"),
        "label": _text(app, "label") or app.get("name"),
        "description": _text(app, "description"),
        "href": app.get("href"),
        "icon": _icon(app),
    }


def _icon(app: dict) -> str | None:
    """Primeiro rótulo do host do link (`app.dominio` -> `app`).

    O host nem sempre é o slug do serviço (ex.: `vault` no catálogo é `vaultwarden`): se não houver
    SVG com o rótulo do host, usa o `name` do catálogo, que é o nome do arquivo em static/icons/.
    Sem host, None.
    """
    href = app.get("href")
    if not isinstance(href, str):
        return None
    host = urlsplit(href).hostname
    if not host:
        return None
    label = host.split(".", 1)[0]
    if f"/icons/{label}.svg" in STATIC_FILES:
        return label
    name = app.get("name")
    if isinstance(name, str) and f"/icons/{name}.svg" in STATIC_FILES:
        return name
    # Sem SVG próprio: o front cai na letra/hue, sem pedir um 404.
    return None


def _text(app: dict, key: str) -> str | None:
    """Campo opcional do catálogo (`label`, `description`); ausente ou vazio vira None."""
    value = app.get(key)
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def security_headers(csp: str = PAGE_CSP) -> list[tuple[str, str]]:
    return [
        ("Content-Security-Policy", csp),
        ("X-Content-Type-Options", "nosniff"),
        ("X-Frame-Options", "DENY"),
    ]


def make_handler(data_dir: Path, static_dir: Path = STATIC_DIR):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 (nome exigido pelo http.server)
            path = self.path.split("?", 1)[0]
            if path == API_PATH:
                self._send_api()
            elif path in STATIC_FILES:
                self._send_static(static_dir, path)
            else:
                self._send(404, "text/html; charset=utf-8", NOT_FOUND_PAGE.encode("utf-8"), "no-store")

        def _send_api(self) -> None:
            """A lista filtrada pelo IP da tailnet, em JSON: a fonte do front (web e app Android)."""
            apps_doc = read_json(data_dir / "apps.json")
            node_map = read_json(data_dir / "node-map.json")
            if not isinstance(apps_doc, dict) or not isinstance(node_map, dict):
                status, doc = 503, {"apps": [], "error": UNAVAILABLE_MESSAGE}
            else:
                status = 200
                doc = {"apps": [api_item(a) for a in visible_apps(apps_doc, node_map, self._client_ip())]}
            data = json.dumps(doc, ensure_ascii=False).encode("utf-8")
            self._send(status, "application/json; charset=utf-8", data, "no-store")

        def _client_ip(self) -> str:
            # Sem o header (acesso direto, fora do Caddy), usa o IP do socket: não é tailnet, então não vê nada.
            return (self.headers.get("X-VPN-Client-IP") or self.client_address[0]).strip()

        def _send(self, status: int, content_type: str, data: bytes, cache: str, csp: str = PAGE_CSP) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", cache)
            for name, value in security_headers(csp):
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def _send_static(self, static_dir: Path, path: str) -> None:
            filename, content_type, cache = STATIC_FILES[path]
            try:
                data = (static_dir / filename).read_bytes()
            except OSError:
                self._send(404, "text/html; charset=utf-8", NOT_FOUND_PAGE.encode("utf-8"), "no-store")
                return
            self._send(200, content_type, data, cache, WORKER_CSP if path == "/sw.js" else PAGE_CSP)

        def log_message(self, fmt, *args):  # log padrão vai para stderr, sem IP em claro
            sys.stderr.write("%s %s\n" % (self.command, self.path.split("?", 1)[0]))

    return Handler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8700)
    parser.add_argument("--data", type=Path, default=Path("/data"))
    args = parser.parse_args(argv)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(args.data))
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
