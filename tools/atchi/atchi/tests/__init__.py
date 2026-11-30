"""The test suite. Stdlib `unittest` only — a test runner is not a dependency.

    python3 -m unittest discover -t .

From the repository root: that one command runs the whole suite.
"""

from __future__ import annotations

# `serve_forever` looks at its queue every `poll_interval` — half a second by
# default — and `shutdown` WAITS for that look-up. A server brought up per test
# paid 500ms of pure waiting to come down, which was most of the suite's clock.
# The wait is the same wait; what changes is how often the thread looks.
POLL = 0.01
