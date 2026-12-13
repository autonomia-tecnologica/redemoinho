"""Old name of the doctor, split into redemoinho_cli.core.harness.drift (the check) and
redemoinho_cli.features.doctor.command (the report). `drift.x` reaches the module that owns `x`.
"""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from redemoinho_cli.base import facade  # noqa: E402
from redemoinho_cli.core.harness import drift as _check  # noqa: E402
from redemoinho_cli.features.doctor import command as _command  # noqa: E402

facade.install(__name__, (_check, _command))

if __name__ == "__main__":
    sys.exit(_command.main())
