"""`redemoinho harness list | propose | approve | reject | render | explain`: the AI environment rules.

The sources are `docs/harness/environment.json` and the instance file `instance/harness/environment.json`
(see `core.ai_env.rules`). Reading and proposing are open to the session; `approve` and `reject` need an
interactive terminal and a typed confirmation, so only the person can grant. Approving writes the chosen
source, `docs/harness/environment.json` or, with `--instance`, `instance/harness/environment.json`, and
regenerates the tools' fragments.
"""
import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

from redemoinho_cli.base.i18n import t
from redemoinho_cli.core.ai_env import render as ai_env_render
from redemoinho_cli.core.ai_env import rules as ai_env
from redemoinho_cli.core.ai_env.rules import EnvError
from redemoinho_cli.core.config import settings

PROGRAM = "redemoinho harness"
GENERATED_RELATIVE = Path("instance") / "harness" / "generated"
SUBCOMMANDS = ("list", "propose", "approve", "reject", "render", "explain", "pending")


def deny_entries(root):
    """Effective permissions.deny of the Claude settings; the built-in denies when they cannot be built."""
    try:
        return list(settings.security_base_settings().get("permissions", {}).get("deny") or [])
    except Exception:
        return list(ai_env_render.BUILTIN_DENY)


def _slug(kind, pattern):
    words = re.sub(r"[^a-z0-9]+", "-", f"{kind} {pattern}".lower().replace("_", "-")).strip("-")
    return words[:60].strip("-")


def _line(rule, shadow=None):
    scope = ",".join(rule.get("tools") or []) or t("aienv.list.all_tools")
    text = f"  {rule['id']:<34} {rule['kind']:<16} {rule['pattern']}  [{rule['owner']}; {scope}]"
    if shadow:
        text += "\n" + t("aienv.list.shadowed", entry=shadow)
    return text


def cmd_list(root, args, out):
    parser = argparse.ArgumentParser(prog=f"{PROGRAM} list", add_help=False)
    parser.add_argument("--tool")
    options = parser.parse_args(args)
    rules = ai_env.effective_rules(root, options.tool)
    pending = ai_env.pending_rules(root)
    deny = deny_entries(root)
    print(t("aienv.list.approved", count=len(rules)), file=out)
    for rule in rules:
        print(_line(rule, ai_env_render.shadowed_by(rule, deny)), file=out)
    print(t("aienv.list.pending", count=len(pending)), file=out)
    for rule in pending:
        print(_line(rule), file=out)
    print(t("aienv.list.builtin", entries=", ".join(ai_env_render.BUILTIN_DENY)), file=out)
    return 0


def cmd_pending(root, args, out):
    for rule in ai_env.pending_rules(root):
        print(rule["id"], file=out)
    return 0


def cmd_propose(root, args, out):
    parser = argparse.ArgumentParser(prog=f"{PROGRAM} propose", add_help=False)
    parser.add_argument("kind")
    parser.add_argument("pattern")
    parser.add_argument("--owner", required=True)
    parser.add_argument("--reason", required=True)
    parser.add_argument("--category", required=True)
    parser.add_argument("--decision", action="append", default=[])
    parser.add_argument("--tool", action="append")
    parser.add_argument("--id")
    options = parser.parse_args(args)
    rule = {"id": options.id or _slug(options.kind, options.pattern), "kind": options.kind,
            "pattern": options.pattern, "category": options.category, "owner": options.owner,
            "reason": options.reason, "decisions": options.decision}
    if options.tool:
        rule["tools"] = options.tool
    rule = ai_env.propose(root, rule)
    print(t("aienv.propose.done", id=rule["id"], program=PROGRAM), file=out)
    return 0


def _show(rule, deny, out):
    print(t("aienv.approve.rule", **{k: rule[k] for k in ("id", "kind", "pattern", "owner", "reason")}),
          file=out)
    fragments = ai_env_render.render([rule])
    for tool, fragment in fragments.items():
        print(t("aienv.approve.effect", tool=tool, fragment=json.dumps(fragment, ensure_ascii=False)), file=out)
    shadow = ai_env_render.shadowed_by(rule, deny)
    if shadow:
        print(t("aienv.approve.shadowed", entry=shadow), file=out)
    if rule["category"] in ai_env.SENSITIVE_CATEGORIES:
        print(t("aienv.approve.sensitive"), file=out)


def write_generated(root, out):
    """Write each tool's fragment under `instance/harness/generated/`; returns the written paths."""
    directory = Path(root) / GENERATED_RELATIVE
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for tool, fragment in ai_env_render.render(ai_env.effective_rules(root)).items():
        path = directory / f"{tool}.json"
        path.write_text(json.dumps(fragment, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
                        encoding="utf-8")
        written.append(path)
        print(t("aienv.render.wrote", path=str(path)), file=out)
    return written


def _require_person(interactive, out):
    if interactive:
        return True
    print(t("aienv.approve.not_interactive", program=PROGRAM), file=sys.stderr)
    return False


def cmd_approve(root, args, out, reader=input, interactive=None, apply=None):
    interactive = (sys.stdin.isatty() and sys.stdout.isatty()) if interactive is None else interactive
    instance = "--instance" in args
    positional = [arg for arg in args if arg != "--instance"]
    if len(positional) != 1:
        print(t("aienv.usage", program=PROGRAM), file=sys.stderr)
        return 2
    if not _require_person(interactive, out):
        return 3
    rule = ai_env.find_pending(root, positional[0])
    _show(rule, deny_entries(root), out)
    answer = reader(t("aienv.approve.prompt", id=rule["id"]))
    if answer.strip() != rule["id"]:
        print(t("aienv.approve.cancelled"), file=out)
        return 1
    ai_env.approve(root, rule["id"], date.today().isoformat(), instance=instance)
    write_generated(root, out)
    destination = (ai_env.INSTANCE_SOURCE_RELATIVE if instance else ai_env.SOURCE_RELATIVE).as_posix()
    print(t("aienv.approve.done", id=rule["id"], path=destination), file=out)
    print(t("aienv.approve.restart", program=PROGRAM), file=out)
    if apply is not None and reader(t("aienv.approve.apply_prompt", program=PROGRAM)).strip().lower() in ("s", "sim"):
        return apply()
    return 0


def cmd_reject(root, args, out, interactive=None):
    interactive = (sys.stdin.isatty() and sys.stdout.isatty()) if interactive is None else interactive
    if len(args) != 1:
        print(t("aienv.usage", program=PROGRAM), file=sys.stderr)
        return 2
    if not _require_person(interactive, out):
        return 3
    ai_env.reject(root, args[0])
    print(t("aienv.reject.done", id=args[0]), file=out)
    return 0


def cmd_render(root, args, out):
    parser = argparse.ArgumentParser(prog=f"{PROGRAM} render", add_help=False)
    parser.add_argument("--tool", action="append")
    parser.add_argument("--print", dest="show", action="store_true")
    options = parser.parse_args(args)
    if options.show:
        rules = ai_env.effective_rules(root)
        print(json.dumps(ai_env_render.render(rules, options.tool), indent=2, ensure_ascii=False,
                         sort_keys=True), file=out)
        return 0
    write_generated(root, out)
    print(t("aienv.render.apply", program=PROGRAM), file=out)
    return 0


def cmd_explain(root, args, out):
    if len(args) != 1:
        print(t("aienv.usage", program=PROGRAM), file=sys.stderr)
        return 2
    result = ai_env_render.explain(args[0], ai_env.effective_rules(root), deny_entries(root))
    for finding in result["findings"]:
        key = f"aienv.explain.{finding['layer']}" + (f".{finding['detail']}" if finding["layer"] == "sandbox" else "")
        print(t(key, command=finding["command"], entry=finding["detail"]), file=out)
    blocked = [f for f in result["findings"] if f["layer"] in ("permission", "sandbox")]
    if blocked and all(ai_env_render.is_git_push(f["command"]) for f in blocked):
        print(t("aienv.explain.publish"), file=out)
    elif blocked:
        print(t("aienv.explain.run", command=result["run"]), file=out)
    return 0


def main(sub, args, root, out=None, **options):
    """Entry point of the harness subcommands in this module; `root` is the checkout."""
    out = out or sys.stdout
    handlers = {"list": cmd_list, "propose": cmd_propose, "render": cmd_render, "explain": cmd_explain,
                "pending": cmd_pending}
    try:
        if sub == "approve":
            return cmd_approve(root, args, out, **options)
        if sub == "reject":
            return cmd_reject(root, args, out, **{k: v for k, v in options.items() if k == "interactive"})
        return handlers[sub](root, args, out)
    except EnvError as error:
        print(error, file=sys.stderr)
        return 1
    except SystemExit:
        print(t("aienv.usage", program=PROGRAM), file=sys.stderr)
        return 2
