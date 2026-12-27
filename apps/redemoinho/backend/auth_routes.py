"""Routes of the CLI login and of what the grant allows.

A mixin of the HTTP handler: certificate checks, JSON and responses come from it
(`_route_admin`, `_read_json`, `_send`, `_client_ip`) and `api` is the application.
"""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

import reminders
from log import log
from session import AuthError, Grant


class AuthRoutes:
    def _route_grant(self, action) -> None:
        """Admin certificate (possession) plus the grant of a recent password login."""
        def run(path: str, device) -> None:
            scheme, _, token = (self.headers.get("Authorization") or "").partition(" ")
            grant = self.api.auth.grant(token, device.serial) if scheme == "Bearer" else None
            if grant is None:
                self._send(401, {"error": "sem concessão válida; rode `redemoinho auth login`"})
                return
            action(token, grant)

        self._route_admin(run, "")

    def _redirect(self, url: str) -> None:
        self.send_response(302)
        self.send_header("Location", url)
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

    def _query(self, name: str) -> str:
        return parse_qs(urlsplit(self.path).query).get(name, [""])[0]

    # ---------------------------------------------------------- login da CLI

    def _auth_start(self) -> None:
        if not self.api.auth.enabled:
            self._send(503, {"error": "login não configurado nesta API"})
            return
        if not self.api.login_limiter.allow(self._client_ip()):
            self._send(429, {"error": "muitos pedidos de login"})
            return
        try:
            self._redirect(self.api.auth.start(self._query("port"), self._query("challenge")))
        except AuthError as exc:
            self._send(400, {"error": str(exc)})

    def _auth_callback(self) -> None:
        if not self.api.auth.enabled:
            self._send(503, {"error": "login não configurado nesta API"})
            return
        try:
            self._redirect(self.api.auth.finish(self._query("code"), self._query("state")))
        except AuthError as exc:
            log(f"login recusado: {exc}")
            self._send(401, {"error": str(exc)})

    def _auth_token(self, path: str, device) -> None:
        document = self._read_json()
        if document is None:
            return
        try:
            token, grant = self.api.auth.redeem(
                str(document.get("code", "")), str(document.get("verifier", "")), device.serial)
        except AuthError as exc:
            log(f"código de login recusado para {device.common_name!r}")
            self._send(401, {"error": str(exc)})
            return
        log(f"concessão aberta para {grant.user!r}")
        self._send(200, {"token": token, "user": grant.user, "expires_at": grant.expires_at})

    def _auth_session(self, token: str, grant: Grant) -> None:
        self._send(200, {"user": grant.user, "expires_at": grant.expires_at})

    def _auth_logout(self, token: str, grant: Grant) -> None:
        self.api.auth.revoke(token)
        log(f"concessão encerrada para {grant.user!r}")
        self._send(200, {"state": "revoked"})

    def _reminder_add(self, token: str, grant: Grant) -> None:
        document = self._read_json()
        if document is None:
            return
        try:
            created = reminders.add(
                self.api.config.radicale_url, grant.user, document.get("title"), document.get("due"),
                document.get("list", ""), self.api.config.timeout)
        except reminders.ReminderError as exc:
            self._send(exc.status, {"error": str(exc)})
            return
        log(f"lembrete criado para {grant.user!r}")
        self._send(201, created)
