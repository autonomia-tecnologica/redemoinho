"""O mapa em camadas da aba Início: de fora para dentro, com o estado de cada coisa.

O app só desenha o que vem daqui. Sem leitura é "unknown", nunca verde.
"""
import json

GROUPS = (
    ("Identidade e senhas", ("authelia", "vaultwarden")),
    ("Arquivos, fotos, agenda", ("immich", "radicale", "syncthing", "lute")),
    ("Mídia", ("media", "jellyfin", "calibre")),
    ("Monitoramento", ("uptime-kuma", "beszel", "ntfy", "netmap")),
    ("Portal e rede", ("caddy", "adguard", "apps", "redemoinho-api", "painel", "infra-languagetool")),
)


def read(path):
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
        return document if isinstance(document, dict) else {}
    except (OSError, ValueError):
        return {}


def summary(children):
    down = sum(1 for child in children if child["state"] != "up")
    if not children:
        return "unknown", "sem leitura"
    if not down:
        return "up", f"{len(children)} no ar"
    return ("down" if down == len(children) else "warn"), f"{down} de {len(children)} com problema"


def row(name, state, detail, reach=(), children=(), sub=False):
    return {"name": name, "state": state, "detail": detail, "sub": sub,
            "children": list(children), "reach": list(reach)}


def groups(containers):
    rest = list(containers)
    for title, projects in GROUPS:
        found = [c for c in rest if c.get("project") in projects]
        rest = [c for c in rest if c not in found]
        if found:
            yield title, found
    if rest:
        yield "Outros", rest


def build(house, hosts, model, now):
    """`house` é o data/house.json, `hosts` os sinais dos agentes, `model` o data/model.json."""
    fresh = now - float(house.get("at") or 0) < 600
    containers = [c for c in house.get("containers") or [] if fresh and isinstance(c, dict)]
    seen = {h.get("name"): h.get("state") for h in hosts if isinstance(h, dict)}

    def reach(key):
        return [f"{p['de']}: {p['como']}" for p in model.get("caminhos") or [] if p.get("para") == key]

    def machine(name, key):
        state = seen.get(key) if seen.get(key) in ("up", "down") else "unknown"
        return row(name, state, "sem leitura" if state == "unknown" else "", reach(key))

    state, detail = summary(containers)
    nas = [row("NAS", state, detail, reach("nas"))]
    for title, found in groups(containers):
        children = sorted(({"name": c["name"], "state": c["state"]} for c in found),
                          key=lambda c: (c["state"] == "up", c["name"]))
        nas.append(row(title, *summary(children), children=children, sub=True))
    backup = next((i for i in house.get("items") or [] if fresh and i.get("name", "").startswith("backup")), None)
    copies = row("HD do NAS e Backblaze", backup["state"] if backup else "unknown",
                 backup["name"] if backup else "sem leitura", reach("backblaze"))
    return {"layers": [
        {"title": "Internet", "rows": [machine("VPS (borda)", "vps")]},
        {"title": "Rede privada", "rows": nas + [
            machine("Desktop (autoridade)", "desktop"),
            row("Celular", "up", "este aparelho", reach("celular"))]},
        {"title": "Só na rede de casa", "rows": [row("TV", "unknown", "sem leitura", reach("tv"))]},
        {"title": "Cópias", "rows": [copies]},
    ]}
