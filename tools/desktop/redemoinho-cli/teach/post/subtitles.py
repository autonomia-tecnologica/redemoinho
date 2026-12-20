#!/usr/bin/env python3
"""Subtitles: transcribe with faster-whisper and build the SRT deterministically.

The audio becomes timed words, then words become cues under fixed limits (duration, characters
per line, CPS). `check` validates any SRT; the translation is reviewed outside the code (the AI
session), because it is not deterministic.

    python3 post/subtitles.py transcribe video.mp4 words.json --python VENV/bin/python --model models/faster-whisper-medium
    python3 post/subtitles.py build words.json out.pt-BR.srt
    python3 post/subtitles.py check out.pt-BR.srt
    python3 post/subtitles.py make video.mp4 out.pt-BR.srt --python ... --model ...
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

MAX_LINE = 42       # characters per line
MAX_LINES = 2       # lines per cue
MAX_DUR = 6.0       # seconds per cue
MAX_GAP = 1.0       # a pause longer than this starts a new cue
MAX_CPS = 20        # characters per second (pt-BR, Netflix adult)
MIN_DUR = 0.8

TRANSCRIBE = r"""
import json
import sys
from faster_whisper import WhisperModel

model_path, video, out = sys.argv[1:4]
model = WhisperModel(model_path, device="cpu", compute_type="int8")
segments, _ = model.transcribe(video, language="pt", word_timestamps=True, vad_filter=True)
words = [{"start": w.start, "end": w.end, "word": w.word} for s in segments for w in s.words]
with open(out, "w", encoding="utf-8") as handle:
    json.dump(words, handle, ensure_ascii=False)
print(len(words))
"""


def run(cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True)


def load_words(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def transcribe(video, out, python, model):
    """Run faster-whisper in the interpreter that has it and write the words JSON."""
    result = run([python, "-c", TRANSCRIBE, str(model), str(video), str(out)])
    return int((result.stdout or "0").strip() or 0)


# palavras que não fecham linha nem cartão: ficam com o que vem depois
WEAK = frozenset(("a o as os um uma uns umas de do da dos das em no na nos nas por para pra com sem e ou que se "
                  "mas como eu tu ele ela nós eles elas meu minha seu sua esse essa este esta isso muito mais "
                  "já não nem vai vou tem ter é foi ao à aos às pelo pela quando porque então").split())
# começo de oração: bom lugar para quebrar quando não há pontuação
OPENERS = frozenset("e mas porque que então quando se ou como onde para pra só aí".split())


def _bare(word):
    return word.lower().strip(".,;:!?…\"'“”")


def stale(words_path, video):
    """Palavras mais velhas que o vídeo são de outro corte: o tempo delas não vale."""
    return not words_path.exists() or words_path.stat().st_mtime < Path(video).stat().st_mtime


def _name(first, second):
    """Duas maiúsculas seguidas são um nome ("Linus Torvalds"): não se separam."""
    return first[:1].isupper() and first[-1] not in ",;:.!?" and second[:1].isupper()


def wrap(text, max_line=MAX_LINE):
    """Linhas do cartão. Em duas linhas, escolhe a quebra equilibrada, de preferência na pontuação e nunca
    depois de artigo ou preposição; texto que não cabe em duas sai guloso, para o chamador recusar."""
    words = text.split()
    if len(text) <= max_line or len(words) < 2:
        return [text] if text else []
    options = []
    for cut in range(1, len(words)):
        first, second = " ".join(words[:cut]), " ".join(words[cut:])
        if len(first) <= max_line and len(second) <= max_line:
            cost = abs(len(first) - len(second))
            cost += 25 if _bare(words[cut - 1]) in WEAK else 0
            cost += 25 if _name(words[cut - 1], words[cut]) else 0
            cost -= 12 if words[cut - 1][-1] in ",;:.!?" else 0
            options.append((cost, cut, [first, second]))
    if options:
        return min(options)[2]
    lines, current = [], words[0]
    for word in words[1:]:
        if len(current) + 1 + len(word) <= max_line:
            current += " " + word
        else:
            lines.append(current)
            current = word
    return lines + [current]


def _text(chunk):
    return " ".join(item["word"] for item in chunk)


def _fits(chunk, max_line, max_lines):
    return len(wrap(_text(chunk), max_line)) <= max_lines


def _sentences(words):
    """Words grouped up to the terminal punctuation; a sentence is the unit that gets split.

    Pedaços como "-mail" e ".com" voltam para a palavra anterior, e a repetição de um artigo ou pronome
    ("ela ela") sai."""
    sentences, current = [], []
    for item in words:
        text = item["word"].strip()
        if not text:
            continue
        if current and len(text) > 1 and text[0] in "-.":
            current[-1].update(word=current[-1]["word"] + text, end=item["end"])
        elif current and text.lower() == current[-1]["word"].lower() and text.lower() in WEAK:
            current[-1]["end"] = item["end"]
            continue
        else:
            current.append({"word": text, "start": item["start"], "end": item["end"]})
        if current[-1]["word"][-1] in ".!?":
            sentences.append(current)
            current = []
    if current:
        sentences.append(current)
    return sentences


def _break_cost(sentence, cut):
    """Quanto custa terminar um cartão antes de sentence[cut]."""
    if cut == len(sentence):
        return 0
    last, following = sentence[cut - 1], sentence[cut]
    if last["word"][-1] in ",;:":
        cost = 0
    elif _bare(following["word"]) in OPENERS:
        cost = 25
    else:
        cost = 60
    if _bare(last["word"]) in WEAK and last["word"][-1] not in ",;:":
        cost += 80
    if _name(last["word"], following["word"]):
        cost += 80
    if following["start"] - last["end"] >= 0.4:
        cost -= 20
    return cost


def _split(sentence, max_line, max_lines, max_dur, max_cps):
    """Divide a frase em cartões pelo menor custo total (programação dinâmica, sem sorteio)."""
    best = [(0, 0)] + [(float("inf"), 0)] * len(sentence)
    for end in range(1, len(sentence) + 1):
        for start in range(end - 1, -1, -1):
            chunk = sentence[start:end]
            span = chunk[-1]["end"] - chunk[0]["start"]
            if len(chunk) > 1 and (not _fits(chunk, max_line, max_lines) or span > max_dur):
                break
            length = len(_text(chunk))
            cost = 30 + _break_cost(sentence, end)
            if length < 30 and len(chunk) < len(sentence):
                cost += (30 - length) * 4  # fragmento solto
            until = sentence[end]["start"] if end < len(sentence) else chunk[-1]["end"] + 1.0
            speed = length / max(until - chunk[0]["start"], 0.1)
            cost += max(0.0, speed - max_cps) * 6
            if best[start][0] + cost < best[end][0]:
                best[end] = (best[start][0] + cost, start)
    chunks, end = [], len(sentence)
    while end:
        start = best[end][1]
        chunks.append(sentence[start:end])
        end = start
    return chunks[::-1]


def _breathe(cues, max_dur, max_cps, max_lag=0.8):
    """Dá tempo de leitura: usa o silêncio em volta e, se faltar, a folga do cartão vizinho (até max_lag)."""
    def need(cue):
        return min(max_dur, max(MIN_DUR, len(" ".join(cue["lines"])) / (max_cps - 0.1)))

    for index, cue in enumerate(cues):
        limit = cues[index + 1]["start"] - 0.001 if index + 1 < len(cues) else cue["start"] + need(cue)
        cue["end"] = min(max(cue["end"], cue["start"] + need(cue)), max(limit, cue["end"]), cue["start"] + max_dur)
        floor = cues[index - 1]["end"] + 0.001 if index else 0.0
        missing = need(cue) - (cue["end"] - cue["start"])
        if missing > 0:
            cue["start"] = max(min(floor, cue["start"]), cue["start"] - missing)
    for _ in range(3):
        for index, cue in enumerate(cues):
            for other in (index + 1, index - 1):
                missing = need(cue) - (cue["end"] - cue["start"])
                if missing <= 0 or not 0 <= other < len(cues):
                    continue
                near = cues[other]
                take = min(missing, near["end"] - near["start"] - need(near), max_lag,
                           max_dur - (cue["end"] - cue["start"]))
                if take <= 0:
                    continue
                if other > index:
                    near["start"] += take
                    cue["end"] = near["start"] - 0.001
                else:
                    near["end"] -= take
                    cue["start"] = near["end"] + 0.001
    return cues


def build(words, max_line=MAX_LINE, max_lines=MAX_LINES, max_dur=MAX_DUR, max_cps=MAX_CPS):
    """Cartões de legenda de filme: até duas linhas equilibradas, quebra na pontuação ou no começo de uma
    oração, sem fragmento solto e sem terminar em artigo ou preposição.

    The pause is not a boundary: a phrase keeps its words together even through a breath."""
    cues = []
    for sentence in _sentences(words):
        for chunk in _split(sentence, max_line, max_lines, max_dur, max_cps):
            end = min(chunk[-1]["end"], chunk[0]["start"] + max_dur)
            cues.append({"start": chunk[0]["start"], "end": end, "lines": wrap(_text(chunk), max_line)})
    return _breathe(fix_short(cues, max_line, max_lines), max_dur, max_cps)


def fix_short(cues, max_line=MAX_LINE, max_lines=MAX_LINES, min_dur=MIN_DUR):
    """A cue shorter than min_dur merges with a neighbor or gets its end extended."""
    fixed, index = [], 0
    while index < len(cues):
        cue = cues[index]
        duration = cue["end"] - cue["start"]
        if duration < min_dur - 0.01:
            previous = fixed[-1] if fixed else None
            following = cues[index + 1] if index + 1 < len(cues) else None
            if previous and cue["start"] - previous["end"] <= 0.2:
                merged = wrap(" ".join(previous["lines"] + cue["lines"]), max_line)
                if len(merged) <= max_lines:
                    previous["end"] = cue["end"]
                    previous["lines"] = merged
                    index += 1
                    continue
            if following and following["start"] - cue["end"] <= 0.2:
                merged = wrap(" ".join(cue["lines"] + following["lines"]), max_line)
                if len(merged) <= max_lines:
                    cue["end"] = following["end"]
                    cue["lines"] = merged
                    fixed.append(cue)
                    index += 2
                    continue
            limit = following["start"] - 0.001 if following else cue["start"] + min_dur
            cue["end"] = min(cue["start"] + min_dur, limit) if limit > cue["start"] else cue["end"]
        fixed.append(cue)
        index += 1
    return fixed


def srt_time(seconds):
    millis = int(round(seconds * 1000))
    hours, rest = divmod(millis, 3600_000)
    minutes, rest = divmod(rest, 60_000)
    secs, ms = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def to_srt(cues):
    blocks = []
    for index, cue in enumerate(cues, 1):
        blocks.append(f"{index}\n{srt_time(cue['start'])} --> {srt_time(cue['end'])}\n"
                      + "\n".join(cue["lines"]))
    return "\n\n".join(blocks) + "\n"


TIME = re.compile(r"(\d\d):(\d\d):(\d\d)[,.](\d\d\d)\s*-->\s*(\d\d):(\d\d):(\d\d)[,.](\d\d\d)")


def parse_srt(text):
    cues = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.splitlines()
        if len(lines) < 2:
            continue
        match = TIME.search(lines[1])
        if not match:
            continue
        numbers = [int(x) for x in match.groups()]
        start = numbers[0] * 3600 + numbers[1] * 60 + numbers[2] + numbers[3] / 1000
        end = numbers[4] * 3600 + numbers[5] * 60 + numbers[6] + numbers[7] / 1000
        cues.append({"start": start, "end": end, "lines": lines[2:]})
    return cues


def check(cues, max_line=MAX_LINE, max_lines=MAX_LINES, max_cps=MAX_CPS):
    """Deterministic problems: timing, overlap, line length, CPS and empty text."""
    problems = []
    previous_end = 0.0
    for index, cue in enumerate(cues, 1):
        text = " ".join(cue["lines"]).strip()
        duration = cue["end"] - cue["start"]
        if not text:
            problems.append(f"{index}: cue vazio")
        if duration <= 0:
            problems.append(f"{index}: duração {duration:.3f}s")
        elif duration < MIN_DUR - 0.01:
            problems.append(f"{index}: curto demais ({duration:.2f}s)")
        if duration > MAX_DUR + 0.1:
            problems.append(f"{index}: longo demais ({duration:.2f}s)")
        if cue["start"] < previous_end - 0.001:
            problems.append(f"{index}: sobrepõe o anterior")
        if len(cue["lines"]) > max_lines:
            problems.append(f"{index}: {len(cue['lines'])} linhas")
        for line in cue["lines"]:
            if len(line) > max_line:
                problems.append(f"{index}: linha com {len(line)} caracteres")
        if duration > 0 and len(text) / duration > max_cps:
            problems.append(f"{index}: {len(text) / duration:.0f} CPS")
        previous_end = max(previous_end, cue["end"])
    return problems


def check_file(path, max_line=MAX_LINE, max_lines=MAX_LINES, max_cps=MAX_CPS):
    cues = parse_srt(Path(path).read_text(encoding="utf-8"))
    problems = check(cues, max_line, max_lines, max_cps)
    if problems:
        print(f"{path}: {len(cues)} cues, {len(problems)} problema(s)")
        for problem in problems:
            print("  " + problem)
        return 1
    print(f"{path}: {len(cues)} cues, ok")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("transcribe")
    p.add_argument("video")
    p.add_argument("out")
    p.add_argument("--python", required=True)
    p.add_argument("--model", required=True)

    p = sub.add_parser("build")
    p.add_argument("words")
    p.add_argument("out")
    p.add_argument("--max-line", type=int, default=MAX_LINE)
    p.add_argument("--max-lines", type=int, default=MAX_LINES)
    p.add_argument("--max-cps", type=int, default=MAX_CPS)

    p = sub.add_parser("check")
    p.add_argument("srt")
    p.add_argument("--max-line", type=int, default=MAX_LINE)
    p.add_argument("--max-lines", type=int, default=MAX_LINES)
    p.add_argument("--max-cps", type=int, default=MAX_CPS)

    p = sub.add_parser("make")
    p.add_argument("video")
    p.add_argument("out")
    p.add_argument("--python", required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--max-line", type=int, default=MAX_LINE)
    p.add_argument("--max-lines", type=int, default=MAX_LINES)
    p.add_argument("--max-cps", type=int, default=MAX_CPS)
    p.add_argument("--refresh", action="store_true", help="transcribe again even with the words sidecar")
    p.add_argument("--words", help="caminho do cache das palavras (padrão: ao lado do SRT)")

    args = parser.parse_args()
    if args.cmd == "transcribe":
        count = transcribe(args.video, args.out, args.python, args.model)
        print(f"{count} palavras -> {args.out}")
        return 0
    if args.cmd == "build":
        cues = build(load_words(args.words), args.max_line, args.max_lines)
        Path(args.out).write_text(to_srt(cues), encoding="utf-8")
        print(f"{len(cues)} cues -> {args.out}")
        return 0
    if args.cmd == "check":
        return check_file(args.srt, args.max_line, args.max_lines, args.max_cps)
    if args.cmd == "make":
        words_path = (Path(args.words) if args.words
                      else Path(str(Path(args.out).with_suffix("")) + ".words.json"))
        words_path.parent.mkdir(parents=True, exist_ok=True)
        if args.refresh or stale(words_path, args.video):
            from tempfile import TemporaryDirectory
            with TemporaryDirectory() as tmp:
                words = Path(tmp) / "words.json"
                count = transcribe(args.video, words, args.python, args.model)
                words_path.write_text(words.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            count = len(load_words(words_path))
        cues = build(load_words(words_path), args.max_line, args.max_lines)
        Path(args.out).write_text(to_srt(cues), encoding="utf-8")
        print(f"{count} palavras, {len(cues)} cues -> {args.out}")
        return check_file(args.out, args.max_line, args.max_lines, args.max_cps)
    return 2


if __name__ == "__main__":
    sys.exit(main())
