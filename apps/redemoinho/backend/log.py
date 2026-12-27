"""The one place the API writes its log lines."""

import sys


def log(message: str) -> None:
    print(f"api: {message}", file=sys.stderr, flush=True)
