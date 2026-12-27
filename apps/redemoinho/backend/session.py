"""CLI login through Authelia: pending logins, one-time codes and the short grant.

The browser leg is an authorization code flow with PKCE in which this API is the
confidential OIDC client. `prompt=login` makes Authelia ask for the password even
with an open portal session, and `auth_time` is checked against the moment the
login started, so a browser cookie alone never yields a grant.

The grant is bound to the serial of the admin certificate that redeemed it, lives
in memory (a restart of the API ends it, fail closed) and only its hash is kept.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

GRANT_TTL = 3600
LOGIN_TTL = 300
CODE_TTL = 60
PENDING_MAX = 50
MAX_REPLY = 64 * 1024
CLOCK_SKEW = 5
CALLBACK_PATH = "/api/auth/callback"
CHALLENGE_RE = re.compile(r"^[A-Za-z0-9_-]{43}$")
VERIFIER_RE = re.compile(r"^[A-Za-z0-9._~-]{43,128}$")
USER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._@-]{0,63}$")


class AuthError(Exception):
    """A login or a grant refused; the message is safe to show."""


@dataclass(frozen=True)
class Grant:
    user: str
    serial: int
    expires_at: float


def challenge_of(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _fetch(request: urllib.request.Request, timeout: float) -> dict:
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            document = json.loads(response.read(MAX_REPLY).decode("utf-8"))
    except (urllib.error.URLError, OSError, UnicodeDecodeError, ValueError) as exc:
        raise AuthError("o Authelia não respondeu como esperado") from exc
    if not isinstance(document, dict):
        raise AuthError("o Authelia não respondeu como esperado")
    return document


def _claims(id_token: object) -> dict:
    """Claims of an ID token received directly from the token endpoint over TLS.

    OIDC Core 3.1.3.7 lets the client rely on that TLS in place of the signature.
    """
    try:
        payload = str(id_token).split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (IndexError, ValueError) as exc:
        raise AuthError("ID token ilegível") from exc
    if not isinstance(claims, dict):
        raise AuthError("ID token ilegível")
    return claims


class Auth:
    def __init__(self, issuer: str, client_id: str, client_secret: str, public_url: str,
                 group: str, timeout: float = 5.0, clock=time.time):
        self.issuer = issuer.rstrip("/")
        self.client_id = client_id
        self.client_secret = client_secret
        self.public_url = public_url.rstrip("/")
        self.group = group
        self.timeout = timeout
        self.clock = clock
        self._pending: dict[str, dict] = {}
        self._codes: dict[str, dict] = {}
        self._grants: dict[str, Grant] = {}
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        secure = self.issuer.startswith(("https://", "http://127.0.0.1"))
        return bool(secure and self.client_id and self.client_secret and self.public_url)

    def _prune(self) -> None:
        now = self.clock()
        for table in (self._pending, self._codes):
            for key in [k for k, v in table.items() if v["expires"] <= now]:
                del table[key]
        for key in [k for k, v in self._grants.items() if v.expires_at <= now]:
            del self._grants[key]

    def start(self, port: str, challenge: str) -> str:
        """Authorization URL of a new login; the answer goes back to the CLI on loopback."""
        if not port.isdigit() or not 1024 <= int(port) <= 65535 or not CHALLENGE_RE.match(challenge):
            raise AuthError("pedido de login inválido")
        state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
        now = self.clock()
        with self._lock:
            self._prune()
            if len(self._pending) >= PENDING_MAX:
                raise AuthError("logins demais em andamento")
            self._pending[state] = {"port": int(port), "challenge": challenge, "nonce": nonce,
                                    "verifier": verifier, "started": now, "expires": now + LOGIN_TTL}
        query = urllib.parse.urlencode({
            "client_id": self.client_id,
            "response_type": "code",
            "scope": "openid profile groups",
            "redirect_uri": self.public_url + CALLBACK_PATH,
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge_of(verifier),
            "code_challenge_method": "S256",
            "prompt": "login",
        })
        return f"{self.issuer}/api/oidc/authorization?{query}"

    def finish(self, code: str, state: str) -> str:
        """Checks the Authelia answer and returns the loopback URL with a one-time code."""
        with self._lock:
            self._prune()
            pending = self._pending.pop(state, None)
        if pending is None or not code:
            raise AuthError("login desconhecido ou vencido; rode `redemoinho auth login` de novo")
        user = self._identify(code, pending)
        cli_code = secrets.token_urlsafe(32)
        with self._lock:
            self._codes[_hash(cli_code)] = {"user": user, "challenge": pending["challenge"],
                                            "expires": self.clock() + CODE_TTL}
        return f"http://127.0.0.1:{pending['port']}/callback?code={cli_code}"

    def _identify(self, code: str, pending: dict) -> str:
        basic = base64.b64encode(
            f"{urllib.parse.quote(self.client_id, safe='')}:"
            f"{urllib.parse.quote(self.client_secret, safe='')}".encode()).decode("ascii")
        answer = _fetch(urllib.request.Request(
            f"{self.issuer}/api/oidc/token",
            data=urllib.parse.urlencode({
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": self.public_url + CALLBACK_PATH,
                "code_verifier": pending["verifier"],
            }).encode("ascii"),
            headers={"Authorization": f"Basic {basic}",
                     "Content-Type": "application/x-www-form-urlencoded"},
        ), self.timeout)
        claims = _claims(answer.get("id_token"))
        audience = claims.get("aud")
        audience = audience if isinstance(audience, list) else [audience]
        now = self.clock()
        if (claims.get("iss") != self.issuer or self.client_id not in audience
                or claims.get("nonce") != pending["nonce"]
                or not isinstance(claims.get("exp"), (int, float)) or claims["exp"] <= now):
            raise AuthError("ID token não confere com este login")
        auth_time = claims.get("auth_time")
        if not isinstance(auth_time, (int, float)) or auth_time < int(pending["started"]) - CLOCK_SKEW:
            raise AuthError("a senha não foi digitada neste login")
        profile = _fetch(urllib.request.Request(
            f"{self.issuer}/api/oidc/userinfo",
            headers={"Authorization": f"Bearer {answer.get('access_token', '')}"},
        ), self.timeout)
        if not claims.get("sub") or profile.get("sub") != claims["sub"]:
            raise AuthError("usuário não confere com o ID token")
        groups = profile.get("groups")
        if not isinstance(groups, list) or self.group not in groups:
            raise AuthError(f"só o grupo {self.group} recebe concessão")
        user = profile.get("preferred_username")
        if not isinstance(user, str) or not USER_RE.match(user):
            raise AuthError("nome de usuário fora do formato aceito")
        return user

    def redeem(self, code: str, verifier: str, serial: int) -> tuple[str, Grant]:
        """One-time code plus the CLI verifier become the grant of that certificate."""
        with self._lock:
            self._prune()
            entry = self._codes.pop(_hash(code), None)
            if (entry is None or not VERIFIER_RE.match(verifier)
                    or not hmac.compare_digest(challenge_of(verifier), entry["challenge"])):
                raise AuthError("código de login recusado")
            token = secrets.token_urlsafe(32)
            grant = Grant(entry["user"], serial, self.clock() + GRANT_TTL)
            # One grant per certificate: a new login ends the previous one.
            for key in [k for k, v in self._grants.items() if v.serial == serial]:
                del self._grants[key]
            self._grants[_hash(token)] = grant
        return token, grant

    def grant(self, token: str, serial: int) -> Grant | None:
        with self._lock:
            self._prune()
            grant = self._grants.get(_hash(token))
        return grant if grant is not None and grant.serial == serial else None

    def revoke(self, token: str) -> None:
        with self._lock:
            self._grants.pop(_hash(token), None)
