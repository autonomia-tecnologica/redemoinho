"""Waybar: CSS da barra compacta.

Gerador puro: devolve texto/bytes e não escreve arquivo.
"""
from __future__ import annotations

from .core import desktop_size, header, pt_to_px, ui_family

def waybar_style(tokens: dict) -> str:
    bar = tokens["platform"]["waybar"]
    focused = bar["focused"]
    urgent = bar["urgent"]
    padding = f"0 {bar['padding']}px"
    family = f'"{ui_family(tokens)}"'
    size = pt_to_px(desktop_size(tokens, "bar"))
    lines = [
        header("/*"),
        " * Barra da Waybar compacta, na mesma tipografia de leitura do sistema.",
        f" * Fonte {family} {size}px e um padding horizontal só",
        " * (token platform.waybar.padding); barras em cima e embaixo (config.jsonc e",
        " * top.jsonc).",
        " */",
        "",
        "* {",
        f"    font-family: {family};",
        f"    font-size: {size}px;",
        "    border: none;",
        "    border-radius: 0;",
        "    min-height: 0;",
        "    margin: 0;",
        "    padding: 0;",
        "}",
        f"window#waybar {{ background: {bar['background']}; color: {bar['text']}; min-height: {bar['height']}px; }}",
        "",
        "/* Um padding horizontal só (token platform.waybar.padding) e nenhum",
        "   vertical: a altura da barra centraliza o texto sozinha. */",
        "#workspaces button,",
        "#mode,",
        "#image,",
        "#custom-terminal,",
        "#custom-browser,",
        "#custom-email,",
        "#custom-files,",
        "#custom-disk,",
        "#custom-disk-removable,",
        "#custom-memory,",
        "#custom-cpu,",
        "#custom-temp,",
        "#network,",
        "#pulseaudio,",
        "#tray,",
        "#clock,",
        f"#custom-power {{ padding: {padding}; }}",
        "",
        "/* O vermelho é aplicado por disco no span do módulo (waybar-disks); não há",
        "   regra #custom-disk.critical para não pintar o pendrive junto. */",
        f"#workspaces button {{ min-width: 0; color: {bar['muted']}; background: {bar['background']}; }}",
        f"#workspaces button.focused {{ background: {focused['background']}; color: {focused['text']}; }}",
        f"#workspaces button.urgent {{ background: {urgent['background']}; color: {urgent['text']}; }}",
        f"#mode {{ background: {bar['critical']}; color: {urgent['text']}; }}",
        "",
        "/* Ícones: terminal, Firefox, Thunderbird, arquivos e rede no mesmo glifo",
        "   da barra, na cor de ícone do token. */",
        f"#custom-terminal, #custom-browser, #custom-email, #custom-files, #network {{ color: {bar['icon']}; }}",
        "",
        "/* Módulos só de ícone (incluindo o botão de desligar e a rede) usam a",
        "   fonte de ícone (platform.waybar.iconFamily) no tamanho iconSize; o texto",
        "   de status segue na fonte de UI e na escala do desktop. */",
        f"#custom-terminal, #custom-browser, #custom-email, #custom-files, #custom-power, #network {{ font-family: {bar['iconFamily']}; font-size: {bar['iconSize']}px; }}",
        "",
        "#clock { font-feature-settings: \"tnum\"; font-weight: bold; }",
        "",
        "/* Barra superior: caminho da janela focada (waybar-pwd). */",
        f"window#waybar.top {{ border-bottom: 1px solid {bar['separator']}; }}",
        "#custom-pwd { padding: 0 10px; }",
        "#custom-pwd.empty { padding: 0; }",
        "",
    ]
    return "\n".join(lines)
