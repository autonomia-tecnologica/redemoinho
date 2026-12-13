"""`redemoinho web-helper`: run a page in an isolated headless Chromium.

The behavior lives in `web-helper/web_helper.py`; this module only forwards the arguments, so every
flag keeps the exact meaning it already had.
"""
import subprocess
import sys
from pathlib import Path

from redemoinho_cli.base.i18n import t

ROOT = Path(__file__).resolve().parents[3]   # CLI root
SCRIPT = ROOT / "web-helper" / "web_helper.py"


def main(argv):
    if not SCRIPT.is_file():
        print(t("cli.web_helper.missing", path=str(SCRIPT)), file=sys.stderr)
        return 2
    try:
        return subprocess.run([sys.executable, str(SCRIPT), *argv], check=False).returncode
    except OSError as error:
        print(t("cli.web_helper.failed", path=str(SCRIPT), error=error), file=sys.stderr)
        return 1
