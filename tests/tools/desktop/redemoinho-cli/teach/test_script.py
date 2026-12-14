"""Roteiro: markdown with blocks (x), topics (x.x), bullets of technical + ELI5, and boxes."""

import sys

import pytest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5] / "tools" / "desktop" / "redemoinho-cli" / "teach"
sys.path.insert(0, str(ROOT))

from teach import script as S  # noqa: E402

LESSON = {
    "stages": [{"id": "exemplo", "preset": "exemplo"}],
    "assets": ["anim:exemplo"],
}

OK = """# 1. Bloco
## 1.1. Tópico
- Frase técnica.
  ELI5: Frase simples.
> Mídias: anim:exemplo (nota)
> Lembrar: 1949
"""


def parse(text, lesson=LESSON):
    return S.parse(text, lesson)


def test_valid_script_parses_into_blocks_topics_and_boxes():
    blocks, errors, _ = parse(OK)
    assert errors == []
    sec = blocks[0]["sections"][0]
    assert sec["bullets"] == [{"tech": "Frase técnica.", "eli5": "Frase simples."}]
    assert [c["kind"] for c in sec["callouts"]] == ["media", "remember"]


def test_bullet_without_eli5_is_fine():
    _, errors, _ = parse("# 1. B\n## 1.1. T\n- Só técnica.\n")
    assert not any("ELI5" in e for e in errors)


def test_media_box_must_come_after_the_bullets():
    text = "# 1. B\n## 1.1. T\n> Mídias: anim:exemplo\n- A.\n  ELI5: B.\n"
    _, errors, _ = parse(text)
    assert any("depois de uma caixa" in e for e in errors)


def test_unknown_animation_is_an_error():
    _, errors, _ = parse("# 1. B\n## 1.1. T\n- A.\n  ELI5: B.\n> Mídias: anim:nao-existe\n")
    assert any("desconhecida" in e for e in errors)


def test_numbering_must_be_sequential():
    _, errors, _ = parse("# 1. B\n## 1.2. T\n- A.\n  ELI5: B.\n")
    assert any("esperava 1.1" in e for e in errors)
    _, errors, _ = parse("# 2. B\n## 2.1. T\n- A.\n  ELI5: B.\n")
    assert any("esperava 1" in e for e in errors)


def test_no_nested_bullets_and_no_loose_prose():
    _, errors, _ = parse("# 1. B\n## 1.1. T\n- A.\n  ELI5: B.\n  - filho\n")
    assert any("aninhado" in e for e in errors)
    _, errors, _ = parse("# 1. B\n## 1.1. T\nprosa solta\n")
    assert any("prosa" in e for e in errors)


def test_block_level_box_goes_under_the_block_heading():
    blocks, errors, _ = parse("# 1. B\n> Mídias: anim:exemplo\n## 1.1. T\n- A.\n  ELI5: B.\n")
    assert errors == []
    assert blocks[0]["callouts"][0]["kind"] == "media"


def test_html_keeps_boxes_out_of_the_bullets():
    blocks, _, _ = parse(OK)
    page = S.render_html(blocks, {"title": "T", "duration": "10 min", "interludes": ["Bloco"]})
    assert page.index("ELI5") < page.index("Mídias neste assunto")
    assert "interlúdio" in page and "sans-serif" in page


def test_the_real_lesson_script_is_valid():
    path = ROOT.parents[3] / "instance" / "teach" / "lessons" / "aleatoriedade" / "script.md"
    if not path.is_file():
        pytest.skip("the lessons live in instance/, which a public checkout does not have")
    errors, _, stats = S.check_text(path)
    assert errors == []
    assert [m[0] for m in stats["media"]] == ["1.5", "1.7"]


def test_study_guide_renders_with_the_same_look():
    page = S.render_study_html(
        "# Estudo\n\n## 1.1 A\n\nTexto **[confirmar x]**\n\n| a | b |\n|---|---|\n| 1 | 2 |\n",
        {"title": "T"},
    )
    assert "<table>" in page and 'class="todo"' in page and "Quicksand" in page


def test_print_palette_is_dark_enough_for_black_and_white():
    # lines and text must not be pale lavender: anything printed as a rule or border is a dark purple
    for pale in ("#ddd6fe", "#c4b5fd", "#fcd34d"):
        assert pale not in S.CSS and pale not in S.STUDY_CSS


def test_resolve_path_pela_lesson(tmp_path, monkeypatch):
    from teach import config, script as script_doc

    pasta = tmp_path / "aleatoriedade"
    pasta.mkdir()
    (pasta / "lesson.json").write_text('{"id": "aleatoriedade", "title": "Aleatoriedade"}', encoding="utf-8")
    (pasta / "script.md").write_text("# 1. B\n", encoding="utf-8")
    monkeypatch.setattr(config, "scripts_dir", lambda cfg=None: tmp_path)
    assert script_doc.resolve_path("aleatoriedade") == pasta / "script.md"
    assert script_doc.resolve_path("Aleatoriedade") == pasta / "script.md"


def test_open_uses_the_default_browser_not_the_pdf_handler(monkeypatch, tmp_path):
    """`script open` abre no navegador padrão; o xdg-open abriria no dono do PDF (o Chromium aqui)."""
    from types import SimpleNamespace

    calls = []
    monkeypatch.setattr(S.subprocess, "run",
                        lambda *a, **k: SimpleNamespace(stdout="firefox.desktop\n"))
    monkeypatch.setattr(S.shutil, "which",
                        lambda name: "/usr/bin/gtk-launch" if name == "gtk-launch" else None)
    monkeypatch.setattr(S.subprocess, "Popen", lambda argv, **k: calls.append(argv))
    pdf = tmp_path / "roteiro.pdf"
    pdf.write_text("x")
    assert S.open_in_default_browser(pdf) is True
    assert calls == [["/usr/bin/gtk-launch", "firefox.desktop", pdf.resolve().as_uri()]]
