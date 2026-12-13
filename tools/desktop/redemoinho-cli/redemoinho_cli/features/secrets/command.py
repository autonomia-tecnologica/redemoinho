"""`redemoinho secrets`: write the encrypted vault through the three existing scripts.

The behavior lives in `secrets/`; this module only maps `request`, `import` and `generate` to the
scripts, so every argument keeps the exact meaning it already had.
"""
import subprocess
import sys
from pathlib import Path

from redemoinho_cli.base.i18n import t

ROOT = Path(__file__).resolve().parents[3]   # CLI root
SCRIPTS = {
    "request": ROOT / "secrets" / "request-secret.sh",
    "import": ROOT / "secrets" / "import-wireguard-conf.sh",
    "generate": ROOT / "secrets" / "generate-wireguard-key.sh",
}


def usage():
    print(t("cli.secrets.usage"), file=sys.stderr)


def main(argv):
    args = list(argv)
    if not args:
        usage()
        return 2
    if args[0] in ("-h", "--help"):
        usage()
        return 0
    verb, rest = args[0], args[1:]
    script = SCRIPTS.get(verb)
    if script is None:
        print(t("cli.secrets.unknown", verb=verb), file=sys.stderr)
        usage()
        return 2
    if not script.is_file():
        print(t("cli.secrets.missing", path=str(script)), file=sys.stderr)
        return 2
    try:
        return subprocess.run([str(script), *rest], check=False).returncode
    except OSError as error:
        print(t("cli.secrets.failed", path=str(script), error=error), file=sys.stderr)
        return 1
