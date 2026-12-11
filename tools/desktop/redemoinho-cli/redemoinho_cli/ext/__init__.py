"""Versioned extension contract: `api`, `manifest` and `loader`.

The number in `api.API_VERSION` is checked against every manifest before a command is listed or
called. Keep the package small: it is the public surface an extension may import.
"""

from redemoinho_cli.ext.api import API_VERSION, EXTENSION_FAILURE, Context, Out, Paths

__all__ = ["API_VERSION", "EXTENSION_FAILURE", "Context", "Out", "Paths"]
