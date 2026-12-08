"""`redemoinho vars` (and the `set`, `get`, `unset` shortcuts): the values of the house, not secrets.

Storage is one file in the instance, `instance/redemoinho.conf`:

    exports:                                  # optional: env files rendered from the values
      ansible/files/nas/etc/nas-dns-ll.env: [DNS_LL]  # path inside the instance -> keys written there
    values:
      DNS_LL: fe80::1

`set` and `unset` rewrite the exported env files (`KEY=value` lines, same format the manifests and
units already read), so nobody edits them by hand and `redemoinho deploy` installs them as before.
A name that looks like a secret is refused: the person keeps passwords in the vault on their own.
Every write is atomic and the files are created with mode 0600.
"""
import json
import os
import re
import sys
import tempfile
from pathlib import Path

import lib
import yaml_min
from i18n import t

PROGRAM = "redemoinho"
CLI_ROOT = Path(__file__).resolve().parent.parent
KEY_RE = re.compile(r"[A-Z][A-Z0-9_]*")
SECRET_LIKE = re.compile(r"PASS|SENHA|SECRET|SEGREDO|TOKEN|KEY|CHAVE")
FILE_NAME = "redemoinho.conf"
HEADER = "# Gerado por `redemoinho set`; não edite à mão (use `redemoinho set`/`unset`).\n"


def instance_root():
    """`<checkout>/<deploy.root>`: where the instance lives (default `instance`)."""
    checkout = Path(os.environ.get("REDEMOINHO_ROOT") or CLI_ROOT.parent.parent.parent)
    section = lib.read_config().get("deploy")
    name = section.get("root") if isinstance(section, dict) and isinstance(section.get("root"), str) \
        else "instance"
    return checkout / name


def say(message, **kw):
    print(t(message, **kw))


def warn(message, **kw):
    print(t(message, **kw), file=sys.stderr)


def write_atomic(path, text):
    """Replace `path` with `text` through a temporary file in the same folder (mode 0600)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def load_document(root):
    """(exports, values) with the YAML types; missing file is empty, broken file raises ValueError.

    This is the reader for callers that need a structured value (a list of users or suite apps).
    `load` is the text view used by the exported env files.
    """
    path = root / FILE_NAME
    if not path.is_file():
        return {}, {}
    try:
        data = yaml_min.loads(path.read_text(encoding="utf-8")) or {}
    except (yaml_min.YamlError, OSError, UnicodeDecodeError) as error:
        raise ValueError(str(error)) from error
    if not isinstance(data, dict):
        raise ValueError("not a mapping")
    exports = data.get("exports") if isinstance(data.get("exports"), dict) else {}
    values = data.get("values") if isinstance(data.get("values"), dict) else {}
    return ({str(k): [str(i) for i in v] for k, v in exports.items() if isinstance(v, list)},
            dict(values))


def _text(value):
    """Text of a value: scalars as they are written, lists/maps as JSON (never a Python repr)."""
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def load(root):
    """(exports, values) as text: a missing file is empty, a broken one raises ValueError."""
    exports, values = load_document(root)
    return exports, {str(k): _text(v) for k, v in values.items()}


def save(root, exports, values):
    """Write the values file, then render every exported env file."""
    path = root / FILE_NAME
    doc = {}
    # The unified config has other sections (`env:`, comments, future keys); `set` only owns
    # `values`/`exports` and must not drop the rest of the file.
    if path.is_file():
        try:
            existing = yaml_min.loads(path.read_text(encoding="utf-8")) or {}
        except (yaml_min.YamlError, OSError, UnicodeDecodeError):
            existing = {}
        if isinstance(existing, dict):
            doc = existing
    if exports:
        doc["exports"] = exports
    else:
        doc.pop("exports", None)
    doc["values"] = values
    write_atomic(path, HEADER + yaml_min.dumps(doc))
    for name, keys in exports.items():
        lines = "".join(f"{key}={_text(values[key])}\n" for key in keys if key in values)
        write_atomic(root / name, "# Gerado por `redemoinho set`; não edite à mão.\n" + lines)


def valid_export(root, name):
    """A relative path that stays inside the instance."""
    if not name or "\x00" in name or Path(name).is_absolute():
        return False
    resolved = (root / name).resolve()
    return resolved != root.resolve() and root.resolve() in resolved.parents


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


def cmd_set(root, args):
    parsed = parse_set(args)
    if parsed is None:
        warn("vars.usage_set", program=PROGRAM)
        return 2
    key, value, export = parsed
    if not KEY_RE.fullmatch(key):
        warn("vars.bad_key", name=key)
        return 2
    if SECRET_LIKE.search(key):
        warn("vars.looks_secret", name=key, program=PROGRAM)
        return 2
    if "\n" in value or "\r" in value or "\x00" in value:
        warn("vars.bad_value")
        return 2
    if export is not None and not valid_export(root, export):
        warn("vars.bad_export", path=export)
        return 2
    exports, values = load_document(root)
    values[key] = value
    if export is not None:
        keys = exports.setdefault(export, [])
        if key not in keys:
            keys.append(key)
    save(root, exports, values)
    files = [name for name, keys in exports.items() if key in keys]
    say("vars.set_ok", name=key)
    for name in files:
        say("vars.exported", path=name)
    if not files:
        say("vars.not_exported", name=key, program=PROGRAM)
    return 0


def cmd_get(root, args):
    if len(args) != 1:
        warn("vars.usage_get", program=PROGRAM)
        return 2
    _, values = load(root)
    if args[0] not in values:
        warn("vars.not_found", name=args[0])
        return 1
    print(values[args[0]])
    return 0


def cmd_unset(root, args):
    if len(args) != 1:
        warn("vars.usage_unset", program=PROGRAM)
        return 2
    exports, values = load_document(root)
    if args[0] not in values:
        warn("vars.not_found", name=args[0])
        return 1
    del values[args[0]]
    save(root, exports, values)
    say("vars.unset_ok", name=args[0])
    return 0


def cmd_list(root, args):
    if args:
        warn("vars.usage_list", program=PROGRAM)
        return 2
    _, values = load(root)
    if not values:
        say("vars.empty")
        return 0
    for key in sorted(values):
        print(f"{key}={values[key]}")
    return 0


SUBCOMMANDS = {"set": cmd_set, "get": cmd_get, "unset": cmd_unset, "list": cmd_list}


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help") or args[0] not in SUBCOMMANDS:
        stream = sys.stdout if args[:1] in ([], ["-h"], ["--help"]) else sys.stderr
        print(t("vars.help", program=PROGRAM), file=stream)
        return 0 if stream is sys.stdout else 2
    root = instance_root()
    try:
        return SUBCOMMANDS[args[0]](root, args[1:])
    except ValueError:
        warn("vars.broken_file", path=str(root / FILE_NAME))
        return 1
    except OSError:
        warn("vars.write_failed", path=str(root))
        return 1
