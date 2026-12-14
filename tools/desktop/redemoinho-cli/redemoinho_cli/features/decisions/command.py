"""`redemoinho decisions`: review, the agent context and the canonical JSONL validator.

Review: with a terminal it opens the screen (`tui/app.py`, Textual, loaded only then); in a
pipe or with `--plain` it prints the same state as text. Approving or rejecting writes an append-only
review in `instance/decisions/reviews.jsonl`; the screen can edit one field of the canonical JSONL after
the whole state validates, and this command line never edits it.

    redemoinho decisions review [--plain] [--all | --pending | --approved | --rejected]
                                [--topic TOPICO] [--file ARQUIVO]
    redemoinho decisions context [DOMINIO ...] [--all] [--paths ARQUIVO ...]
    redemoinho decisions check [DIR]
    redemoinho decisions summary [DIR]
    redemoinho decisions report [DIR]
    redemoinho decisions open [DIR]
    redemoinho decisions topic TOPICO [DIR]
    redemoinho decisions import [--src DIR] [--dest DIR] [--only LISTA]

Context: prints the state an agent reads, by domain file; it is the only way an agent reads the
decisions. The old `digest` subcommand is gone and the installer no longer renders a harness text;
`decisions.harness_digest` remains only for inspection and tests. Every agent-facing view (context,
topic, open and the summary
lists) leaves out a decision whose last review is a rejection: it stays in the state, inert, until
the person approves it again. The validator subcommands expose the package modules that used to
be standalone scripts: the report body keeps its existing words, and every other message the person
reads comes from i18n. The review screen and `--plain` run layer by layer (`layers.py`).
"""
import sys
from pathlib import Path

from redemoinho_cli.features.decisions import records as core
from redemoinho_cli.features.decisions import importer
from redemoinho_cli.features.decisions import layers
from redemoinho_cli.features.decisions import validate
from redemoinho_cli.base import colors
from redemoinho_cli.features.decisions import view
from redemoinho_cli.base.i18n import t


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


def _start_layer(decisions):
    """The layer to open straight away when the selection holds only one; else the layer list."""
    found = layers.present(decisions)
    return found[0][0] if len(found) == 1 else None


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


def _not_rules(data_dir, reviews_path):
    """Ids an agent must not read as rules: rejected, or not approved when approval is required."""
    decisions = core.load_reviewed(data_dir, reviews_path=reviews_path)
    allowed = {decision.id for decision in core.in_force(decisions)}
    return {decision.id for decision in decisions
            if decision.status == "decided" and decision.id not in allowed}


def _context(args, data_dir, reviews_path):
    try:
        decisions = core.load_reviewed(data_dir, reviews_path=reviews_path)
    except core.ReviewError as refused:
        print(t(refused.key, **refused.values), file=sys.stderr)
        return 1
    everything = "--all" in args
    args = [arg for arg in args if arg != "--all"]
    touched = []
    if "--paths" in args:
        at = args.index("--paths")
        args, touched = args[:at], args[at + 1:]
    known = {decision.file for decision in decisions}
    for name in args:
        if (name if name.endswith(".jsonl") else name + ".jsonl") not in known:
            print(t("decisions.context.unknown", name=name, known=", ".join(sorted(known))),
                  file=sys.stderr)
            return 2
    print(core.render_context(decisions, args, touched, everything), end="")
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
    rejected = _rejected(reviews_path)
    hidden = _not_rules(directory, reviews_path) - rejected
    print(validate.report([node for node in nodes if node["id"] not in hidden], errors, warnings,
                          full=full, rejected=rejected), end="")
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
    hidden = _not_rules(directory, reviews_path)
    for node in nodes:
        if node["topic"] == topic and node["status"] == "decided" and node["id"] not in hidden:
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
    core.attach_reviews(decisions, reviews, reviews_path)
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

    # local: Textual is optional and loads only when the screen opens
    from redemoinho_cli.features.decisions.tui import app as decisions_tui
    return decisions_tui.run(data_dir=data_dir, reviews_path=reviews_path, filter_name=filter_name,
                             topic=topic, file_name=file_name,
                             start_layer=_start_layer(decisions))
