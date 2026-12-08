"""Web: tokens Luna em CSS.

Gerador puro: devolve texto/bytes e não escreve arquivo.
"""
from __future__ import annotations

from .core import android_font, header, kebab_case, rgba_css

def web_tokens(tokens: dict) -> str:
    dark = tokens["theme"]["dark"]
    typo = tokens["type"]
    motion = tokens["motion"]
    radius = tokens["radius"]
    android_stack = android_font(tokens)

    def theme_block(theme: dict, indent: str = "    ") -> list[str]:
        keys = (
            "bg", "surface", "text", "muted", "line", "track", "hover", "active",
            "accent", "onAccent", "primary", "onPrimary", "glow", "ok", "warn", "bad",
        )
        return [f"{indent}--luna-{kebab_case(key)}: {theme[key]};" for key in keys]

    lines = [
        header("/*"),
        " * Tokens Luna em CSS, só escuro.",
        " */",
        "",
        ":root {",
        "    color-scheme: dark;",
        *theme_block(dark),
        f"    --luna-font-ui: {typo['family']};",
        f"    --luna-font-mono: {typo['mono']};",
        f"    --luna-text-base: {typo['base']['size']}px;",
        f"    --luna-line-base: {typo['base']['lineHeight']};",
        f"    --luna-text-display: {typo['display']['size']}px;",
        f"    --luna-weight-display: {typo['display']['weight']};",
        f"    --luna-text-section: {typo['section']['size']}px;",
        f"    --luna-weight-section: {typo['section']['weight']};",
        f"    --luna-text-title: {typo['title']['size']}px;",
        f"    --luna-weight-title: {typo['title']['weight']};",
        f"    --luna-text-body: {typo['body']['size']}px;",
        f"    --luna-weight-body: {typo['body']['weight']};",
        f"    --luna-text-label: {typo['label']['size']}px;",
        f"    --luna-weight-label: {typo['label']['weight']};",
        f"    --luna-tracking-label: {typo['label']['tracking']}em;",
        f"    --luna-text-caption: {typo['caption']['size']}px;",
        f"    --luna-weight-caption: {typo['caption']['weight']};",
        f"    --luna-text-state: {typo['state']['size']}px;",
        f"    --luna-weight-state: {typo['state']['weight']};",
        f"    --luna-text-metric: {typo['metric']['size']}px;",
        f"    --luna-weight-metric: {typo['metric']['weight']};",
        f"    --luna-text-button: {typo['button']['size']}px;",
        f"    --luna-weight-button: {typo['button']['weight']};",
        f"    --luna-text-heading: {typo['heading']['size']}px;",
        f"    --luna-weight-heading: {typo['heading']['weight']};",
        f"    --luna-text-hero: {typo['hero']['size']}px;",
        f"    --luna-weight-hero: {typo['hero']['weight']};",
    ]
    for role in (
        "base", "display", "section", "title", "body", "label", "caption",
        "state", "metric", "button", "heading", "hero",
    ):
        lines.append(f"    --luna-line-{role}: {typo[role]['lineHeight']};")
    for space in tokens["space"]:
        lines.append(f"    --luna-space-{space}: {space}px;")
    lines += [
        f"    --luna-radius-control: {radius['control']}px;",
        f"    --luna-radius-card: {radius['card']}px;",
        f"    --luna-bar-height: {tokens['bar']['height']}px;",
        f"    --luna-action-hover: {tokens['palette']['blue-bright']};",
        f"    --luna-focus-halo: {rgba_css(dark['glow'], 0.35)};",
        f"    --luna-motion-fast: {motion['fast']}ms;",
        f"    --luna-motion-base: {motion['base']}ms;",
        f"    --luna-motion-slow: {motion['slow']}ms;",
        f"    --luna-ease: {motion['easing']};",
        "    --luna-max-width: 560px;",
        "}",
        "",
        ".android {",
        f'    --luna-font-ui: {android_stack};',
        "}",
        "",
        "body {",
        "    margin: 0;",
        "    background-color: var(--luna-bg);",
        "    color: var(--luna-text);",
        "    font-family: var(--luna-font-ui);",
        "    font-size: var(--luna-text-base);",
        "    line-height: var(--luna-line-base);",
        "}",
        "",
        "code, pre, kbd, samp {",
        "    font-family: var(--luna-font-mono);",
        "}",
        "",
        "a {",
        "    color: var(--luna-accent);",
        "}",
        "",
        ":focus-visible {",
        "    outline: 2px solid var(--luna-accent);",
        "    outline-offset: 2px;",
        "    box-shadow: 0 0 0 4px var(--luna-focus-halo);",
        "}",
        "",
        "@media (prefers-reduced-motion: reduce) {",
        "    :root {",
        "        --luna-motion-fast: 0ms;",
        "        --luna-motion-base: 80ms;",
        "        --luna-motion-slow: 80ms;",
        "    }",
        "}",
        "",
    ]
    return "\n".join(lines)
