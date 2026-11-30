"""O front (static/app.js): monta a lista a partir do JSON sem HTML cru. Rodar: pytest hosts/vps/host/apps"""

from __future__ import annotations

from pathlib import Path

STATIC = Path(__file__).resolve().parent / "static"
SCRIPT = (STATIC / "app.js").read_text(encoding="utf-8")


def test_front_reads_the_api_and_keeps_last_list():
    assert 'var API = "/api/apps";' in SCRIPT
    assert "localStorage.setItem(CACHE_KEY" in SCRIPT and "readCache()" in SCRIPT


def test_front_never_builds_html_from_data():
    # texto do JSON entra só por textContent/atributos: nada de innerHTML, insertAdjacentHTML ou eval
    for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert bad not in SCRIPT, bad
    assert "textContent" in SCRIPT


def test_front_links_https_and_redemoinho_only_on_android():
    assert "/^https:\\/\\//.test(href)" in SCRIPT
    assert "IS_ANDROID && /^redemoinho:\\/\\/[a-z0-9-]+$/.test(href)" in SCRIPT
    assert "/Android/i.test(navigator.userAgent)" in SCRIPT
    assert "typeof a.href === \"string\" && isAppLink(a.href)" in SCRIPT


def test_front_falls_back_to_name_and_hides_empty_description():
    assert "var label = text(a.label) || name;" in SCRIPT
    assert 'if (desc) { body.appendChild(el("span", "sub", desc)); }' in SCRIPT


def test_enter_opens_highlighted_or_first_visible():
    enter = SCRIPT.split('event.key === "Enter"', 1)[1].split('} else if (event.key === "Escape")', 1)[0]
    assert "current !== -1 ? current : visibleIndexes()[0]" in enter
    assert "target !== undefined" in enter
    assert 'window.location.assign(links[target].getAttribute("href"))' in enter


def test_front_uses_the_service_icon_and_falls_back_to_the_letter():
    assert 'img.src = "/icons/" + iconName + ".svg";' in SCRIPT
    assert "img.width = 40;" in SCRIPT and "img.height = 40;" in SCRIPT
    assert 'img.loading = "lazy";' in SCRIPT
    assert "icon.textContent = \"\";" in SCRIPT
    assert "img.remove();" in SCRIPT and "icon.textContent = letter;" in SCRIPT
