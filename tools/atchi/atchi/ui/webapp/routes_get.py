"""The GET routes of the API: `_get_api` — the permission each read demands, and
the dispatch to what it reads (the shell, the catalogue, the library's tree and
files, the search, the events, the Vault's listing and the tables).

Moved out of `app.py` (B-6) without a change of behaviour. `GetRoutes` is a
mixin (no `__init__`) the `Handler` inherits: it reads `_json`, `_in`, `_gate`,
`_may`, `_table_actions` and the other `_get_*` of the sibling mixins from the
`Handler`. This module does not import `app` at the top.
"""

from __future__ import annotations

from atchi.core import permissions, strongbox
from atchi.data import schema
from atchi.prose import payload as shape
from atchi.ui.webapp.entry import catalogue_payload, entry_payload, state_payload
from atchi.ui.webapp.routes_base import RouteBase

# The overlay shows a screenful, not the folder: the engine stops at this many.
SEARCH_LIMIT = 50


class GetRoutes(RouteBase):
    def _get_api(self, rest: list[str], query: dict) -> None:
        # Who is in: the page asks this before it has a session, and the
        # entrance cannot be drawn without it.
        if rest == ["session"]:
            self._json(entry_payload(self._in(), asks=self.server.asks))
            return

        if not self._gate():
            return

        # Every route below DEMANDS a permission, and the object is the route's
        # own: the shell reads the settings it draws, `Arquivos/` reads prose,
        # and a table route reads the table it names — the action being the one
        # the route performs (`list` for a listing). The demand is written HERE,
        # at the route, because the route is what knows it.
        if rest == ["state"]:
            if not self._may("setting:read"):
                return
            self._json(state_payload())
            return

        if rest == ["catalogue"]:
            # The closed list is the ROLE table's vocabulary: a screen that moves
            # a role reads it to draw the picker, so reading it is `role:list` —
            # the same permission that lets the person read the roles it names.
            if not self._may("role:list"):
                return
            self._json(catalogue_payload())
            return

        if rest == ["strongbox"]:
            # The list, and only the list — what seals is the vigia, not a gesture
            # of this route.
            if not self._may("strongbox:read"):
                return
            self._json({"files": [{"path": path} for path in strongbox.listed()]})
            return

        if rest == ["strongbox", "download"]:
            # The link `_post_strongbox_open` minted, walked once. The same
            # `strongbox:read` as above: a plain navigation carries the session
            # cookie like any other, and the token by itself is not proof of WHO
            # the person is — it is proof of WHICH file, once.
            if not self._may("strongbox:read"):
                return
            self._get_strongbox_download(query.get("token", [""])[0])
            return

        if len(rest) == 2 and rest[0] == "table":
            table = rest[1]
            if schema.of(table) is None:
                # A table the folder does not declare is a 404 and never a 403:
                # the objects that ARE a table are the DECLARED ones, so the
                # catalogue names no permission for this name and nobody could
                # carry it — refusing it as a permission would be pretending a
                # row exists to be denied.
                self._json({"error": f"unknown table: {table}"}, 404)
                return
            # The permission is the ACTION's, read from the catalogue like the
            # write route's: a table may narrow itself, and a route composing
            # `table:list` would demand a permission the catalogue does not have
            # — which fails CLOSED, and would refuse the administrator the very
            # table the catalogue says is theirs.
            if not self._may(permissions.needed(table, "list")):
                return
            payload = shape.table_payload(table, show_all="all" in query)
            payload["actions"] = self._table_actions(table)
            self._json(payload)
            return

        self._not_found()
