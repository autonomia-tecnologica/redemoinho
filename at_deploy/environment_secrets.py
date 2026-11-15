"""The Main Key's part of the container path (§4): read, checked, derived, handed over.

The WebApp's container needs the derived keys of the vault (`WEBAPP_KEY_ENV` and
`STRONGBOX_KEY_ENV`), and they come from the Main Key, which is asked once per boot.
This module asks for it, checks it against what `Cofre/` already holds, and derives
the two keys the container is handed. **Nothing is drawn or written here**: the gate's
secret and the identity provider's values left with Caddy and Authelia ().
"""

from __future__ import annotations

import base64
from pathlib import Path

from at.core import strongbox
from at.encryption import vault
from at.i18n import tr
from at_deploy.environment_base import NO_ANSWER, UNREADABLE, Ask


def _cofre_files() -> tuple[Path, ...]:
    """The `.enc` of `Cofre/`: the values this product sealed with the Main Key.

    They are the check. A Main Key that opens them is the one the folder was sealed
    with; one that does not is refused before any container starts. Nothing else of
    the folder is sealed by the deploy, so nothing else is asked.
    """
    root = strongbox.folder()
    return tuple(root / name for name in strongbox.listed())


def _sealed_somewhere() -> bool:
    """Whether `Cofre/` already holds a sealed value to check the Main Key against."""
    return bool(_cofre_files())


def _not_opened(key: bytes) -> Path | None:
    """The first sealed value this key does NOT open, or `None` when it opens them all."""
    scoped = vault.derived_key(key, strongbox.SCOPE)
    for where in _cofre_files():
        if strongbox.open_file(where, scoped) is None:
            return where
    return None


def _ask_phrase(secret: Ask) -> bytes | None:
    """The Main Key read and checked: the derived master key, or `None`.

    Read ONCE per boot, and it lives for the call only. A folder with nothing sealed
    has nothing to check against, so the first time the Main Key is read twice, as
    the first administrator's credential is (`at-cli admin`): a key that seals cannot
    be checked afterwards, and a typo would cost exactly what it sealed.
    """
    main_key = secret(tr("services.phrase"))
    try:
        key = vault.vault_key(main_key)
    except vault.MainKeyRefused:
        print(tr("secrets.error.phrase", min=vault.MINIMUM))
        return None
    if not _sealed_somewhere() and secret(tr("services.phrase.again")) != main_key:
        print(tr("services.phrase.mismatch"))
        return None
    where = _not_opened(key)
    if where is not None:
        print(tr("services.phrase.unopened", where=where))
        return None
    return key


def unlock(secret: Ask | None) -> tuple[bytes | None, str | None]:
    """The derived master key for a boot that hands the WebApp its keys, or the refusal.

    Every boot of the container needs the keys, so every boot asks. `secret` is the
    no-echo reader; without a terminal nothing is read and nothing starts.
    """
    if secret is None:
        print(tr("services.phrase.no_tty"))
        return None, NO_ANSWER
    key = _ask_phrase(secret)
    if key is None:
        return None, UNREADABLE
    return key, None


def derived_b64(key: bytes, scope: str) -> str:
    """A derived key, encoded for the one trip it takes: inside an env var."""
    return base64.urlsafe_b64encode(vault.derived_key(key, scope)).decode("ascii")
