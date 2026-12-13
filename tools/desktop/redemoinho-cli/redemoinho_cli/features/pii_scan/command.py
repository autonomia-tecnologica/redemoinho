"""`redemoinho pii-scan`: scan git repos for personal data.

The behavior lives in `pii-scan/pii_scan.py`; this module only forwards the arguments, so the gate,
the config lookup and the output keep the exact meaning they already had.
"""
import subprocess
import sys
from pathlib import Path

from redemoinho_cli.base.i18n import t

ROOT = Path(__file__).resolve().parents[3]   # CLI root
SCRIPT = ROOT / "pii-scan" / "pii_scan.py"


def main(argv):
    if not SCRIPT.is_file():
        print(t("cli.pii_scan.missing", path=str(SCRIPT)), file=sys.stderr)
        return 2
    try:
        return subprocess.run([sys.executable, str(SCRIPT), *argv], check=False).returncode
    except OSError as error:
        print(t("cli.pii_scan.failed", path=str(SCRIPT), error=error), file=sys.stderr)
        return 1
