import importlib.util
import os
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


def spoken(text, step=0.4):
    return words(*[(i * step, i * step + 0.35, word) for i, word in enumerate(text.split())])


def test_no_cue_ends_on_an_article_or_preposition_and_no_loose_word():
    cues = subtitles.build(spoken(
        "Eu já trabalho com segurança há muito tempo e eu comecei a trabalhar com segurança de informação "
        "em um banco porque era o que tinha e eu acabei gostando muito da minha área de atuação."
    ))
    for cue in cues:
        assert len(" ".join(cue["lines"])) >= 20
        for line in cue["lines"]:
            assert subtitles._bare(line.split()[-1]) not in {"a", "o", "de", "da", "em", "um", "que", "e", "com"}


def test_lines_are_balanced():
    lines = subtitles.wrap("Esse é o primeiro vídeo do Autonomia Tecnológica,")
    assert abs(len(lines[0]) - len(lines[1])) <= 12


def test_split_tokens_join_and_stutter_leaves():
    cues = subtitles.build(words((0.0, 0.3, " ela"), (0.3, 0.6, " ela"), (0.6, 1.0, " mandou"),
                                 (1.0, 1.3, " um"), (1.3, 1.5, " e"), (1.5, 2.0, " -mail.")))
    assert " ".join(cues[0]["lines"]) == "ela mandou um e-mail."


def test_words_older_than_the_video_are_stale(tmp_path):
    cache, video = tmp_path / "w.json", tmp_path / "v.mp4"
    cache.write_text("[]")
    video.write_text("")
    os.utime(cache, (1, 1))
    assert subtitles.stale(cache, video)
    os.utime(video, (1, 1))
    assert not subtitles.stale(cache, video)
