"""The test suite. Stdlib `unittest` only — a test runner is not a dependency.

    python3 -m unittest discover -t .

From the repository root, and NOT with `-s at/tests`: there are two artifacts
and two suites (), and this one command is what runs both. The split is
`at/tests` for the folder and the app and `at_deploy/tests` for §7, and the
boundary between them is affirmed in `at_deploy/tests/test_boundary.py`.
"""

from __future__ import annotations

from at.core import files, gate_secret
from at.services import spelling_checker

# No test that runs the WebApp spawns a JVM: the lifecycle has its own tests,
# with a fake process.
spelling_checker.AUTOSTART = False

# The gate secret the suite works with when it has to EXIST. The deploy draws it
# at installation (`at_deploy/environment.py`, §7b) and `at-cli` reads it — so a
# test of the READER writes the file, which is exactly the state the deploy
# leaves behind, and never imports the deploy to produce it.
DRAWN_GATE = "segredo-sorteado"

# `serve_forever` looks at its queue every `poll_interval` — half a second by
# default — and `shutdown` WAITS for that look-up. A server brought up per test
# paid 500ms of pure waiting to come down, which was most of the suite's clock.
# The wait is the same wait; what changes is how often the thread looks.
POLL = 0.01


def drawn_gate(secret: str = DRAWN_GATE) -> str:
    """Leave `App/gate` where the instance's infra leaves it, and answer the secret."""
    where = gate_secret.gate_path()
    where.parent.mkdir(parents=True, exist_ok=True)
    files.atomic_write_text(where, f"{secret}\n")
    return secret
