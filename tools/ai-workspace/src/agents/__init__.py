"""Agent adapters behind one small interface.

`adapter_for(profile)` is the only entry point the workspace needs: the profile chooses the harness,
and the caller receives the same `prepare`/`launch` surface for Claude Code or OpenCode. An adapter
only prints a command; the external session tool runs it.
"""
from .base import (
    HARNESS_CLAUDE,
    HARNESS_OPENCODE,
    METHODS,
    PROTOCOL,
    Adapter,
)
from .claude import ClaudeAdapter
from .opencode import OpenCodeAdapter

CLAUDE = HARNESS_CLAUDE
OPENCODE = HARNESS_OPENCODE

ADAPTERS = {
    HARNESS_CLAUDE: ClaudeAdapter,
    HARNESS_OPENCODE: OpenCodeAdapter,
}


def adapter(harness, profile=None):
    """Adapter for a harness name; an unknown name falls back to Claude, like `profile_harness`."""
    name = str(harness or "").strip()
    return ADAPTERS.get(name, ClaudeAdapter)(profile)


def adapter_for(profile=None):
    """Adapter of a profile, resolved by `lib.profile_harness` (the profile decides)."""
    import lib

    return adapter(lib.profile_harness(profile), profile)


__all__ = [
    "ADAPTERS", "CLAUDE", "HARNESS_CLAUDE", "HARNESS_OPENCODE", "METHODS", "OPENCODE", "PROTOCOL",
    "Adapter", "ClaudeAdapter", "OpenCodeAdapter", "adapter", "adapter_for",
]
