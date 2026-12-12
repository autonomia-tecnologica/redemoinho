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


def wrap(text, max_line=MAX_LINE):
    lines, current = [], ""
    for word in text.split():
        if not current:
            current = word
        elif len(current) + 1 + len(word) <= max_line:
            current += " " + word
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    if len(lines) >= 2 and len(lines[-1].split()) == 1 and len(lines[-2].split()) > 1:
        lines[-1] = lines[-2].rsplit(" ", 1)[1] + " " + lines[-1]
        lines[-2] = lines[-2].rsplit(" ", 1)[0]
    return lines


def _text(chunk):
    return " ".join(item["word"] for item in chunk)


def _fits(chunk, max_line, max_lines):
    return len(wrap(_text(chunk), max_line)) <= max_lines


def _sentences(words):
    """Words grouped up to the terminal punctuation; a sentence is the unit that gets split."""
    sentences, current = [], []
    for item in words:
        text = item["word"].strip()
        if not text:
            continue
        current.append({"word": text, "start": item["start"], "end": item["end"]})
        if text[-1] in ".!?":
            sentences.append(current)
            current = []
    if current:
        sentences.append(current)
    return sentences


def build(words, max_line=MAX_LINE, max_lines=MAX_LINES, max_dur=MAX_DUR, max_cps=MAX_CPS, min_chars=12):
    """Split sentences into cues that fit two lines and max_dur, preferring commas.

    The pause is not a boundary: a phrase keeps its words together even through a breath, so no
    cue is left with a loose fragment. A tiny last chunk borrows words from the previous one."""
    cues = []
    for sentence in _sentences(words):
        chunks, index = [], 0
        while index < len(sentence):
            start = index
            chunk = [sentence[index]]
            index += 1
            while index < len(sentence):
                candidate = chunk + [sentence[index]]
                span = candidate[-1]["end"] - candidate[0]["start"]
                if _fits(candidate, max_line, max_lines) and span <= max_dur:
                    chunk = candidate
                    index += 1
                else:
                    break
            if index < len(sentence):
                for position in range(len(chunk) - 1, 0, -1):
                    if chunk[position]["word"][-1] in ",;:":
                        index = start + position + 1
                        chunk = chunk[:position + 1]
                        break
            chunks.append(chunk)
        while len(chunks) >= 2 and len(_text(chunks[-1])) < min_chars and len(chunks[-2]) > 2:
            chunks[-1].insert(0, chunks[-2].pop())
        for chunk in chunks:
            cues.append({"start": chunk[0]["start"], "end": chunk[-1]["end"],
                         "lines": wrap(_text(chunk), max_line)})
    return fix_short(cues, max_line, max_lines)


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
        if args.refresh or not words_path.exists():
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
