"""Agent adapters behind one small interface.

`adapter_for(profile)` is the only entry point the workspace needs: the profile chooses the harness,
and the caller receives the same `prepare`/`launch` surface. An adapter only prints a command; the
external session tool runs it.
"""
from redemoinho_cli.core.config import profiles

from .base import HARNESS_CLAUDE, METHODS, PROTOCOL, Adapter
from .claude import ClaudeAdapter

CLAUDE = HARNESS_CLAUDE

ADAPTERS = {
    HARNESS_CLAUDE: ClaudeAdapter,
}


def adapter(harness, profile=None):
    """Adapter for a harness name; an unknown name falls back to Claude, like `profile_harness`."""
    name = str(harness or "").strip()
    return ADAPTERS.get(name, ClaudeAdapter)(profile)


def adapter_for(profile=None):
    """Adapter of a profile, resolved by `profiles.profile_harness` (the profile decides)."""
    return adapter(profiles.profile_harness(profile), profile)


__all__ = [
    "ADAPTERS", "CLAUDE", "HARNESS_CLAUDE", "METHODS", "PROTOCOL",
    "Adapter", "ClaudeAdapter", "adapter", "adapter_for",
]
