#!/usr/bin/env python3
"""Normalize a Portuguese draft using the rules the person approved.

Automatic (never punctuation, word order or word choice):
  - personal expansions (slang and common accent gaps) from the rules YAML;
  - approved proper-noun spellings/casing from the rules YAML;
  - LanguageTool INTERNET_ABBREVIATIONS;
  - LanguageTool UPPERCASE_SENTENCE_START;
  - LanguageTool PT_SIMPLE_REPLACE_ORTHOGRAPHY_*;
  - LanguageTool DIACRITICS and MORFOLOGIK_RULE_PT_BR only when the suggestion
    is the same word with accents or casing changed.

Everything else LanguageTool finds is reported as a warning and left alone.
The output is machine-readable for the micro plugin:

    changed=0|1
    warning=<line>:<column>:<message>

`--check` prints only the warning lines and never writes (the plugin's live check).
`--diff` and `--stdin` are for humans; `--sync-live` regenerates the live
dictionary read by the micro plugin.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
import urllib.parse
import urllib.request
from difflib import unified_diff
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
DEFAULT_CONFIG = HERE / "config.json"

AUTO_RULES = {
    "INTERNET_ABBREVIATIONS",
    "UPPERCASE_SENTENCE_START",
}
ACCENT_RULES = {"DIACRITICS", "MORFOLOGIK_RULE_PT_BR"}


def expand_path(value: str) -> Path:
    return Path(os.path.expanduser(str(value)))


def load_config(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def load_rules(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    return {
        "expansoes": {str(k): str(v) for k, v in (data.get("expansoes") or {}).items()},
        "nomes_proprios": {str(k): str(v) for k, v in (data.get("nomes_proprios") or {}).items()},
        "protegidas": [str(w) for w in (data.get("protegidas") or [])],
        "nao_automaticas": {str(w).lower() for w in (data.get("nao_automaticas") or [])},
        "avisos": [
            (re.compile(str(item["padrao"]), re.IGNORECASE), str(item["mensagem"]))
            for item in (data.get("avisos") or [])
        ],
    }


def ltex_words(config: dict) -> tuple[set[str], list[str]]:
    """Personal dictionary and disabled rules shared with the nvim setup."""
    directory = expand_path(config.get("ltex_dir", ""))
    language = config.get("language", "pt-BR")
    words, disabled = set(), []
    dictionary = directory / f"dictionary.{language}.txt"
    if dictionary.is_file():
        words = {line.strip() for line in dictionary.read_text(encoding="utf-8").splitlines() if line.strip()}
    rules = directory / f"disabledRules.{language}.txt"
    if rules.is_file():
        disabled = [line.strip() for line in rules.read_text(encoding="utf-8").splitlines() if line.strip()]
    return words, disabled


def protected_ranges(text: str) -> list[tuple[int, int]]:
    """Code, URLs, italics and YAML frontmatter: the normalizer never edits or flags them."""
    ranges: list[tuple[int, int]] = []
    if text.startswith("---\n"):
        match = re.search(r"\n---[ \t]*(?:\n|$)", text[4:])
        if match:
            ranges.append((0, 4 + match.end()))
    for match in re.finditer(r"(?ms)^[ \t]*(`{3,}|~{3,})[^\n]*\n.*?^[ \t]*\1[ \t]*$", text):
        ranges.append((match.start(), match.end()))
    for match in re.finditer(r"`+[^`\n]*`+", text):
        ranges.append((match.start(), match.end()))
    for match in re.finditer(r"https?://\S+", text):
        ranges.append((match.start(), match.end()))
    # italic (*word* or _word_) marks a foreign term: not checked, not edited
    for pattern in (
        r"(?<![*\w])\*(?![\s*])[^*\n]+?(?<!\s)\*(?![*\w])",
        r"(?<![_\w])_(?![\s_])[^_\n]+?(?<!\s)_(?![_\w])",
    ):
        for match in re.finditer(pattern, text):
            ranges.append((match.start(), match.end()))
    merged: list[tuple[int, int]] = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def transform_outside(text: str, ranges: list[tuple[int, int]], fn) -> str:
    parts, position = [], 0
    for start, end in ranges:
        parts.append(fn(text[position:start]))
        parts.append(text[start:end])
        position = end
    parts.append(fn(text[position:]))
    return "".join(parts)


def match_case(original: str, replacement: str) -> str:
    if original[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    if len(original) > 1 and original.isupper():
        return replacement.upper()
    return replacement


def capitalize_starts(text: str, ranges: list[tuple[int, int]]) -> str:
    """Capitalize headings, list items and paragraph starts, never inside code."""
    lines = text.split("\n")
    offset = 0
    previous_blank = True
    for index, line in enumerate(lines):
        stripped = line.lstrip()
        if not stripped:
            previous_blank = True
            offset += len(line) + 1
            continue
        if inside(offset + (len(line) - len(stripped)), ranges):
            previous_blank = False
            offset += len(line) + 1
            continue

        marker = re.match(r"^([ \t]*(?:#{1,6}|[-*+]|\d+[.)]|>)[ \t]+)(.*)$", line)
        if marker:
            prefix, rest = marker.groups()
            lines[index] = prefix + rest[:1].upper() + rest[1:]
        elif previous_blank:
            prefix = line[: len(line) - len(stripped)]
            lines[index] = prefix + stripped[:1].upper() + stripped[1:]
        previous_blank = False
        offset += len(line) + 1
    return "\n".join(lines)


ABBREVIATIONS = {
    "ex", "etc", "sr", "sra", "dr", "dra", "prof", "profa", "p.ex", "vs", "cf",
    "fig", "ed", "vol", "pág", "pag", "cap",
}


def capitalize_after_sentence(text: str, ranges: list[tuple[int, int]]) -> str:
    """Capitalize the first word after . ! ? unless the dot closes an abbreviation."""
    def replace(match: re.Match) -> str:
        if inside(match.start(3), ranges):
            return match.group(0)
        before = text[: match.start(1)].rstrip()
        word = re.search(r"([A-Za-zÀ-ÿ.]+)$", before)
        if word and word.group(1).lower() in ABBREVIATIONS:
            return match.group(0)
        return match.group(1) + match.group(2) + match.group(3).upper()

    return re.sub(r"([.!?])(\s+)([a-zà-öø-ÿ])", replace, text)


def make_replacer(mapping: dict[str, str], protected: set[str]):
    """Whole-word, case-insensitive replacement that preserves an initial capital."""
    if not mapping:
        return lambda segment: segment
    lowered = {key.lower(): value for key, value in mapping.items()}
    keys = sorted(lowered, key=len, reverse=True)
    pattern = re.compile(r"(?<!\w)(" + "|".join(re.escape(k) for k in keys) + r")(?!\w)", re.IGNORECASE)

    def replace(match: re.Match) -> str:
        word = match.group(0)
        if word.lower() in protected:
            return word
        return match_case(word, lowered[word.lower()])

    return lambda segment: pattern.sub(replace, segment)


def strip_accents(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def same_base(original: str, suggestion: str) -> bool:
    """True when the suggestion only changes accents or letter case."""
    return strip_accents(original).casefold() == strip_accents(suggestion).casefold()


def utf16_to_cp(text: str, offset: int) -> int:
    """LanguageTool offsets count UTF-16 code units; Python counts code points."""
    if offset <= 0:
        return 0
    return len(text.encode("utf-16-le")[: offset * 2].decode("utf-16-le", errors="ignore"))


def lt_matches(text: str, config: dict, disabled: list[str]) -> list[dict]:
    payload = {
        "language": config.get("language", "pt-BR"),
        "text": text,
        "level": config.get("level", "default"),
    }
    if disabled:
        payload["disabledRules"] = ",".join(disabled)
    request = urllib.request.Request(
        config["languagetool"],
        data=urllib.parse.urlencode(payload).encode("utf-8"),
    )
    with urllib.request.urlopen(request, timeout=config.get("timeout", 20)) as response:
        return json.load(response).get("matches", [])


def inside(offset: int, ranges: list[tuple[int, int]]) -> bool:
    for start, end in ranges:
        if start <= offset < end:
            return True
        if offset < start:
            break
    return False


def line_column(text: str, offset: int) -> tuple[int, int]:
    line = text.count("\n", 0, offset) + 1
    column = offset - text.rfind("\n", 0, offset)
    return line, column


def shift_offset(offset: int, edits: list[tuple[int, int, str]]):
    delta = 0
    for start, end, replacement in edits:
        if end <= offset:
            delta += len(replacement) - (end - start)
        elif start < offset < end:
            return None
    return offset + delta


def choose_edits(text: str, matches: list[dict], ranges, protected, no_auto):
    edits: list[tuple[int, int, str]] = []
    warnings: list[tuple[int, str, str]] = []
    for match in matches:
        rule = match.get("rule", {}).get("id", "")
        start = utf16_to_cp(text, match.get("offset", 0))
        end = utf16_to_cp(text, match.get("offset", 0) + match.get("length", 0))
        if inside(start, ranges):
            continue
        word = text[start:end]
        replacements = [item.get("value", "") for item in match.get("replacements", [])]
        suggestion = replacements[0] if replacements else ""
        if word.lower() in protected:
            continue

        apply_it = False
        if suggestion and word.lower() not in no_auto:
            if rule in AUTO_RULES:
                apply_it = True
            elif rule.startswith("PT_SIMPLE_REPLACE_ORTHOGRAPHY_"):
                apply_it = True
            elif rule in ACCENT_RULES:
                apply_it = same_base(word, suggestion)

        if apply_it and suggestion != word:
            edits.append((start, end, match_case(word, suggestion)))
            continue

        message = match.get("message", "").strip()
        if replacements:
            message += " (sugestões: " + ", ".join(replacements[:3]) + ")"
        spelled = word if (rule.startswith("MORFOLOGIK_RULE") or len(word) >= 4) and "\n" not in word else ""
        warnings.append((start, message, spelled))

    edits.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    non_overlapping: list[tuple[int, int, str]] = []
    for start, end, replacement in edits:
        if non_overlapping and start < non_overlapping[-1][1]:
            continue
        non_overlapping.append((start, end, replacement))
    return non_overlapping, warnings


def apply_edits(text: str, edits: list[tuple[int, int, str]]) -> str:
    for start, end, replacement in reversed(edits):
        text = text[:start] + replacement + text[end:]
    return text


def read_ltex(config: dict):
    words, disabled = ltex_words(config)
    return words, disabled


def sync_live(rules: dict, config: dict) -> None:
    target = expand_path(config["live_cache"])
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"{key.lower()}\t{value}"
        for key, value in sorted(rules["expansoes"].items())
        if " " not in key
    ]
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")


def normalize(text: str, config: dict, rules: dict, offline: bool = False):
    ltex_dict, disabled = read_ltex(config)
    protected = {word.lower() for word in ltex_dict} | {word.lower() for word in rules["protegidas"]}

    ranges = protected_ranges(text)
    expander = make_replacer(rules["expansoes"], protected)
    proper = make_replacer(rules["nomes_proprios"], protected)
    working = transform_outside(text, ranges, expander)
    working = transform_outside(working, protected_ranges(working), proper)
    working = capitalize_starts(working, protected_ranges(working))

    lt_error = ""
    try:
        matches = [] if offline else lt_matches(working, config, disabled)
    except Exception as error:  # LanguageTool down: expansions still apply
        matches = []
        lt_error = f"LanguageTool indisponível ({error})"

    ranges = protected_ranges(working)
    edits, warnings = choose_edits(working, matches, ranges, protected, rules["nao_automaticas"])
    for pattern, message in rules["avisos"]:  # the person's own warn-only rules
        for found in pattern.finditer(working):
            if not inside(found.start(), ranges):
                warnings.append((found.start(), message, found.group(0)))
    warnings.sort(key=lambda item: item[0])
    final = apply_edits(working, edits)
    final = capitalize_after_sentence(final, protected_ranges(final))

    warning_lines: list[str] = []
    spell_lines: list[str] = []
    if lt_error:
        warning_lines.append(f"warning=1:1:{lt_error}")
    else:
        for offset, message, spelled in warnings:
            if spelled:
                spell_lines.append(f"mark={spelled}")
            shifted = shift_offset(offset, edits)
            if shifted is None:
                continue
            line, column = line_column(final, shifted)
            clean = message.replace("\n", " ").replace("\r", " ")
            warning_lines.append(f"warning={line}:{column}:{clean}")
    return final, final != text, warning_lines + spell_lines


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", help="markdown file (default: stdin with --stdin)")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--diff", action="store_true", help="show the diff, do not write")
    parser.add_argument("--stdin", action="store_true", help="read stdin, write stdout")
    parser.add_argument("--offline", action="store_true", help="skip LanguageTool: personal rules only (fast, used on save)")
    parser.add_argument("--check", action="store_true", help="print only the warnings, never write")
    parser.add_argument("--sync-live", action="store_true", help="regenerate the live dictionary")
    args = parser.parse_args(argv)

    config = load_config(Path(args.config))
    rules = load_rules(expand_path(config["rules"]))

    if args.sync_live:
        sync_live(rules, config)
        return 0

    if args.stdin:
        original = sys.stdin.read()
    elif args.path:
        original = Path(args.path).read_text(encoding="utf-8")
    else:
        parser.error("give a path or use --stdin")

    final, changed, warning_lines = normalize(original, config, rules, offline=args.offline)

    if args.check:
        for line in warning_lines:
            print(line)
        return 0

    if args.diff:
        if original != final:
            sys.stdout.writelines(
                unified_diff(
                    original.splitlines(keepends=True),
                    final.splitlines(keepends=True),
                    fromfile="antes",
                    tofile="depois",
                )
            )
        for line in warning_lines:
            print(line)
        return 0

    if args.stdin:
        sys.stdout.write(final)
        for line in warning_lines:
            print(line, file=sys.stderr)
        return 0

    if original != final:
        Path(args.path).write_text(final, encoding="utf-8")
    sync_live(rules, config)
    print(f"changed={1 if changed else 0}")
    for line in warning_lines:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
