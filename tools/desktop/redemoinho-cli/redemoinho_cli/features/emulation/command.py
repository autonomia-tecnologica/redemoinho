"""`redemoinho emulation`: generate and open the showcase desktop VM.

The behavior lives in `emulation/build.sh` and `emulation/run.sh`; this module only maps the verbs
to those scripts, so every flag keeps the exact meaning it already had.
"""
import os
import subprocess
import sys
from pathlib import Path

from redemoinho_cli.base.i18n import t

ROOT = Path(__file__).resolve().parents[3]   # CLI root
SCRIPTS = {
    "build": ROOT / "emulation" / "build.sh",
    "run": ROOT / "emulation" / "run.sh",
}


def usage():
    print(t("cli.emulation.usage"), file=sys.stderr)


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
        print(t("cli.emulation.unknown", verb=verb), file=sys.stderr)
        usage()
        return 2
    if not script.is_file() or not os.access(script, os.X_OK):
        print(t("cli.emulation.missing", path=str(script)), file=sys.stderr)
        return 2
    try:
        return subprocess.run([str(script), *rest], check=False).returncode
    except OSError as error:
        print(t("cli.emulation.failed", path=str(script), error=error), file=sys.stderr)
        return 1
