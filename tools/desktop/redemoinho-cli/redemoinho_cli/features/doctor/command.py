"""`redemoinho doctor`: reports the drift of the installed harness (`core.harness.drift`).

`reload` calls it in warning mode (`--warn`), which never fails the reload. Exit code: 0 when the
installed harness is consistent, 1 when the installed copy, the canonical source or a path cited in
the HARNESS.md drifted.
"""
import sys

from redemoinho_cli.base.i18n import t
from redemoinho_cli.core.harness import drift


def doctor(warn=False):
    """Print the report; return 0 when consistent (or in warning mode) and 1 otherwise."""
    issues = drift.check()
    for level, message in issues:
        if level == "note":
            if not warn:
                print(t("doctor.note", message=message))
        elif level == "fail":
            print(t("doctor.fail", message=message))
        else:
            print(t("doctor.warn", message=message))
    if warn:
        return 0
    if any(level != "note" for level, _message in issues):
        return 1
    print(t("doctor.ok", path=str(drift.harness_dir())))
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    unknown = [argument for argument in argv if argument not in ("--warn", "-w")]
    if unknown:
        print(t("doctor.usage"), file=sys.stderr)
        return 2
    return doctor(warn=bool([argument for argument in argv if argument in ("--warn", "-w")]))
