"""The clock: the one reading of the machine's hour.

`now` is a function and not an inline call so that a test moves the clock
instead of sleeping, and so that the whole product reads the hour in one place.
Atchi does not act on its own: there is no schedule and no background round.
"""

from __future__ import annotations

from datetime import datetime, timezone


def now() -> datetime:
    """The current instant, in UTC."""
    return datetime.now(timezone.utc)
