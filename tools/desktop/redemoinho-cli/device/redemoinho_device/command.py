"""`redemoinho device`: list, approve and deny the enrollment requests of the Redemoinho API.

The person picks a request by typing the start of the nonce shown on the device screen. The nonce is
never printed here: anyone who reaches the API can create a request and choose its name, so the
screen of the device in hand is what tells the right one apart. The CA key stays on the desktop and
needs the passphrase (apps/redemoinho/backend/pki.py).
"""
import getpass
import json
import sys
import tempfile
from pathlib import Path

from redemoinho_cli.ext import api

PROGRAM = "redemoinho"
PREFIX = 8
ACTIONS = ("list", "approve", "deny")


def say(ctx, message, **kw):
    ctx.out.say(ctx.t(message, **kw))


def warn(ctx, message, **kw):
    ctx.out.err(ctx.t(message, **kw))


def backend(repo):
    folder = str(Path(repo) / "apps" / "redemoinho" / "backend")
    if folder not in sys.path:
        sys.path.insert(0, folder)
    import pki

    return pki


def api_url():
    """(url or None, config path) from the instance config of the app."""
    path = api.house_values.instance_root() / "apps" / "redemoinho" / "config.json"
    try:
        url = json.loads(path.read_text(encoding="utf-8")).get("api_url")
    except (OSError, ValueError, AttributeError):
        url = None
    return url if isinstance(url, str) and url.startswith("https://") else None, path


def clean(text):
    """The request comes from an unauthenticated caller: nothing of it may drive the terminal."""
    return "".join(c for c in str(text) if c.isprintable())[:64]


def run(ctx, pki, action, url):
    directory = pki.config_dir()
    admin = (directory / "admin.pem", directory / "admin.key", directory / pki.CA_CERT)
    pending = pki.admin_request(url, "/api/enroll", *admin)["pending"]
    if not pending:
        say(ctx, "device.none")
        return 0
    say(ctx, "device.pending")
    for request in pending:
        say(ctx, "device.item", device=clean(request["device"]), created_at=clean(request["created_at"]))
    if action == "list":
        return 0

    typed = input(ctx.t("device.ask", size=PREFIX)).strip()
    matches = [r for r in pending if len(typed) >= PREFIX and r["nonce"].startswith(typed)]
    if len(matches) != 1:
        warn(ctx, "device.no_match")
        return 1
    request = matches[0]
    name = clean(request["device"])

    if action == "deny":
        pki.admin_request(url, f"/api/enroll/{request['nonce']}/approve", *admin, body={"denied": True})
        say(ctx, "device.denied", device=name)
        return 0

    with tempfile.TemporaryDirectory() as folder:
        csr = Path(folder) / "device.csr"
        csr.write_text(request["csr"], encoding="utf-8")
        certificate, _path = pki.sign_csr(directory, csr, getpass.getpass("Passphrase da CA: "))
    pki.approve_enrollment(
        request["nonce"],
        certificate.public_bytes(pki.serialization.Encoding.PEM).decode("ascii"),
        url, *admin,
    )
    say(ctx, "device.approved", device=name, serial=pki.serial_hex(certificate.serial_number),
        until=certificate.not_valid_after_utc.date().isoformat())
    return 0


def main(ctx, argv):
    args = list(argv)
    if len(args) != 1 or args[0] not in ACTIONS:
        usage_ok = args[:1] in ([], ["-h"], ["--help"])
        (ctx.out.say if usage_ok else ctx.out.err)(ctx.t("device.help", program=PROGRAM))
        return 0 if usage_ok else 2
    url, config = api_url()
    if url is None:
        warn(ctx, "device.no_url", path=str(config))
        return 1
    pki = backend(ctx.paths.repo)
    try:
        return run(ctx, pki, args[0], url)
    except pki.EnrollError as exc:
        if "HTTP 404" in str(exc):
            warn(ctx, "device.old_api", program=PROGRAM)
        else:
            warn(ctx, "device.error", detail=str(exc))
        return 1
    except (KeyboardInterrupt, EOFError):
        warn(ctx, "device.cancelled")
        return 130
