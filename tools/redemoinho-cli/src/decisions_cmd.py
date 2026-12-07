"""`redemoinho decisions review` and `redemoinho decisions digest`.

Review: with a terminal it opens the screen (`decisions_tui.py`, Textual, loaded only then); in a
pipe or with `--plain` it prints the same state as text. Approving or rejecting writes an append-only
review in `docs/decisions/reviews.jsonl`; the screen can edit one field of the canonical JSONL after
the whole state validates, and this command line never edits it.

    redemoinho decisions review [--plain] [--all | --pending | --approved | --rejected]
                                [--topic TOPICO] [--file ARQUIVO]
    redemoinho decisions digest

Digest: prints the compact HARNESS.md generated from the decided harness scope; the installer uses
the same renderer. Every word the person reads comes from i18n.
"""
import sys

import decisions as core
import decisions_view as view
from i18n import t


def _usage(code=2):
    print(t("decisions.usage"), file=sys.stderr if code else sys.stdout)
    return code


def _flag(args, name):
    if name in args:
        args.remove(name)
        return True
    return False


def _option(args, name):
    for index, word in enumerate(args):
        if word == name:
            if index + 1 >= len(args):
                raise ValueError(name)
            value = args[index + 1]
            del args[index:index + 2]
            return value
        if word.startswith(name + "="):
            value = word.partition("=")[2]
            del args[index]
            return value
    return None


def textual_available():
    try:
        import textual  # noqa: F401  (probe only)
    except ImportError:
        return False
    return True


def _selected(decisions, topic, file_name):
    out = decisions
    if topic:
        out = [decision for decision in out if decision.topic == topic]
    if file_name:
        out = [decision for decision in out if core.file_matches(decision, file_name)]
    return out


def _start_file(decisions, file_name):
    files = sorted({decision.file for decision in decisions})
    if len(files) == 1:
        return files[0]
    if file_name:
        match = [name for name in files if name == file_name or name.endswith(file_name)]
        return match[0] if len(match) == 1 else None
    return None


def _digest(data_dir):
    try:
        decisions = core.load_decisions(data_dir)
    except core.ReviewError as refused:
        print(t(refused.key, **refused.values), file=sys.stderr)
        return 1
    try:
        print(core.render_harness(decisions), end="")
    except core.ReviewError as refused:
        print(t(refused.key, **refused.values), file=sys.stderr)
        return 1
    return 0


def main(rest, interactive=None, data_dir=None, reviews_path=None):
    args = list(rest)
    if args[:1] in (["-h"], ["--help"]):
        return _usage(0)
    if args[:1] == ["digest"]:
        if len(args) != 1:
            return _usage()
        return _digest(data_dir)
    if not args or args[0] != "review":
        return _usage()
    args = args[1:]
    try:
        plain = _flag(args, "--plain")
        filter_name = "pending"
        for name in ("all", "pending", "approved", "rejected"):
            if _flag(args, "--" + name):
                filter_name = name
        topic = _option(args, "--topic")
        file_name = _option(args, "--file")
    except ValueError:
        return _usage()
    if args:
        return _usage()

    try:
        decisions = core.load_decisions(data_dir)
        reviews = core.load_reviews(reviews_path)
    except core.ReviewError as refused:
        print(t(refused.key, **refused.values), file=sys.stderr)
        return 1
    for decision in decisions:
        decision.review = reviews.get(decision.id)
    decisions = _selected(decisions, topic, file_name)
    if not decisions:
        print(t("decisions.none"))
        return 0

    if interactive is None:
        interactive = sys.stdin.isatty() and sys.stdout.isatty()
    available = textual_available()
    if plain or not interactive or not available:
        if not plain and not available:
            print(t("decisions.no_textual"), file=sys.stderr)
        print(view.plain(decisions, filter_name))
        return 0 if plain or available else 1

    import decisions_tui  # local: Textual is optional and loads only when the screen opens
    return decisions_tui.run(data_dir=data_dir, reviews_path=reviews_path, filter_name=filter_name,
                             topic=topic, file_name=file_name,
                             start_file=_start_file(decisions, file_name))
