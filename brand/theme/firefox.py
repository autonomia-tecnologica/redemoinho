"""Firefox: papel de parede e um userChrome.css curto com as cores da marca.

O Firefox não permite trocar a cor de um tema do picker sem publicar uma
extensão assinada; o caminho simples e permanente é o `userChrome.css`, que
roda por cima do tema escuro nativo e lê as mesmas variáveis que o Firefox usa.
São só as variáveis de cor: nada de reescrever o chrome, token por token.

Gerador puro: devolve texto/bytes e não escreve arquivo.
"""
from __future__ import annotations

from .core import header


def firefox_user_js(tokens: dict) -> str:
    f = tokens["platform"]["firefox"]
    custom = f["customWallpaper"]
    # O nome do arquivo na biblioteca do Firefox carrega o tema e a posição:
    # v1-custom-<tema>-<posição>-<n>-<uuid>.
    theme = custom.split("-")[2]
    prefix = "browser.newtabpage.activity-stream.newtabWallpapers"
    lines = [
        header("//"),
        "",
        "// Papel de parede da nova aba: o mesmo do desktop. O arquivo é copiado pelo",
        "// `redemoinho theme --firefox` para <perfil>/wallpaper/library/ com o nome",
        "// abaixo; o Firefox lê tema e posição do próprio nome.",
        f'user_pref("{prefix}.wallpaper", "{f["wallpaper"]}");',
        f'user_pref("{prefix}.user.enabled", true);',
        f'user_pref("{prefix}.customWallpaper.uuid", "{custom}");',
        f'user_pref("{prefix}.customWallpaper.theme", "{theme}");',
        f'user_pref("{prefix}.customWallpaper.position", "center");',
        "",
        "// O userChrome.css abaixo aplica a paleta Luna por cima do tema escuro.",
        'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);',
        'user_pref("extensions.activeThemeID", "firefox-compact-dark@mozilla.org");',
        'user_pref("browser.theme.content-theme", 0);',
        'user_pref("browser.theme.toolbar-theme", 0);',
        "",
    ]
    return "\n".join(lines)


def firefox_user_chrome(tokens: dict) -> str:
    """Variáveis de chrome do Firefox; a lista é a mesma do tema nativo."""
    dark = tokens["theme"]["dark"]
    selected = tokens["platform"]["gtk"]["dark"]["selected"]
    lines = [
        header("/*"),
        " * Firefox: só as variáveis de cor do chrome, por cima do tema escuro.",
        " * Inclui os tokens novos do Firefox 161/Nova; sem eles o acento do",
        " * sistema (roxo) vaza para abas, foco e botões.",
        " * Copie para <perfil>/chrome/userChrome.css e reinicie o Firefox.",
        " */",
        "",
        ":root {",
        f"  --lwt-accent-color: {dark['bg']};",
        f"  --lwt-accent-color-inactive: {dark['bg']};",
        f"  --lwt-text-color: {dark['text']};",
        f"  --lwt-tab-text: {dark['text']};",
        f"  --lwt-selected-tab-background-color: {dark['primary']};",
        f"  --lwt-tab-line-color: {dark['accent']};",
        f"  --toolbar-bgcolor: {dark['surface']};",
        f"  --toolbar-color: {dark['text']};",
        f"  --toolbarseparator-color: {dark['line']};",
        f"  --tab-selected-bgcolor: {dark['primary']};",
        f"  --tab-selected-textcolor: {selected['text']};",
        f"  --tab-selected-line: {dark['accent']};",
        f"  --tab-hover-background-color: {dark['hover']};",
        f"  --lwt-toolbarbutton-icon-fill: {dark['accent']};",
        f"  --lwt-toolbarbutton-icon-fill-attention: {dark['bad']};",
        f"  --lwt-toolbarbutton-hover-background: {dark['hover']};",
        f"  --lwt-toolbarbutton-active-background: {dark['active']};",
        f"  --lwt-toolbar-field-background-color: {dark['surface']};",
        f"  --lwt-toolbar-field-color: {dark['text']};",
        f"  --lwt-toolbar-field-border-color: {dark['line']};",
        f"  --lwt-toolbar-field-focus: {dark['surface']};",
        f"  --lwt-toolbar-field-focus-color: {dark['text']};",
        f"  --lwt-toolbar-field-focus-border-color: {dark['accent']};",
        f"  --lwt-toolbar-field-highlight: {dark['primary']};",
        f"  --lwt-toolbar-field-highlight-text: {selected['text']};",
        f"  --toolbox-background-color: {dark['bg']};",
        f"  --toolbox-background-color-inactive: {dark['bg']};",
        f"  --toolbox-text-color: {dark['text']};",
        f"  --toolbox-text-color-inactive: {dark['muted']};",
        f"  --toolbar-background-color: {dark['surface']};",
        f"  --toolbar-text-color: {dark['text']};",
        f"  --tab-background-color-selected: {dark['primary']};",
        f"  --tab-text-color-selected: {selected['text']};",
        f"  --tab-line-color: {dark['accent']};",
        f"  --tab-line-selected-color: {dark['accent']};",
        f"  --tab-background-color-hover: {dark['hover']};",
        f"  --tab-border-color-accent: {dark['accent']};",
        f"  --tab-border-color-selected-leading: {dark['accent']};",
        f"  --tab-border-color-selected-trailing: {dark['primary']};",
        "  --tab-box-shadow-selected: none;",
        f"  --toolbarbutton-icon-fill: {dark['accent']};",
        f"  --toolbarbutton-background-color-hover: {dark['hover']};",
        f"  --toolbarbutton-background-color-active: {dark['active']};",
        f"  --toolbarbutton-outline-color: {dark['line']};",
        f"  --toolbarbutton-outline-color-hover: {dark['accent']};",
        f"  --toolbarbutton-outline-color-selected: {dark['accent']};",
        f"  --color-accent-primary: {dark['primary']};",
        f"  --color-accent-primary-hover: {dark['accent']};",
        f"  --color-accent-primary-active: {dark['primary']};",
        f"  --color-accent-primary-selected: {dark['primary']};",
        f"  --color-accent-attention: {dark['bad']};",
        f"  --focus-outline-color: {dark['accent']};",
        f"  --link-color: {dark['accent']};",
        f"  --link-color-hover: {tokens['ramps']['glow']['200']};",
        f"  --link-color-active: {dark['accent']};",
        f"  --arrowpanel-background: {dark['surface']};",
        f"  --arrowpanel-color: {dark['text']};",
        f"  --arrowpanel-border-color: {dark['line']};",
        f"  --panel-background-color: {dark['surface']};",
        f"  --panel-text-color: {dark['text']};",
        f"  --panel-border-color: {dark['line']};",
        f"  --panel-separator-color: {dark['line']};",
        f"  --urlbar-background-color: {dark['surface']};",
        f"  --urlbar-background-color-focus: {dark['surface']};",
        f"  --urlbar-box-background-color: {dark['surface']};",
        f"  --urlbar-box-background-color-hover: {dark['hover']};",
        f"  --urlbar-box-background-color-active: {dark['active']};",
        f"  --urlbar-box-background-color-focus: {dark['surface']};",
        f"  --urlbar-box-text-color: {dark['text']};",
        f"  --urlbar-box-text-color-hover: {dark['text']};",
        f"  --urlbar-box-text-color-active: {dark['text']};",
        f"  --urlbar-box-text-color-focus: {dark['text']};",
        f"  --sidebar-background-color: {dark['bg']};",
        f"  --sidebar-text-color: {dark['text']};",
        f"  --sidebar-border-color: {dark['line']};",
        f"  --sidebar-highlight-background-color: {dark['primary']};",
        f"  --sidebar-highlight-text-color: {selected['text']};",
        f"  --newtab-background-color: {dark['bg']};",
        f"  --newtab-text-primary-color: {dark['text']};",
        f"  --newtab-background-color-secondary: {dark['surface']};",
        f"  --newtab-text-secondary-color: {dark['muted']};",
        f"  --newtab-primary-action-background: {dark['primary']};",
        f"  --newtab-primary-element-text-color: {selected['text']};",
        "}",
        "",
    ]
    return "\n".join(lines)
