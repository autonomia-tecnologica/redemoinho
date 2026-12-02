"""Firefox: user.js com o papel de parede do desktop na nova aba.

O chrome e o conteúdo seguem o tema nativo do Firefox; o tema é escolhido em
`about:addons` (o Firefox grava o estado em `extensions.json`, não numa pref).
O Redemoinho fixa o papel de parede. Gerador puro: devolve texto/bytes e não
escreve arquivo.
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
        "// abaixo; o Firefox lê tema e posição do próprio nome. O tema do chrome não",
        "// mora aqui: escolha em about:addons > Temas (hoje, Blue).",
        f'user_pref("{prefix}.wallpaper", "{f["wallpaper"]}");',
        f'user_pref("{prefix}.user.enabled", true);',
        f'user_pref("{prefix}.customWallpaper.uuid", "{custom}");',
        f'user_pref("{prefix}.customWallpaper.theme", "{theme}");',
        f'user_pref("{prefix}.customWallpaper.position", "center");',
        "",
    ]
    return "\n".join(lines)
