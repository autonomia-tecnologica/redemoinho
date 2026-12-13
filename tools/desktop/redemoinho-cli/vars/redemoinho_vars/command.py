"""`redemoinho vars` (and the `set`, `get`, `unset` shortcuts): the values of the house, not secrets.

This extension owns the command line; `instance/redemoinho.yaml` is read and written by
`api.house_values`. `set` and `unset` rewrite the exported env files, so nobody edits them by hand
and `redemoinho deploy` installs them as before. A name that looks like a secret is refused: the
person keeps passwords in the vault on their own.
"""
import re

from redemoinho_cli.ext import api

store = api.house_values

PROGRAM = "redemoinho"
KEY_RE = re.compile(r"[A-Z][A-Z0-9_]*")
SECRET_LIKE = re.compile(r"PASS|SENHA|SECRET|SEGREDO|TOKEN|KEY|CHAVE")


def say(ctx, message, **kw):
    ctx.out.say(ctx.t(message, **kw))


def warn(ctx, message, **kw):
    ctx.out.err(ctx.t(message, **kw))


def parse_set(args):
    """(key, value, export) or None on a usage error."""
    export, rest = None, []
    args = list(args)
    while args:
        arg = args.pop(0)
        if arg == "--export":
            if not args:
                return None
            export = args.pop(0)
        elif arg.startswith("--"):
            return None
        else:
            rest.append(arg)
    return (rest[0], rest[1], export) if len(rest) == 2 else None


def cmd_set(ctx, root, args):
    parsed = parse_set(args)
    if parsed is None:
        warn(ctx, "vars.usage_set", program=PROGRAM)
        return 2
    key, value, export = parsed
    if not KEY_RE.fullmatch(key):
        warn(ctx, "vars.bad_key", name=key)
        return 2
    if SECRET_LIKE.search(key):
        warn(ctx, "vars.looks_secret", name=key, program=PROGRAM)
        return 2
    if "\n" in value or "\r" in value or "\x00" in value:
        warn(ctx, "vars.bad_value")
        return 2
    if export is not None and not store.valid_export(root, export):
        warn(ctx, "vars.bad_export", path=export)
        return 2
    exports, values = store.load_document(root)
    values[key] = value
    if export is not None:
        keys = exports.setdefault(export, [])
        if key not in keys:
            keys.append(key)
    store.save(root, exports, values)
    files = [name for name, keys in exports.items() if key in keys]
    say(ctx, "vars.set_ok", name=key)
    for name in files:
        say(ctx, "vars.exported", path=name)
    if not files:
        say(ctx, "vars.not_exported", name=key, program=PROGRAM)
    return 0


def cmd_get(ctx, root, args):
    if len(args) != 1:
        warn(ctx, "vars.usage_get", program=PROGRAM)
        return 2
    _, values = store.load(root)
    if args[0] not in values:
        warn(ctx, "vars.not_found", name=args[0])
        return 1
    ctx.out.say(values[args[0]])
    return 0


def cmd_unset(ctx, root, args):
    if len(args) != 1:
        warn(ctx, "vars.usage_unset", program=PROGRAM)
        return 2
    exports, values = store.load_document(root)
    if args[0] not in values:
        warn(ctx, "vars.not_found", name=args[0])
        return 1
    del values[args[0]]
    store.save(root, exports, values)
    say(ctx, "vars.unset_ok", name=args[0])
    return 0


def cmd_list(ctx, root, args):
    if args:
        warn(ctx, "vars.usage_list", program=PROGRAM)
        return 2
    _, values = store.load(root)
    if not values:
        say(ctx, "vars.empty")
        return 0
    for key in sorted(values):
        ctx.out.say(f"{key}={values[key]}")
    return 0


SUBCOMMANDS = {"set": cmd_set, "get": cmd_get, "unset": cmd_unset, "list": cmd_list}


def main(ctx, argv):
    args = list(argv)
    if not args or args[0] in ("-h", "--help") or args[0] not in SUBCOMMANDS:
        usage_ok = args[:1] in ([], ["-h"], ["--help"])
        (ctx.out.say if usage_ok else ctx.out.err)(ctx.t("vars.help", program=PROGRAM))
        return 0 if usage_ok else 2
    root = store.instance_root()
    try:
        return SUBCOMMANDS[args[0]](ctx, root, args[1:])
    except ValueError:
        warn(ctx, "vars.broken_file", path=str(root / store.FILE_NAME))
        return 1
    except OSError:
        warn(ctx, "vars.write_failed", path=str(root))
        return 1


def main_set(ctx, argv):
    return main(ctx, ["set", *argv])


def main_get(ctx, argv):
    return main(ctx, ["get", *argv])


def main_unset(ctx, argv):
    return main(ctx, ["unset", *argv])
