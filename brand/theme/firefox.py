"""Firefox: user.js com o papel de parede nativo da nova aba.

O chrome e o conteúdo seguem o tema nativo do Firefox; o tema é escolhido em
`about:addons` (o Firefox grava o estado em `extensions.json`, não numa pref).
O Redemoinho só fixa o papel de parede. Gerador puro: devolve texto/bytes e não
escreve arquivo.
"""
from __future__ import annotations

from .core import header


def firefox_user_js(tokens: dict) -> str:
    f = tokens["platform"]["firefox"]
    lines = [
        header("//"),
        "",
        "// Papel de parede nativo da nova aba. O id é do próprio Firefox",
        "// (ex.: dark-blue, blue, custom). Mudar aqui e reiniciar o Firefox,",
        "// ou trocar na engrenagem da nova aba. O tema do chrome não mora",
        "// aqui: escolha em about:addons > Temas.",
        f'user_pref("browser.newtabpage.activity-stream.newtabWallpapers.wallpaper", "{f["wallpaper"]}");',
        'user_pref("browser.newtabpage.activity-stream.newtabWallpapers.user.enabled", true);',
        "",
    ]
    return "\n".join(lines)
