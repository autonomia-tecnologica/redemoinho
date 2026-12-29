"""`redemoinho auth` and `redemoinho reminder`: the short grant and what it allows.

The password is typed only in the browser, at Authelia. The grant is kept in the
runtime folder of the session (tmpfs, 0600) and is useless without the admin
certificate of this machine. The API address comes from the instance, never from
the stored grant.
"""
import datetime as dt
import json
import os
import re
import secrets
import sys
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from redemoinho_auth import session_node
from redemoinho_cli.ext import api

PROGRAM = "redemoinho"
WAIT = 300


def backend(repo):
    folder = str(Path(repo) / "apps" / "redemoinho" / "backend")
    if folder not in sys.path:
        sys.path.insert(0, folder)
    import pki
    import session

    return pki, session


def api_url():
    path = api.house_values.instance_root() / "apps" / "redemoinho" / "config.json"
    try:
        url = json.loads(path.read_text(encoding="utf-8")).get("api_url")
    except (OSError, ValueError, AttributeError):
        url = None
    return url.rstrip("/") if isinstance(url, str) and url.startswith("https://") else None, path


def ssh_target():
    """`user@host` of the server this login opens SSH to, when the instance declares one."""
    path = api.house_values.instance_root() / "apps" / "redemoinho" / "config.json"
    try:
        target = json.loads(path.read_text(encoding="utf-8")).get("ssh_host")
    except (OSError, ValueError, AttributeError):
        return None
    return target if isinstance(target, str) and re.fullmatch(r"[a-z_][\w-]*@[\w.:-]+", target) else None


def grant_file(ctx):
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    folder = Path(runtime) / "redemoinho" if runtime else ctx.paths.state
    return folder / "grant.json"


def save(ctx, document):
    path = grant_file(ctx)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(document, handle)


def load(ctx):
    """The stored grant while it has not expired, else None."""
    try:
        document = json.loads(grant_file(ctx).read_text(encoding="utf-8"))
        return document if document["expires_at"] > time.time() and document["token"] else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def call(pki, url, path, **kw):
    directory = pki.config_dir()
    return pki.admin_request(url, path, directory / "admin.pem", directory / "admin.key",
                             directory / pki.CA_CERT, **kw)


def until(stamp):
    return dt.datetime.fromtimestamp(stamp).strftime("%H:%M")


def wait_code(server, seconds=WAIT):
    """The one-time code Authelia sends back through the API, on loopback."""
    deadline = time.monotonic() + seconds
    while server.code is None and time.monotonic() < deadline:
        server.timeout = max(0.1, deadline - time.monotonic())
        server.handle_request()
    return server.code


def listener(page):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            parts = urllib.parse.urlsplit(self.path)
            code = urllib.parse.parse_qs(parts.query).get("code", [""])[0]
            ok = parts.path == "/callback" and bool(code)
            body = (page if ok else "").encode("utf-8")
            self.send_response(200 if ok else 404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            if ok:
                self.server.code = code

        def log_message(self, fmt, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.code = None
    return server


def login(ctx, pki, session, url, opener=webbrowser.open):
    verifier = secrets.token_urlsafe(48)
    server = listener(ctx.t("auth.page"))
    try:
        query = urllib.parse.urlencode({"port": server.server_address[1],
                                        "challenge": session.challenge_of(verifier)})
        address = f"{url}/api/auth/start?{query}"
        ctx.out.say(ctx.t("auth.open", url=address))
        opener(address)
        code = wait_code(server)
    finally:
        server.server_close()
    if code is None:
        ctx.out.err(ctx.t("auth.timeout"))
        return 1
    failed = 0
    try:
        grant = call(pki, url, "/api/auth/token", body={"code": code, "verifier": verifier})
        save(ctx, grant)
        ctx.out.say(ctx.t("auth.done", user=grant["user"], until=until(grant["expires_at"])))
    except pki.EnrollError as exc:
        # The SSH login is a separate door: a refused API grant does not close it.
        ctx.out.err(ctx.t("auth.error", detail=str(exc)))
        failed = 1
    target = ssh_target()
    if target is None:
        return failed
    ctx.out.say(ctx.t("auth.ssh", target=target))
    if not session_node.start(target):
        ctx.out.err(ctx.t("auth.ssh_failed", target=target))
        return 1
    ctx.out.say(ctx.t("auth.ssh_done", target=target))
    return failed


def status(ctx, pki, url):
    grant = load(ctx)
    if grant is None:
        ctx.out.say(ctx.t("auth.none", program=PROGRAM))
        return 1
    answer = call(pki, url, "/api/auth/session", token=grant["token"])
    ctx.out.say(ctx.t("auth.status", user=answer["user"], until=until(answer["expires_at"])))
    return 0


def logout(ctx, pki, url):
    session_node.stop()
    grant = load(ctx)
    try:
        if grant is not None:
            call(pki, url, "/api/auth/logout", token=grant["token"], body={})
    finally:
        grant_file(ctx).unlink(missing_ok=True)
    ctx.out.say(ctx.t("auth.out"))
    return 0


def parse_when(raw, now=None):
    """`AAAA-MM-DD HH:MM`, or `HH:MM` for the next time the clock shows it; local time zone."""
    now = (now or dt.datetime.now()).replace(tzinfo=None)
    try:
        if len(raw) <= 5:
            clock = dt.datetime.strptime(raw, "%H:%M")
            moment = now.replace(hour=clock.hour, minute=clock.minute, second=0, microsecond=0)
            if moment <= now:
                moment += dt.timedelta(days=1)
        else:
            moment = dt.datetime.strptime(raw, "%Y-%m-%d %H:%M")
    except ValueError:
        return None
    return moment.astimezone()


def parse_add(args):
    """`add TITLE --at WHEN [--list NAME]` as (title, when, list), or None."""
    words, options = [], {"--at": "", "--list": ""}
    items = iter(args[1:])
    for item in items:
        if item in options:
            options[item] = next(items, "")
        else:
            words.append(item)
    title = " ".join(words).strip()
    if args[:1] != ["add"] or not title or not options["--at"]:
        return None
    return title, options["--at"], options["--list"]


def add(ctx, pki, url, title, when, wanted):
    moment = parse_when(when)
    if moment is None:
        ctx.out.err(ctx.t("reminder.when"))
        return 2
    grant = load(ctx)
    if grant is None:
        ctx.out.err(ctx.t("auth.none", program=PROGRAM))
        return 1
    created = call(pki, url, "/api/reminders", token=grant["token"],
                   body={"title": title, "due": moment.isoformat(), "list": wanted})
    ctx.out.say(ctx.t("reminder.done", list=created["list"],
                      due=moment.strftime("%d/%m/%Y %H:%M")))
    return 0


def usage(ctx, args, key):
    asked = args[:1] in ([], ["-h"], ["--help"])
    (ctx.out.say if asked else ctx.out.err)(ctx.t(key, program=PROGRAM))
    return 0 if asked else 2


def guarded(ctx, action):
    """Runs `action(pki, session, url)` with the common failures turned into messages."""
    url, config = api_url()
    if url is None:
        ctx.out.err(ctx.t("auth.no_url", path=str(config)))
        return 1
    pki, session = backend(ctx.paths.repo)
    try:
        return action(pki, session, url)
    except pki.EnrollError as exc:
        ctx.out.err(ctx.t("auth.error", detail=str(exc)))
        return 1
    except (KeyboardInterrupt, EOFError):
        ctx.out.err(ctx.t("auth.cancelled"))
        return 130


def main(ctx, argv):
    args = list(argv)
    actions = {"login": lambda p, s, u: login(ctx, p, s, u),
               "status": lambda p, s, u: status(ctx, p, u),
               "logout": lambda p, s, u: logout(ctx, p, u)}
    if len(args) != 1 or args[0] not in actions:
        return usage(ctx, args, "auth.help")
    return guarded(ctx, actions[args[0]])


def reminder(ctx, argv):
    args = list(argv)
    parsed = parse_add(args)
    if parsed is None:
        return usage(ctx, args, "reminder.help")
    return guarded(ctx, lambda pki, session, url: add(ctx, pki, url, *parsed))
