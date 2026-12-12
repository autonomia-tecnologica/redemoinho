"""`redemoinho decisions`: review, digest and the canonical JSONL validator.

Review: with a terminal it opens the screen (`decisions_tui.py`, Textual, loaded only then); in a
pipe or with `--plain` it prints the same state as text. Approving or rejecting writes an append-only
review in `docs/decisions/reviews.jsonl`; the screen can edit one field of the canonical JSONL after
the whole state validates, and this command line never edits it.

    redemoinho decisions review [--plain] [--all | --pending | --approved | --rejected]
                                [--topic TOPICO] [--file ARQUIVO]
    redemoinho decisions digest
    redemoinho decisions context [DOMINIO ...]
    redemoinho decisions check [DIR]
    redemoinho decisions summary [DIR]
    redemoinho decisions report [DIR]
    redemoinho decisions open [DIR]
    redemoinho decisions topic TOPICO [DIR]
    redemoinho decisions import [--src DIR] [--dest DIR] [--only LISTA]

Digest: prints the compact HARNESS.md generated from the decided harness scope; the installer uses
the same renderer. Context: prints the state an agent reads, by domain file. Every agent-facing view
(digest, context, topic, open and the summary lists) leaves out a decision whose last review is a
rejection: it stays in the state, inert, until the person approves it again. The validator subcommands expose the package modules that used to be standalone
scripts: the report body keeps its existing words, and every other message the person reads comes
from i18n.
"""
import sys
from pathlib import Path

import decisions as core
import decisions_import as importer
import decisions_validate as validate
import colors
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


def _digest(data_dir, reviews_path):
    try:
        decisions = core.load_reviewed(data_dir, reviews_path=reviews_path)
    except core.ReviewError as refused:
        print(t(refused.key, **refused.values), file=sys.stderr)
        return 1
    try:
        print(core.render_harness(decisions), end="")
    except core.ReviewError as refused:
        print(t(refused.key, **refused.values), file=sys.stderr)
        return 1
    return 0


def _directory(args, data_dir):
    """Optional directory positional; defaults to the canonical data folder."""
    if args:
        return Path(args[0]), args[1:]
    return Path(core.DATA_DIR if data_dir is None else data_dir), []


def _load(data_dir):
    return validate.load(data_dir, core.REPO_ROOT)


def _rejected(reviews_path):
    """Ids the person rejected; a malformed ledger refuses, so nothing rejected slips through."""
    return core.rejected_ids(core.load_reviews(reviews_path))


def _context(args, data_dir, reviews_path):
    try:
        decisions = core.load_reviewed(data_dir, reviews_path=reviews_path)
    except core.ReviewError as refused:
        print(t(refused.key, **refused.values), file=sys.stderr)
        return 1
    known = {decision.file for decision in decisions}
    for name in args:
        if (name if name.endswith(".jsonl") else name + ".jsonl") not in known:
            print(t("decisions.context.unknown", name=name, known=", ".join(sorted(known))),
                  file=sys.stderr)
            return 2
    print(core.render_context(decisions, args), end="")
    return 0


def _check(args, data_dir):
    directory, rest = _directory(args, data_dir)
    if rest:
        return _usage()
    nodes, errors, warnings = _load(directory)
    print(t("decisions.check.summary", nodes=len(nodes), errors=len(errors),
            warnings=len(warnings)))
    for error in errors[:20]:
        print(t("decisions.check.error", error=error), file=sys.stderr)
    return 1 if errors else 0


def _report(args, data_dir, full, reviews_path):
    directory, rest = _directory(args, data_dir)
    if rest:
        return _usage()
    nodes, errors, warnings = _load(directory)
    print(validate.report(nodes, errors, warnings, full=full,
                          rejected=_rejected(reviews_path)), end="")
    return 1 if errors else 0


def _open(args, data_dir, reviews_path):
    directory, rest = _directory(args, data_dir)
    if rest:
        return _usage()
    nodes, _errors, _warnings = _load(directory)
    rejected = _rejected(reviews_path)
    for node in validate.ready(nodes):
        if node["id"] in rejected:
            continue
        print(f"{node['id']} ({node['scope']}): {node['text']} [{validate.where(node)}]")
    return 0


def _topic(args, data_dir, reviews_path):
    if not args:
        return _usage()
    topic = args[0]
    directory, rest = _directory(args[1:], data_dir)
    if rest:
        return _usage()
    nodes, _errors, _warnings = _load(directory)
    rejected = _rejected(reviews_path)
    for node in nodes:
        if node["topic"] == topic and node["status"] == "decided" and node["id"] not in rejected:
            print(f"{node['id']} ({node['scope']}, {node['strength']}): "
                  f"{node['text']} [{validate.where(node)}]")
    return 0


def _import(args, data_dir):
    try:
        src = _option(args, "--src")
        dest = _option(args, "--dest")
        only = _option(args, "--only")
    except ValueError:
        return _usage()
    if args:
        return _usage()
    root = core.REPO_ROOT
    result = importer.import_decisions(
        Path(src) if src else root / "backlog" / "estrutura-450",
        Path(dest) if dest else Path(core.DATA_DIR if data_dir is None else data_dir),
        root,
        only=set(only.split(",")) if only else None,
    )
    for name, kept, total in result["per_file"]:
        print(t("decisions.import.file", name=name, kept=kept, total=total))
    print(t("decisions.import.summary", files=result["files"], total=result["nodes"],
            dropped=result["dropped"]))
    return 0


def main(rest, interactive=None, data_dir=None, reviews_path=None):
    args = list(rest)
    if args[:1] in (["-h"], ["--help"]):
        return _usage(0)
    command = args[0] if args else ""
    tail = args[1:]
    if command == "digest":
        if tail:
            return _usage()
        return _digest(data_dir, reviews_path)
    if command == "context":
        return _context(tail, data_dir, reviews_path)
    if command == "check":
        return _check(tail, data_dir)
    if command == "summary":
        return _report(tail, data_dir, full=False, reviews_path=reviews_path)
    if command == "report":
        return _report(tail, data_dir, full=True, reviews_path=reviews_path)
    if command == "open":
        return _open(tail, data_dir, reviews_path)
    if command == "topic":
        return _topic(tail, data_dir, reviews_path)
    if command == "import":
        return _import(tail, data_dir)
    if command != "review":
        return _usage()
    args = tail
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
        print(view.plain(decisions, filter_name, theme=colors.Theme(sys.stdout)))
        return 0 if plain or available else 1

    import decisions_tui  # local: Textual is optional and loads only when the screen opens
    return decisions_tui.run(data_dir=data_dir, reviews_path=reviews_path, filter_name=filter_name,
                             topic=topic, file_name=file_name,
                             start_file=_start_file(decisions, file_name))
