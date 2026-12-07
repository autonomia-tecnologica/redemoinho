"""O front (static/app.js): monta a lista a partir do JSON sem HTML cru. Rodar: pytest ansible/files/vps/host/apps"""

from __future__ import annotations

from pathlib import Path

STATIC = Path(__file__).resolve().parent / "static"
SCRIPT = (STATIC / "app.js").read_text(encoding="utf-8")
HTML = (STATIC / "index.html").read_text(encoding="utf-8")
CSS = (STATIC / "app.css").read_text(encoding="utf-8")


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


def test_search_field_has_the_inline_decorative_magnifier():
    assert '<div class="search-field">' in HTML
    assert '<svg class="search-icon"' in HTML
    assert 'aria-hidden="true"' in HTML and 'focusable="false"' in HTML
    assert 'viewBox="0 0 24 24"' in HTML
    assert '<circle cx="11" cy="11" r="7"></circle>' in HTML
    assert '<path d="m16.5 16.5 4.5 4.5"></path>' in HTML
    # a busca continua no mesmo input, com rótulo e sem depender do desenho
    assert '<input id="busca" class="search" type="search"' in HTML
    assert '<label class="sr-only" for="busca">Buscar aplicações</label>' in HTML


def test_row_icon_is_chosen_by_href_and_is_decorative():
    assert r'el("span", /^https:\/\//.test(href) ? "go go-external" : "go go-app")' in SCRIPT
    assert 'icon.setAttribute("aria-hidden", "true");' in SCRIPT
    assert "link.appendChild(rowIcon(a.href));" in SCRIPT


def test_css_paints_the_ui_icons_with_the_support_color():
    assert 'mask-image: url("/icons/ui/external-link.svg");' in CSS
    assert 'mask-image: url("/icons/ui/chevron-right.svg");' in CSS
    assert "-webkit-mask-image: url(\"/icons/ui/external-link.svg\");" in CSS
    assert "background-color: currentColor" in CSS
    assert ".search-field { position: relative; }" in CSS
    assert "padding: 0 16px 0 44px;" in CSS
    assert ".search-icon {" in CSS and "pointer-events: none" in CSS
