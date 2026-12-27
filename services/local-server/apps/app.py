#!/usr/bin/env python3
"""Página de aplicações da casa (apps.<dominio>, no NAS). Só biblioteca padrão.

Quem chega já passou pelo Authelia: o Caddy do NAS faz o forward_auth (login authelia do catálogo,
sec-206 item 2), tira as cópias de Remote-* que o cliente mande e repassa o `Remote-Groups` que o
Authelia devolveu. O app escuta só no loopback do NAS (o compose publica 127.0.0.1:8700), então só o
Caddy fala com ele. Cada app de apps.json (render_border_server.py) tem `groups`; a pessoa vê o app se algum grupo
dela estiver nele. Sem o cabeçalho ou sem grupo conhecido: lista vazia (falha fechada).

O dado é um só: /api/apps, a lista já filtrada, em JSON. O front (static/: index.html, app.js,
app.css, sw.js, manifest e ícones) é estático e igual para todos; monta a página a partir do
JSON. O aplicativo Redemoinho (apps/redemoinho, aba Apps) abre esse mesmo front numa WebView.

Uso: app.py [--host 127.0.0.1] [--port 8700] [--data DIR]
DIR contém apps.json (lido a cada requisição) e icons/ com os ícones das extensões (nome.svg).
"""

from __future__ import annotations

import argparse
import json
import re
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
# Ícones de serviços das extensões (extras/media/icons/) não entram na imagem: o deploy do NAS os copia
# para DIR/icons/, servidos em /icons/<nome>.svg quando o núcleo não tem o mesmo nome. Sem SVG, o front
# cai na letra/hue, sem pedir um 404.
ICONS_DIR = STATIC_DIR / "icons"
STATIC_FILES.update({
    f"/icons/{path.relative_to(ICONS_DIR).as_posix()}": (
        f"icons/{path.relative_to(ICONS_DIR).as_posix()}", "image/svg+xml",
        "public, max-age=86400",
    )
    for path in sorted(ICONS_DIR.rglob("*.svg"))
})

# Nome de ícone de extensão: só o slug, sem barra nem ponto, então a requisição não sai de DIR/icons.
ICON_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
# Grupos que o Authelia repassa no Remote-Groups (separados por vírgula).
GROUPS_HEADER = "Remote-Groups"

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


def header_groups(value: str | None) -> set[str]:
    """Grupos do Remote-Groups (`admins,vpn`). Ausente ou vazio: nenhum."""
    return {group.strip() for group in (value or "").split(",") if group.strip()}


def visible_apps(apps_doc: dict, groups: set[str]) -> list[dict]:
    """Apps que os grupos da pessoa podem ver. Sem grupo, nada."""
    if not groups:
        return []
    return [
        app for app in apps_doc.get("apps") or []
        if groups & set(app.get("groups") or [])
    ]


def api_item(app: dict, data_dir: Path | None = None) -> dict:
    """Item do /api/apps: nome de exibição, descrição (ou null), link e ícone do serviço. Sem os grupos."""
    return {
        "name": app.get("name"),
        "label": _text(app, "label") or app.get("name"),
        "description": _text(app, "description"),
        "href": app.get("href"),
        "icon": _icon(app, data_dir),
    }


def _icon(app: dict, data_dir: Path | None = None) -> str | None:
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
    name = app.get("name")
    for candidate in (label, name):
        if isinstance(candidate, str) and f"/icons/{candidate}.svg" in STATIC_FILES:
            return candidate
    for candidate in (label, name):
        if extension_icon(data_dir, candidate) is not None:
            return candidate
    # Sem SVG próprio: o front cai na letra/hue, sem pedir um 404.
    return None


def extension_icon(data_dir: Path | None, name) -> Path | None:
    """DIR/icons/<name>.svg de uma extensão, só com nome de slug; ausente ou fora do padrão: None."""
    if data_dir is None or not isinstance(name, str) or not ICON_NAME.match(name):
        return None
    path = data_dir / "icons" / f"{name}.svg"
    return path if path.is_file() else None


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
            elif path.startswith("/icons/") and path.endswith(".svg") and "/" not in path[len("/icons/"):]:
                self._send_extension_icon(path[len("/icons/"):-len(".svg")])
            else:
                self._send(404, "text/html; charset=utf-8", NOT_FOUND_PAGE.encode("utf-8"), "no-store")

        def _send_api(self) -> None:
            """A lista filtrada pelos grupos do Authelia, em JSON: a fonte do front (web e app Android)."""
            apps_doc = read_json(data_dir / "apps.json")
            if not isinstance(apps_doc, dict):
                status, doc = 503, {"apps": [], "error": UNAVAILABLE_MESSAGE}
            else:
                status = 200
                groups = header_groups(self.headers.get(GROUPS_HEADER))
                doc = {"apps": [api_item(a, data_dir) for a in visible_apps(apps_doc, groups)]}
            data = json.dumps(doc, ensure_ascii=False).encode("utf-8")
            self._send(status, "application/json; charset=utf-8", data, "no-store")

        def _send_extension_icon(self, name: str) -> None:
            path = extension_icon(data_dir, name)
            if path is None:
                self._send(404, "text/html; charset=utf-8", NOT_FOUND_PAGE.encode("utf-8"), "no-store")
                return
            try:
                data = path.read_bytes()
            except OSError:
                self._send(404, "text/html; charset=utf-8", NOT_FOUND_PAGE.encode("utf-8"), "no-store")
                return
            self._send(200, "image/svg+xml", data, "public, max-age=86400")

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
