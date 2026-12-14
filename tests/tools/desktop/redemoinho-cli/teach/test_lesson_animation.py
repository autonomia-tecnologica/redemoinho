"""Lesson-owned animation presets live in the instance lesson folder, not in the repo."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5] / "tools" / "desktop" / "redemoinho-cli" / "teach"
sys.path.insert(0, str(ROOT))

from teach import media  # noqa: E402
from teach import script  # noqa: E402
from teach.web import ANIM, Handler  # noqa: E402

LESSON = {
    "id": "aleatoriedade",
    "stages": [
        {"id": "moeda", "label": "sorteio de moeda", "preset": "coin-flip"},
    ],
    "assets": ["anim:moeda"],
}


def test_repository_has_no_built_in_animation():
    assert media.animations() == []
    assert media.animations({}) == []
    assert not media.is_animation("anim:example")


def test_lesson_animation_comes_from_the_lesson(tmp_path):
    items = media.slides(tmp_path, {".png"}, LESSON)
    names = [item["name"] for item in items]
    assert names == ["anim:moeda"]
    custom = items[-1]
    assert custom["label"] == "sorteio de moeda"
    assert custom["url"] == "/anim/stage.html?preset=coin-flip&stage=moeda"
    assert media.is_animation("anim:moeda", LESSON)
    assert not media.is_animation("anim:moeda")


def test_unknown_or_malformed_lesson_animation_is_ignored():
    bad = {
        "stages": [{"id": "x", "preset": "../evil"}, {"id": "y"}],
        "assets": ["anim:x", "anim:y", "anim:missing", "anim:../x"],
    }
    names = [item["name"] for item in media.animations(bad)]
    assert names == []


def test_script_check_accepts_a_lesson_animation_only_in_that_lesson(tmp_path):
    folder = tmp_path / "aleatoriedade"
    folder.mkdir()
    (folder / "lesson.json").write_text(
        '{"id": "aleatoriedade", "stages": [{"id": "moeda", "preset": "coin-flip"}],'
        ' "assets": ["anim:moeda"]}',
        encoding="utf-8",
    )
    text = "# 1. B\n## 1.1. T\n- A.\n  ELI5: B.\n> Mídias: anim:moeda\n"
    path = folder / "script.md"
    path.write_text(text, encoding="utf-8")
    errors, _, _ = script.check_text(path)
    assert errors == []
    _, errors, _ = script.parse(text)
    assert any("desconhecida" in error for error in errors)


def test_anim_route_falls_back_to_the_active_lesson_anim_folder(tmp_path):
    preset = tmp_path / "anim" / "presets" / "coin-flip.js"
    preset.parent.mkdir(parents=True)
    preset.write_text("export const duration = 1;\n", encoding="utf-8")

    class Shared:
        def lesson_folder(self):
            return tmp_path

    handler = object.__new__(Handler)
    handler.shared = Shared()
    sent = []
    handler._file = lambda path: sent.append(("file", path))
    handler._json = lambda code, data: sent.append(("json", code, data))

    handler._anim("presets/coin-flip.js")
    assert sent[-1] == ("file", preset.resolve())

    handler._anim("stage.html")
    assert sent[-1] == ("file", (ANIM / "stage.html").resolve())

    handler._anim("../outside.js")
    assert sent[-1][0] == "json" and sent[-1][1] == 403
