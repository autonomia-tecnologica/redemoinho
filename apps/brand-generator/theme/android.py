"""Android: o artefato único dos APKs da suíte, só no tema escuro.

Gera `values/colors.xml` (escuro) e `Luna.java` a partir de `platform.android.dark` e de
`type`/`space`/`radius`/`bar`. O Redemoinho só suporta tema escuro (docs/architecture.md):
não há `values-night` nem paleta clara. Gerador puro: devolve texto e não escreve arquivo.
"""
from __future__ import annotations

import json

from .core import android_color, android_font, header, snake_case

# Papéis de cor do Android, na mesma ordem em que saem no colors.xml.
COLOR_ROLES = (
    "bg", "surface", "elevated", "text", "muted", "line", "track", "hover",
    "active", "accent", "onAccent", "primary", "onPrimary", "ok", "warn",
    "bad", "systemBar", "systemBarIcons",
)

# Papéis que moram em `theme.dark` (não em `platform.android`), como o glow do ripple.
EXTRA_ROLES = ("glow",)
PALETTE_ROLES = COLOR_ROLES + EXTRA_ROLES

# Escala tipográfica do portal/Android; `base` entra à parte.
TYPE_ROLES = (
    "display", "section", "title", "body", "label", "caption", "state",
    "metric", "button", "heading", "hero",
)


def android_colors(tokens: dict) -> str:
    """`colors.xml` do tema escuro, com os papéis `luna_*` do Android."""
    android = tokens["platform"]["android"]["dark"]
    lines = [
        header("<!--", " -->"),
        "<resources>",
    ]
    for role in COLOR_ROLES:
        lines.append(
            f'    <color name="luna_{snake_case(role)}">{android_color(android[role])}</color>'
        )
    lines += [
        "</resources>",
        "",
    ]
    return "\n".join(lines)


def _argb(value: str) -> str:
    """Cor do token no literal Java `0xAARRGGBB`."""
    return "0xFF" + value.lstrip("#").upper()


def _float(value: float) -> str:
    return f"{value:g}f"


def _palette(tokens: dict) -> str:
    android = tokens["platform"]["android"]["dark"]
    theme = tokens["theme"]["dark"]
    values = [_argb(android[role]) for role in COLOR_ROLES]
    values += [_argb(theme[role]) for role in EXTRA_ROLES]
    return f"            {', '.join(values)});"


def luna_java(tokens: dict) -> str:
    """Classe `stream.redemoinho.luna.Luna`: cor, tipo, grade, forma, barras e escuro fixo."""
    typo = tokens["type"]
    android = typo["android"]
    family = json.dumps(android["family"])
    css_family = json.dumps(android_font(tokens))
    base = typo["base"]

    lines = [
        header("/*", " */"),
        "package stream.redemoinho.luna;",
        "",
        "import android.content.Context;",
        "import android.graphics.Typeface;",
        "",
        "/**",
        " * Tema Luna do Android: paleta escura, tipografia, grade, forma e barras do sistema.",
        " * <p>",
        " * Único artefato Android dos APKs da suíte: o app de aplicações (WebView) e o Alertas",
        f" * consomem esta classe e o `colors.xml` gerado na mesma rodada. O tema é só o escuro",
        f" * (docs/architecture.md, item 207); a fonte é {android['family']} e, sem ela, o sans do aparelho",
        " * (sem TTF embarcado).",
        " */",
        "public final class Luna {",
        "    private Luna() {}",
        "",
        "    /** Família da UI (type.android.family); sem ela, typeface() cai no sans do aparelho. */",
        f"    public static final String FAMILY = {family};",
        "    /** Pilha CSS da mesma família, para a página offline da WebView. */",
        f"    public static final String CSS_FAMILY = {css_family};",
        "",
        "    // Escala tipográfica: a mesma do portal e do Alertas (tokens.type).",
        f"    public static final int BASE_SIZE = {base['size']};",
        f"    public static final float BASE_LINE_HEIGHT = {_float(base['lineHeight'])};",
    ]
    for role in TYPE_ROLES:
        token = typo[role]
        lines.append(f"    public static final int {role.upper()}_SIZE = {token['size']};")
        lines.append(f"    public static final int {role.upper()}_WEIGHT = {token['weight']};")
        if "lineHeight" in token:
            lines.append(
                f"    public static final float {role.upper()}_LINE_HEIGHT = "
                f"{_float(token['lineHeight'])};"
            )
        if "tracking" in token:
            lines.append(
                f"    public static final float {role.upper()}_TRACKING = "
                f"{_float(token['tracking'])};"
            )
    lines += [
        "",
        "    // Grade (dp): o mesmo 4/8/12/16/20/24/32 do portal.",
    ]
    for space in tokens["space"]:
        lines.append(f"    public static final int SPACE_{space} = {space};")
    lines += [
        "",
        "    // Formas: 12 no controle, 16 no cartão; barra de 6 dp.",
        f"    public static final int RADIUS_CONTROL = {tokens['radius']['control']};",
        f"    public static final int RADIUS_CARD = {tokens['radius']['card']};",
        f"    public static final int BAR_HEIGHT = {tokens['bar']['height']};",
        "",
        "    // Regras fixas de desenho (DESIGN.md): borda de 1 dp, alvo de toque de 48 dp e",
        "    // os dois alfas do ripple.",
        "    public static final int BORDER = 1;",
        "    public static final int TOUCH_MIN = 48;",
        "    public static final int RIPPLE_PRIMARY = 0x33;",
        "    public static final int RIPPLE_SECONDARY = 0x40;",
        "",
        "    /** Paleta única (escura): os papéis de `platform.android.dark` e as barras do sistema. */",
        "    public static final class Palette {",
    ]
    for role in PALETTE_ROLES:
        lines.append(f"        public final int {role};")
    lines += [
        "",
        "        Palette(",
    ]
    param_lines = [f"                int {role}" for role in PALETTE_ROLES]
    lines.append(",\n".join(param_lines) + ") {")
    for role in PALETTE_ROLES:
        lines.append(f"            this.{role} = {role};")
    lines += [
        "        }",
        "    }",
        "",
        "    public static final Palette PALETTE = new Palette(",
        _palette(tokens),
        "",
        "    /** O peso pedido na família da UI; sem ela, cai explicitamente no sans do sistema. */",
        "    public static Typeface typeface(int weight) {",
        "        Typeface face = Typeface.create(FAMILY, weight);",
        "        return face != null ? face : Typeface.create(Typeface.SANS_SERIF, weight);",
        "    }",
        "",
        "    public static int dp(Context c, int v) {",
        "        return Math.round(v * c.getResources().getDisplayMetrics().density);",
        "    }",
        "",
        "    /** CSS da página offline da WebView: só o tema escuro. */",
        "    public static String offlineStyle() {",
        "        return \":root{color-scheme:dark;--bg:\" + css(PALETTE.bg)",
        "                + \";--text:\" + css(PALETTE.text) + \"}\"",
        "                + \"html,body{margin:0;background:var(--bg);color:var(--text)}\"",
        "                + \"p{font:\" + BASE_SIZE + \"px \" + CSS_FAMILY + \";line-height:\"",
        "                + BASE_LINE_HEIGHT + \";padding:\" + SPACE_24 + \"px}\";",
        "    }",
        "",
        "    private static String css(int color) {",
        "        return String.format(\"#%06x\", color & 0xFFFFFF);",
        "    }",
        "}",
        "",
    ]
    return "\n".join(lines)
