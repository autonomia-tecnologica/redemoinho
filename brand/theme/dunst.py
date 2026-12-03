"""dunst: config dos toasts do desktop.

Gerador puro: devolve texto/bytes e não escreve arquivo.
"""
from __future__ import annotations

from .core import header, mono_font

def dunst_theme(tokens: dict) -> str:
    """Config do dunst 1.13 para os toasts do desktop (substitui o mako).

    Toda notificação fica presa (timeout 0) até ser fechada: a regra final
    vence o timeout que o app mandar. São 5 visíveis; as demais viram o
    indicador "(N more)" no fim da pilha (`indicate_hidden`) e sobem quando
    uma é fechada. Clique esquerdo abre o app e fecha; clique do meio e
    direito só fecham.
    """
    bar = tokens["platform"]["waybar"]
    font = mono_font(tokens, tokens["platform"]["dunst"]["fontSize"])
    lines = [
        header("#"),
        "# Copie para ~/.config/dunst/dunstrc.",
        "#",
        "# No dunst as regras casam por glob em `summary` (a sintaxe com til é",
        "# do mako, não do dunst). A regra [timeout-never] vale para toda notificação e",
        "# vence o timeout do app: a notificação fica até ser fechada.",
        "",
        "[global]",
        "monitor = 0",
        "follow = mouse",
        "width = 360",
        "height = (0, 120)",
        "origin = top-right",
        "offset = (12, 12)",
        "notification_limit = 5",
        "progress_bar = true",
        "progress_bar_height = 4",
        "progress_bar_frame_width = 1",
        "progress_bar_min_width = 320",
        "progress_bar_max_width = 360",
        "indicate_hidden = yes",
        "transparency = 0",
        "separator_height = 1",
        "padding = 10",
        "horizontal_padding = 12",
        "text_icon_padding = 10",
        "frame_width = 1",
        "gap_size = 6",
        "separator_color = frame",
        "sort = yes",
        "idle_threshold = 0",
        f"font = {font}",
        "markup = full",
        'format = "<b>%s</b>\\n%b"',
        "alignment = left",
        "vertical_alignment = center",
        "show_age_threshold = -1",
        "ellipsize = middle",
        "ignore_newline = no",
        "stack_duplicates = true",
        "hide_duplicate_count = false",
        "show_indicators = yes",
        "icon_position = left",
        "min_icon_size = 22",
        "max_icon_size = 22",
        "enable_recursive_icon_lookup = true",
        "sticky_history = yes",
        "history_length = 20",
        "always_run_script = true",
        "title = Dunst",
        "class = Dunst",
        "corner_radius = 8",
        "ignore_dbusclose = false",
        "mouse_left_click = do_action, close_current",
        "mouse_middle_click = close_current",
        "mouse_right_click = close_current",
        "force_xwayland = false",
        "",
        "[experimental]",
        "per_monitor_dpi = false",
        "",
        "[urgency_low]",
        f'background = "{bar["background"]}"',
        f'foreground = "{bar["muted"]}"',
        f'frame_color = "{bar["separator"]}"',
        f'highlight = "{bar["icon"]}"',
        "timeout = 0",
        "",
        "[urgency_normal]",
        f'background = "{bar["background"]}"',
        f'foreground = "{bar["text"]}"',
        f'frame_color = "{bar["separator"]}"',
        f'highlight = "{bar["icon"]}"',
        "timeout = 0",
        "",
        "[urgency_critical]",
        f'background = "{bar["background"]}"',
        f'foreground = "{bar["focused"]["text"]}"',
        f'frame_color = "{bar["critical"]}"',
        f'highlight = "{bar["critical"]}"',
        "timeout = 0",
        "",
        "# Catch-all: o toast fica preso mesmo quando o app manda um timeout.",
        "[timeout-never]",
        'summary = "*"',
        "override_dbus_timeout = 0",
        "",
    ]
    return "\n".join(lines)
