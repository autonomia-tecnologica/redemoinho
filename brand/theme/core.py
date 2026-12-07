"""Núcleo do gerador de tema: tokens, cor, contraste e escrita.

Este módulo é a única dependência dos geradores de plataforma. Ele carrega e
valida `brand/tokens.json`, converte cor e contraste (WCAG), resolve os nomes
canônicos de token e escreve os arquivos em `brand/dist/`. Gerador de
plataforma só devolve texto/bytes.
"""
from __future__ import annotations

import json
import pathlib
import re
import shutil
import subprocess
import tempfile

BRAND_ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_TOKENS = BRAND_ROOT / "tokens.json"
DEFAULT_SOURCE = BRAND_ROOT / "redemoinho.svg"
DEFAULT_OUT = BRAND_ROOT / "dist"

HEADER = "Gerado por brand/theme/make_theme.py a partir de brand/tokens.json; não editar à mão."

# Seções mínimas de um arquivo de tokens válido.
REQUIRED_SECTIONS = (
    "palette", "ramps", "theme", "type", "space", "radius", "bar",
    "geometry", "motion", "terminal", "platform", "wallpaper",
)

# Nome canônico -> chave do papel no tema escuro. O nome de saída de cada
# plataforma (accent, selected, focus, highlight...) fica no gerador; aqui mora
# só o vocabulário comum. `highlight` é o papel de destaque/foco.
CANONICAL_ROLES = {
    "background": "bg",
    "surface": "surface",
    "text": "text",
    "muted": "muted",
    "line": "line",
    "highlight": "accent",
    "action": "primary",
    "onAction": "onPrimary",
    "success": "ok",
    "warning": "warn",
    "error": "bad",
}
CANONICAL_NAMES = tuple(CANONICAL_ROLES)


def validate_tokens(tokens: dict) -> dict:
    """Confere a forma mínima dos tokens; devolve o próprio dicionário."""
    if not isinstance(tokens, dict):
        raise ValueError("tokens.json deve ser um objeto JSON")
    if tokens.get("version") != 2:
        raise ValueError(f"tokens.json: versão esperada 2 (achei {tokens.get('version')!r})")
    missing = [name for name in REQUIRED_SECTIONS if name not in tokens]
    if missing:
        raise ValueError("tokens.json sem a seção: " + ", ".join(missing))
    for name in ("palette", "theme", "type", "terminal", "platform", "wallpaper"):
        if not isinstance(tokens[name], dict):
            raise ValueError(f"tokens.json: `{name}` deve ser um objeto")
    if not isinstance(tokens["theme"].get("dark"), dict):
        raise ValueError("tokens.json: falta `theme.dark`")
    if not isinstance(tokens["space"], list):
        raise ValueError("tokens.json: `space` deve ser uma lista")
    return tokens


def canonical(tokens: dict, role: str, mode: str = "dark") -> str:
    """Cor do papel canônico no tema (por padrão, o escuro)."""
    try:
        key = CANONICAL_ROLES[role]
    except KeyError as exc:
        raise ValueError(f"papel canônico desconhecido: {role}") from exc
    return tokens["theme"][mode][key]


def load_tokens(path: pathlib.Path = DEFAULT_TOKENS) -> dict:
    return validate_tokens(json.loads(path.read_text(encoding="utf-8")))


def hex_rgb(value: str) -> tuple[int, int, int]:
    raw = value.lstrip("#")
    if len(raw) != 6:
        raise ValueError(f"cor hexadecimal inválida: {value}")
    return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)


def rgb_decimal(value: str) -> str:
    """Formato do esquema de cores do KDE: '8,22,31'."""
    return ",".join(str(channel) for channel in hex_rgb(value))


HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def relative_luminance(value: str) -> float:
    """Luminância relativa WCAG 2.x de #rrggbb (0 a 1)."""
    def linear(channel: int) -> float:
        c = channel / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    red, green, blue = hex_rgb(value)
    return 0.2126 * linear(red) + 0.7152 * linear(green) + 0.0722 * linear(blue)


def rgba_css(value: str, opacity: float) -> str:
    red, green, blue = hex_rgb(value)
    return f"rgba({red}, {green}, {blue}, {opacity:g})"


def mix_hex(first: str, second: str, weight: float) -> str:
    """Mistura duas cores sRGB: `weight` é a fração da segunda (0 a 1)."""
    if not 0 <= weight <= 1:
        raise ValueError(f"peso de mistura fora de 0..1: {weight}")
    channels = (
        round(a + (b - a) * weight)
        for a, b in zip(hex_rgb(first), hex_rgb(second))
    )
    return "#" + "".join(f"{max(0, min(255, channel)):02x}" for channel in channels)


def android_color(value: str) -> str:
    return "#ff" + value.lstrip("#").lower()


def snake_case(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def kebab_case(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower()


# Famílias genéricas do CSS: não são nomes de fonte instaláveis; o Ghostty e o
# Pango querem só os nomes concretos da stack.
GENERIC_FAMILIES = frozenset({
    "monospace", "sans-serif", "serif", "cursive", "fantasy", "system-ui",
    "mono", "ui-monospace", "ui-sans-serif", "inherit",
})


def font_families(family: str) -> list[str]:
    """Nomes concretos de família a partir da stack CSS do token.

    A stack vem pronta para CSS (`"Hack Nerd Font Mono", "Noto Sans Mono",
    "monospace"`); aqui sobram só os nomes reais, sem aspas e sem os genéricos,
    para emissores que pedem um nome por linha (Ghostty) ou sem aspas (Pango).
    """
    names: list[str] = []
    for part in family.split(","):
        name = part.strip().strip("\"'")
        if name and name.lower() not in GENERIC_FAMILIES:
            names.append(name)
    return names


def mono_family(tokens: dict) -> str:
    """Primeiro nome concreto da pilha mono (`type.mono`), sem aspas nem genérico."""
    return font_families(tokens["type"]["mono"])[0]


def ui_family(tokens: dict) -> str:
    """Primeiro nome concreto da pilha de UI (`type.family`), sem aspas nem genérico."""
    return font_families(tokens["type"]["family"])[0]


def mono_font(tokens: dict, size: int | str) -> str:
    """Fonte mono em formato Pango: família do token e tamanho do chamador."""
    return f"{mono_family(tokens)} {size}"


def ui_font(tokens: dict, size: int | str) -> str:
    """Fonte de UI em formato Pango: família do token e tamanho do chamador."""
    return f"{ui_family(tokens)} {size}"


def desktop_size(tokens: dict, role: str) -> int:
    """Tamanho em pontos da escala de desktop (`type.desktop.<role>.size`)."""
    try:
        return tokens["type"]["desktop"][role]["size"]
    except KeyError as exc:
        raise ValueError(f"papel de desktop desconhecido: {role}") from exc


def pt_to_px(points: int) -> int:
    """Ponto tipográfico para pixel CSS na densidade padrão de 96 dpi."""
    return round(points * 96 / 72)


def header(prefix: str, suffix: str = "") -> str:
    return f"{prefix} {HEADER}{suffix}"


def spiral_paths(source: pathlib.Path) -> list[str]:
    """Os dois `d` da espiral em redemoinho.svg (a marca é a fonte)."""
    text = source.read_text(encoding="utf-8")
    paths = re.findall(r'<path\b[^>]*\bd="([^"]+)"', text)
    if len(paths) != 2:
        raise ValueError(f"{source} deve ter os dois braços da espiral (achei {len(paths)})")
    return paths


def write_files(out: pathlib.Path, files: dict[str, str | bytes]) -> list[pathlib.Path]:
    out.mkdir(parents=True, exist_ok=True)
    written: list[pathlib.Path] = []
    for rel, data in files.items():
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, bytes):
            path.write_bytes(data)
        else:
            if not data.endswith("\n"):
                data += "\n"
            path.write_text(data, encoding="utf-8")
        written.append(path)
    return written


def rasterize(svg_text: str, width: int, height: int) -> bytes:
    if shutil.which("rsvg-convert") is None:
        raise RuntimeError("rsvg-convert não encontrado (pacote librsvg)")
    with tempfile.TemporaryDirectory() as tmp:
        source = pathlib.Path(tmp, "wallpaper.svg")
        source.write_text(svg_text, encoding="utf-8")
        proc = subprocess.run(
            ["rsvg-convert", "-w", str(width), "-h", str(height), str(source)],
            capture_output=True,
            check=False,
        )
    if proc.returncode != 0:
        raise RuntimeError(f"rsvg-convert falhou: {proc.stderr.decode(errors='replace')}")
    return proc.stdout


def css_font_family(family: str, fallback: list[str]) -> str:
    """Pilha CSS: nome com espaço entre aspas, o resto solto (`Roboto, sans-serif`)."""
    names = [family, *fallback]
    return ", ".join(f'"{name}"' if " " in name else name for name in names)


def android_font(tokens: dict) -> str:
    """Família Android (`type.android`) numa pilha CSS; única origem da string."""
    spec = tokens["type"]["android"]
    return css_font_family(spec["family"], spec["fallback"])
