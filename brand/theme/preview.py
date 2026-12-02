"""Prévia HTML do sistema de design.

Gerador puro: devolve texto/bytes e não escreve arquivo.
"""
from __future__ import annotations

from .core import canonical, header

def preview_html(tokens: dict) -> str:
    dark = tokens["theme"]["dark"]
    typo = tokens["type"]
    motion = tokens["motion"]
    radius = tokens["radius"]
    roles = (
        ("bg", "fundo"), ("surface", "superfície"), ("text", "texto"),
        ("muted", "apoio"), ("line", "linha"), ("track", "trilho"),
        ("hover", "realce"), ("active", "ativo"), ("accent", "acento"),
        ("primary", "ação"), ("ok", "ok"), ("warn", "aviso"), ("bad", "ruim"),
    )

    def swatches(theme: dict) -> str:
        return "".join(
            f'<figure class="swatch"><span style="background:{theme[key]}"></span>'
            f'<figcaption>{label}<code>{theme[key]}</code></figcaption></figure>'
            for key, label in roles
        )

    def ramp_rows() -> str:
        parts = []
        for name, steps in tokens["ramps"].items():
            chips = "".join(
                f'<span class="chip" style="background:{color}" title="{name} {step}">'
                f'<b>{step}</b><code>{color}</code></span>'
                for step, color in steps.items()
            )
            parts.append(f'<div class="ramp"><h3>{name}</h3><div class="chips">{chips}</div></div>')
        return "".join(parts)

    def type_rows() -> str:
        parts = []
        for role in (
            "hero", "display", "metric", "heading", "title", "base", "body",
            "caption", "state", "label", "button", "section",
        ):
            if role not in typo:
                continue
            spec = typo[role]
            size = spec.get("size")
            weight = spec.get("weight", 400)
            line = spec.get("lineHeight", 1.3)
            extra = ""
            if spec.get("uppercase"):
                extra += " text-transform:uppercase;letter-spacing:%sem;" % spec.get("tracking", 0)
            parts.append(
                f'<div class="type-row"><span class="type-name">{role}</span>'
                f'<span class="type-sample" style="font-size:{size}px;font-weight:{weight};'
                f'line-height:{line};{extra}">Texto de exemplo 0123456789</span>'
                f'<code>{size}/{weight}</code></div>'
            )
        return "".join(parts)

    platforms = "".join(
        f'<span class="platform">{name}</span>'
        for name in ("Sway", "Ghostty", "GTK 3/4", "KDE/Dolphin", "Firefox", "Rofi", "Wofi", "Android", "Web")
    )

    wallpaper_cards = "\n        ".join(
        f'<img src="wallpapers/{variant["name"]}.png" '
        f'alt="Papel de parede {variant["width"]} por {variant["height"]}, '
        f'fundo navy com a espiral em glow">'
        for variant in tokens["wallpaper"]["variants"]
    )

    html = f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Luna: prévia do sistema de design</title>
<style>
{header("/*", " */")}
:root {{
    color-scheme: dark;
    --bg: {dark['bg']}; --surface: {dark['surface']}; --text: {dark['text']};
    --muted: {dark['muted']}; --line: {dark['line']}; --track: {dark['track']};
    --hover: {dark['hover']}; --active: {dark['active']}; --accent: {canonical(tokens, 'highlight')};
    --on-accent: {dark['onAccent']}; --primary: {dark['primary']}; --ok: {dark['ok']};
    --warn: {dark['warn']}; --bad: {dark['bad']}; --glow: {dark['glow']};
    --radius-control: {radius['control']}px; --radius-card: {radius['card']}px;
    --font-ui: {typo['family']}; --font-mono: {typo['mono']};
    --fast: {motion['fast']}ms; --base: {motion['base']}ms; --slow: {motion['slow']}ms;
    --ease: {motion['easing']};
}}
* {{ box-sizing: border-box; }}
body {{
    margin: 0; padding: 32px 20px 64px;
    background: var(--bg); color: var(--text);
    font-family: var(--font-ui); font-size: {typo['base']['size']}px;
    line-height: {typo['base']['lineHeight']};
}}
main {{ max-width: 1080px; margin: 0 auto; }}
header {{ max-width: 620px; margin-bottom: 40px; }}
.label {{
    margin: 0 0 8px; color: var(--accent); font-size: {typo['label']['size']}px;
    font-weight: {typo['label']['weight']}; text-transform: uppercase;
    letter-spacing: {typo['label']['tracking']}em;
}}
h1 {{ margin: 0 0 12px; font-size: {typo['hero']['size']}px; font-weight: {typo['hero']['weight']};
     line-height: {typo['hero']['lineHeight']}; }}
h2 {{ margin: 40px 0 16px; font-size: {typo['section']['size']}px; font-weight: {typo['section']['weight']};
     text-transform: uppercase; letter-spacing: {typo['section']['tracking']}em; color: var(--muted); }}
h3 {{ margin: 0 0 8px; font-size: {typo['title']['size']}px; font-weight: {typo['title']['weight']}; }}
code {{ font-family: var(--font-mono); font-size: .82em; color: var(--muted); }}
.panels {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 16px; }}
.panel {{
    background: var(--surface); border: 1px solid var(--line);
    border-radius: var(--radius-card); padding: 16px;
}}
.panel h3 {{ margin-bottom: 12px; }}
.swatches {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(120px, 1fr)); gap: 10px; }}
.swatch {{ margin: 0; }}
.swatch span {{ display: block; height: 44px; border: 1px solid var(--line); border-radius: 8px; }}
.swatch figcaption {{ display: flex; flex-direction: column; gap: 1px; padding-top: 6px; font-size: 12px; }}
.swatch code {{ font-size: 11px; }}
.ramp {{ margin-bottom: 16px; }}
.chips {{ display: flex; flex-wrap: wrap; gap: 6px; }}
.chip {{
    display: flex; flex-direction: column; justify-content: space-between;
    width: 92px; height: 56px; padding: 6px; border-radius: 8px;
    border: 1px solid var(--line); font-size: 11px; color: #f7fbfd;
    text-shadow: 0 1px 2px rgba(0, 0, 0, .45);
}}
.chip b {{ font-weight: 600; }}
.type-row {{
    display: grid; grid-template-columns: 92px 1fr auto; align-items: baseline; gap: 12px;
    padding: 8px 0; border-bottom: 1px solid var(--line);
}}
.type-row:last-child {{ border-bottom: 0; }}
.type-name {{ color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: .08em; }}
.components {{ display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }}
.btn {{
    min-height: 48px; padding: 0 16px; border-radius: var(--radius-control);
    font: inherit; font-size: {typo['button']['size']}px; font-weight: {typo['button']['weight']};
    border: 1px solid transparent; cursor: pointer;
    transition: background var(--fast) var(--ease), color var(--fast) var(--ease);
}}
.btn-primary {{ background: var(--primary); color: var(--on-primary); }}
.btn-primary:hover {{ background: {tokens['palette']['blue-bright']}; }}
.btn-secondary {{ background: var(--surface); color: var(--accent); border-color: var(--line); }}
.btn-secondary:hover {{ background: var(--hover); }}
.btn-ghost {{ background: transparent; color: var(--accent); }}
.card {{
    max-width: 320px; background: var(--surface); border: 1px solid var(--line);
    border-radius: var(--radius-card); padding: 16px;
}}
.card p {{ margin: 4px 0 0; color: var(--muted); font-size: {typo['caption']['size']}px; }}
.bar {{ height: {tokens['bar']['height']}px; background: var(--track); border-radius: 3px; overflow: hidden; }}
.bar span {{ display: block; height: 100%; width: 64%; background: var(--ok); }}
.state {{ display: inline-flex; align-items: center; gap: 8px; font-size: {typo['state']['size']}px; font-weight: {typo['state']['weight']}; }}
.dot {{ width: 8px; height: 8px; border-radius: 999px; background: var(--ok); }}
.state.warn .dot {{ background: var(--warn); }}
.state.bad .dot {{ background: var(--bad); }}
.platforms {{ display: flex; flex-wrap: wrap; gap: 8px; }}
.platform {{
    padding: 6px 12px; border: 1px solid var(--line); border-radius: 999px;
    background: var(--surface); color: var(--muted); font-size: 13px;
}}
.wallpapers {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 16px; }}
.wallpapers img {{ display: block; width: 100%; border: 1px solid var(--line); border-radius: var(--radius-card); }}
footer {{ margin-top: 48px; color: var(--muted); font-size: {typo['caption']['size']}px; }}
</style>
</head>
<body>
<main>
<header>
    <p class="label">Sistema de design</p>
    <h1>Luna</h1>
</header>

<section>
    <h2>Paleta</h2>
    <div class="panels">
        <div class="panel"><h3>Escuro</h3><div class="swatches">{swatches(dark)}</div></div>
    </div>
</section>

<section>
    <h2>Rampas</h2>
    {ramp_rows()}
</section>

<section>
    <h2>Tipografia</h2>
    <div class="panel">{type_rows()}</div>
</section>

<section>
    <h2>Componentes</h2>
    <div class="panel">
        <div class="components">
            <button class="btn btn-primary">Ação primária</button>
            <button class="btn btn-secondary">Ação secundária</button>
            <button class="btn btn-ghost">Fantasma</button>
            <div class="card">
                <h3>Cartão</h3>
                <p>Superfície com borda de 1 px, raio 16 e sem sombra.</p>
            </div>
        </div>
        <div style="margin-top:20px;display:grid;gap:12px;max-width:420px">
            <div class="bar"><span></span></div>
            <div class="state"><span class="dot"></span>Operacional</div>
            <div class="state warn"><span class="dot"></span>Atenção</div>
            <div class="state bad"><span class="dot"></span>Fora do ar</div>
        </div>
    </div>
</section>

<section>
    <h2>Plataformas</h2>
    <div class="platforms">{platforms}</div>
</section>

<section>
    <h2>Papéis de parede</h2>
    <div class="wallpapers">
        {wallpaper_cards}
    </div>
</section>

<footer>Gerado por brand/theme/make_theme.py a partir de brand/tokens.json; não editar à mão.</footer>
</main>
</body>
</html>
"""
    return html
