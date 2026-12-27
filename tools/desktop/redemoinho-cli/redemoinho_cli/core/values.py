"""The values of the house, not secrets: the one reader and writer of `instance/redemoinho.yaml`.

    exports:                                  # optional: env files rendered from the values
      ansible/files/local-server/etc/nas-dns-ll.env: [DNS_LL]  # path inside the instance -> keys written there
    values:
      DNS_LL: fe80::1

`save` rewrites the exported env files (`KEY=value` lines, same format the manifests and units
already read). Every write is atomic and the files are created with mode 0600. The `vars` and
`deploy` extensions reach this through `redemoinho_cli.ext.api`.
"""
import json
import os
import tempfile
from pathlib import Path

from redemoinho_cli.base import yaml_min
from redemoinho_cli.core.config import store

REPO = Path(__file__).resolve().parents[5]
FILE_NAME = "redemoinho.yaml"
HEADER = "# Gerado por `redemoinho set`; não edite à mão (use `redemoinho set`/`unset`).\n"


def checkout_root():
    """The checkout the commands act on: REDEMOINHO_ROOT, else the one this CLI runs from."""
    return Path(os.environ.get("REDEMOINHO_ROOT") or REPO)


def instance_root():
    """`<checkout>/<deploy.root>`: where the instance lives (default `instance`)."""
    section = store.read_config().get("deploy")
    name = section.get("root") if isinstance(section, dict) and isinstance(section.get("root"), str) \
        else "instance"
    return checkout_root() / name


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
