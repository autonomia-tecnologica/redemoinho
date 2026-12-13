"""`redemoinho waydroid-helper`: install and open the suite APKs in Waydroid.

The behavior lives in `waydroid-helper/waydroid-apk.sh`; this module only forwards the arguments,
so every command and variable keeps the exact meaning it already had.
"""
import subprocess
import sys
from pathlib import Path

from redemoinho_cli.base.i18n import t

ROOT = Path(__file__).resolve().parents[3]   # CLI root
SCRIPT = ROOT / "waydroid-helper" / "waydroid-apk.sh"


def main(argv):
    if not SCRIPT.is_file():
        print(t("cli.waydroid_helper.missing", path=str(SCRIPT)), file=sys.stderr)
        return 2
    try:
        return subprocess.run([str(SCRIPT), *argv], check=False).returncode
    except OSError as error:
        print(t("cli.waydroid_helper.failed", path=str(SCRIPT), error=error), file=sys.stderr)
        return 1
