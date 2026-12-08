"""yazi: tema TOML do esquema 26.x.

Gerador puro: devolve texto/bytes e não escreve arquivo.
"""
from __future__ import annotations

from .core import header

def toml_style(*, fg: str | None = None, bg: str | None = None,
               bold: bool | None = None, underline: bool | None = None) -> str:
    """Tabela inline do tema do yazi: { fg = "#...", bg = "#...", bold = true }."""
    parts: list[str] = []
    if fg is not None:
        parts.append(f'fg = "{fg}"')
    if bg is not None:
        parts.append(f'bg = "{bg}"')
    if bold is not None:
        parts.append(f"bold = {'true' if bold else 'false'}")
    if underline is not None:
        parts.append(f"underline = {'true' if underline else 'false'}")
    return "{ " + ", ".join(parts) + " }"


def toml_rule(color: str, *, url: str | None = None, mime: str | None = None) -> str:
    selector = f'url = "{url}"' if url is not None else f'mime = "{mime}"'
    return f'    {{ {selector}, fg = "{color}" }},'


def yazi_theme(tokens: dict) -> str:
    """Tema do yazi 26.x no esquema `theme.toml`.

    Em yazi 26.x o antigo `[manager]` virou `[mgr]` e a lista de escolha é
    `[pick]`; o arquivo segue esses nomes para o yazi aceitar o tema.
    """
    dark = tokens["theme"]["dark"]
    term = tokens["terminal"]
    bg = term["bg"]
    text = term["fg"]
    surface = dark["surface"]
    muted = dark["muted"]
    line = dark["line"]
    accent = dark["accent"]
    on_accent = dark["onAccent"]
    primary = dark["primary"]
    hover = dark["hover"]
    ok = dark["ok"]
    warn = dark["warn"]
    bad = dark["bad"]
    lines = [
        header("#"),
        "# Tema do yazi 26.x; copie para ~/.config/yazi/theme.toml.",
        "",
        "[app]",
        f"overall = {toml_style(bg=bg)}",
        "",
        "[mgr]",
        f"cwd = {toml_style(fg=accent)}",
        f"find_keyword = {toml_style(fg=warn, bg=hover, bold=True)}",
        f"find_position = {toml_style(fg=on_accent, bg=warn, bold=True)}",
        f"symlink_target = {toml_style(fg=accent)}",
        f"marker_copied = {toml_style(fg=on_accent, bg=ok)}",
        f"marker_cut = {toml_style(fg=on_accent, bg=bad)}",
        f"marker_marked = {toml_style(fg=on_accent, bg=accent)}",
        f"marker_selected = {toml_style(fg=on_accent, bg=primary)}",
        f"count_copied = {toml_style(fg=on_accent, bg=ok)}",
        f"count_cut = {toml_style(fg=on_accent, bg=bad)}",
        f"count_selected = {toml_style(fg=on_accent, bg=primary)}",
        'border_symbol = "│"',
        f"border_style = {toml_style(fg=line)}",
        "",
        "[tabs]",
        f"active = {toml_style(fg=on_accent, bg=accent, bold=True)}",
        f"inactive = {toml_style(fg=muted, bg=surface)}",
        'sep_inner = { open = "|", close = "|" }',
        'sep_outer = { open = "", close = "" }',
        "",
        "[mode]",
        f"normal_main = {toml_style(fg=on_accent, bg=accent, bold=True)}",
        f"normal_alt = {toml_style(fg=text, bg=line)}",
        f"select_main = {toml_style(fg=on_accent, bg=warn, bold=True)}",
        f"select_alt = {toml_style(fg=text, bg=line)}",
        f"unset_main = {toml_style(fg=on_accent, bg=bad, bold=True)}",
        f"unset_alt = {toml_style(fg=text, bg=line)}",
        "",
        "[status]",
        f"overall = {toml_style(fg=text, bg=bg)}",
        'sep_left = { open = "", close = "" }',
        'sep_right = { open = "", close = "" }',
        f"perm_type = {toml_style(fg=accent)}",
        f"perm_read = {toml_style(fg=ok)}",
        f"perm_write = {toml_style(fg=warn)}",
        f"perm_exec = {toml_style(fg=bad)}",
        f"perm_sep = {toml_style(fg=line)}",
        f"progress_label = {toml_style(fg=text, bold=True)}",
        f"progress_normal = {toml_style(fg=primary, bg=surface)}",
        f"progress_error = {toml_style(fg=bad, bg=surface)}",
        "",
        "[pick]",
        f"border = {toml_style(fg=line)}",
        f"active = {toml_style(fg=on_accent, bg=primary)}",
        f"inactive = {toml_style(fg=text, bg=surface)}",
        "",
        "[input]",
        f"border = {toml_style(fg=accent)}",
        f"title = {toml_style(fg=text)}",
        f"value = {toml_style(fg=text)}",
        f"selected = {toml_style(fg=on_accent, bg=primary)}",
        "",
        "[notify]",
        f"title_info = {toml_style(fg=accent)}",
        f"title_warn = {toml_style(fg=warn)}",
        f"title_error = {toml_style(fg=bad)}",
        "",
        "[filetype]",
        "rules = [",
        toml_rule(accent, url="*/"),
        toml_rule(ok, mime="image/*"),
        toml_rule(warn, mime="video/*"),
        toml_rule(warn, mime="audio/*"),
        toml_rule(bad, mime="application/zip"),
        toml_rule(bad, mime="application/gzip"),
        toml_rule(bad, mime="application/x-tar"),
        toml_rule(bad, mime="application/x-bzip2"),
        toml_rule(bad, mime="application/x-7z-compressed"),
        toml_rule(bad, mime="application/x-rar"),
        toml_rule(bad, mime="application/pdf"),
        toml_rule(text, mime="text/*"),
        toml_rule(muted, url="*"),
        "]",
        "",
    ]
    return "\n".join(lines)
