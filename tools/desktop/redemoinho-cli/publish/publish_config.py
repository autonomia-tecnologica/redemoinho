"""What `redemoinho publish` trusts: the context, the instance policy, the credential and the log.

Everything is located from this checkout and from the account's home in the password database, never
from the environment of the caller: an AI session chooses its environment and the current repo. The
policy and the code are still files of the checkout; only the operating system can keep a session
from writing them (see the CLI documentation).
"""
import json
import os
import pwd
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from redemoinho_cli.base import yaml_min
from redemoinho_cli.base.i18n import t

# The installed binary (see install.sh) reads the root-owned policy, never a checkout.
INSTALLED = Path("/usr/local/lib/redemoinho/publish")
CHECKOUT = INSTALLED if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[4]
POLICY_RELATIVE = Path("instance") / "publish.yaml"
VAULT_RELATIVE = Path("instance") / "dotfiles" / "secrets.enc.yaml"
POLICY_KEYS = ("main_push", "hosts", "personal_credential_owners")


class Refusal(Exception):
    """Something publish will not do, or could not do. `code` goes to the log; the text is pt-BR."""

    def __init__(self, code, **values):
        self.code = code
        super().__init__(t(f"publish.refuse.{code}", **values))


def account_home():
    return Path(pwd.getpwuid(os.getuid()).pw_dir)


@dataclass
class Context:
    """Every outside thing publish touches; tests replace them, the command line never does."""

    cwd: Path = field(default_factory=Path.cwd)
    checkout: Path = CHECKOUT
    home: Path = field(default_factory=account_home)
    tool_dirs: tuple = ()
    protocols: str = "https:ssh"
    allow_local: bool = False                 # a local remote runs its hooks: tests only
    transport: object = staticmethod(lambda url: url)
    github: object = None                     # factory(token) -> API client
    sleep: object = staticmethod(time.sleep)
    clock: object = staticmethod(time.monotonic)
    out: object = None
    err: object = None

    def dirs(self):
        return self.tool_dirs or ("/usr/bin", "/bin", "/usr/local/bin", str(self.home / ".local" / "bin"))

    def tool(self, name):
        """Absolute path of `name` in the trusted folders, or None; the caller's PATH is not used."""
        for folder in self.dirs():
            path = Path(folder) / name
            if path.is_file() and os.access(path, os.X_OK):
                return str(path)
        return None

    def base_env(self):
        env = {"HOME": str(self.home), "PATH": os.pathsep.join(self.dirs()),
               "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
        if os.environ.get("SSH_AUTH_SOCK"):
            env["SSH_AUTH_SOCK"] = os.environ["SSH_AUTH_SOCK"]
        return env

    def state_dir(self):
        return self.home / ".local" / "state" / "redemoinho"


def load_policy(context):
    """{key: [text]} from instance/publish.yaml; absent means nothing is declared, broken refuses."""
    policy = {key: [] for key in POLICY_KEYS}
    path = context.checkout / POLICY_RELATIVE
    if not path.exists():
        return policy
    try:
        document = yaml_min.loads(path.read_text(encoding="utf-8")) or {}
        if not isinstance(document, dict) or set(document) - set(POLICY_KEYS):
            raise ValueError("unknown key")
        for key, value in document.items():
            if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
                raise ValueError(key)
            policy[key] = value
    except (OSError, ValueError) as error:
        raise Refusal("policy", path=str(path), error=str(error))
    return policy


def vault_key(owner):
    return f"github_{owner.lower()}_token"


def _run_secret(context, argv):
    env = context.base_env()
    # `gh` keeps the login in the desktop keyring, reached through these two.
    env.update({name: os.environ[name] for name in ("DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR")
                if name in os.environ})
    try:
        result = subprocess.run(argv, env=env, cwd=str(context.home),
                                capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    value = result.stdout.strip()
    if result.returncode != 0 or not re.fullmatch(r"[\x21-\x7e]+", value):
        return None
    return value


def github_token(context, owner, policy):
    """The token for `owner`: the vault, or the person's `gh` login only when the instance says so."""
    key = vault_key(owner)
    vault = context.checkout / VAULT_RELATIVE
    try:
        # sops keeps key names in clear text, so a missing key is told apart from a closed vault.
        stored = re.search(rf"^{re.escape(key)}:", vault.read_text(encoding="utf-8"), re.M)
    except OSError:
        stored = None
    if stored:
        sops = context.tool("sops")
        value = sops and _run_secret(context, [sops, "-d", "--extract", f'["{key}"]', str(vault)])
        if not value:
            raise Refusal("vault_closed", name=key)
        return value
    if owner.lower() in (name.lower() for name in policy["personal_credential_owners"]):
        gh = context.tool("gh")
        value = gh and _run_secret(context, [gh, "auth", "token", "--hostname", "github.com"])
        if not value:
            raise Refusal("gh_login")
        return value
    raise Refusal("no_token", owner=owner, name=key, policy=str(context.checkout / POLICY_RELATIVE))


class Log:
    """One JSON line per step of an attempt, outside every repo. Opening fails closed."""

    def __init__(self, context):
        self.path = context.state_dir() / "publish.log"
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            os.close(os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600))
        except OSError as error:
            raise Refusal("log", path=str(self.path), error=error.strerror or "")

    def write(self, **entry):
        entry = {"when": datetime.now(timezone.utc).isoformat(timespec="seconds"), **entry}
        with open(self.path, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
