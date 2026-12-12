import importlib.util
from pathlib import Path

_path = Path(__file__).resolve().parents[5] / "tools/desktop/redemoinho-cli/teach/post/subtitles.py"
_spec = importlib.util.spec_from_file_location("subtitles", _path)
subtitles = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(subtitles)


def words(*items):
    return [{"start": start, "end": end, "word": word} for start, end, word in items]


def test_build_breaks_on_punctuation():
    cues = subtitles.build(words(
        (0.0, 0.4, " Olá"), (0.4, 0.8, " pessoal,"), (0.8, 1.4, " tudo"),
        (1.4, 1.8, " bem?"), (2.0, 2.4, " Vamos"), (2.4, 2.8, " começar."),
    ))
    assert [cue["lines"] for cue in cues] == [
        ["Olá pessoal, tudo bem?"],
        ["Vamos começar."],
    ]


def test_build_keeps_the_phrase_through_a_pause():
    cues = subtitles.build(words((0.0, 0.5, " antes"), (2.0, 2.5, " depois")))
    assert len(cues) == 1
    assert cues[0]["lines"] == ["antes depois"]


def test_wrap_keeps_two_lines():
    text = "uma frase um pouco maior que precisa quebrar em duas linhas"
    lines = subtitles.wrap(text, 30)
    assert all(len(line) <= 30 for line in lines)
    assert " ".join(lines) == text


def test_check_flags_overlap_line_and_cps():
    cues = [
        {"start": 0.0, "end": 2.0, "lines": ["x" * 45]},
        {"start": 1.5, "end": 2.5, "lines": ["segunda"]},
    ]
    problems = subtitles.check(cues, max_line=42, max_lines=2, max_cps=22)
    assert any("sobrepõe" in p for p in problems)
    assert any("45 caracteres" in p for p in problems)
    assert any("CPS" in p for p in problems)


def test_srt_roundtrip():
    cues = [{"start": 4.034, "end": 6.12, "lines": ["Olá pessoal,", "tudo bem?"]}]
    parsed = subtitles.parse_srt(subtitles.to_srt(cues))
    assert len(parsed) == 1
    assert abs(parsed[0]["start"] - 4.034) < 0.001
    assert parsed[0]["lines"] == ["Olá pessoal,", "tudo bem?"]
