"""Git for `redemoinho publish`, without trusting the repo it publishes.

The current repo is only *read* (names, ids, the raw origin URL). Everything that touches the network
or the working tree runs in a throwaway bare repo that borrows the objects: its config is empty and
the global and system configs are off, so no hook, helper, URL rewrite, ssh command, filter or
fsmonitor of the published repo (or of `~/.config/git`) is ever run.
"""
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from publish_config import Refusal

SAFE = ("-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
        "-c", "core.attributesFile=/dev/null", "-c", "core.commitGraph=false",
        "-c", "credential.helper=", "-c", "http.followRedirects=false", "-c", "push.gpgSign=false")
OWNER = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*")
NAME = re.compile(r"(?!\.\.?$)[A-Za-z0-9._-]+")
HOST = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
SCP = re.compile(r"(?:(?P<user>[A-Za-z0-9._-]+)@)?(?P<host>[A-Za-z0-9][A-Za-z0-9._-]*):(?!//)(?P<path>.+)")


def git_env(context):
    env = context.base_env()
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null", XDG_CONFIG_HOME="/dev/null",
               GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1", GIT_OPTIONAL_LOCKS="0",
               GIT_ALLOW_PROTOCOL=context.protocols)
    ssh = context.tool("ssh")
    if ssh:
        env["GIT_SSH_COMMAND"] = f"{ssh} -o BatchMode=yes"
    return env


def run(context, args, cwd, check=True, env=None, pass_fds=()):
    git = context.tool("git")
    if not git:
        raise Refusal("missing_tool", tool="git")
    result = subprocess.run([git, *SAFE, *args], cwd=str(cwd), env=env or git_env(context),
                            capture_output=True, text=True, errors="replace", timeout=900,
                            pass_fds=pass_fds)
    if check and result.returncode != 0:
        raise Refusal("git", command=args[0] if args[0] != "-c" else "git",
                      error=redact_url((result.stdout + result.stderr).strip()))
    return result


def redact_url(text):
    return re.sub(r"(\w+://)[^/@\s]+@", r"\1***@", text)


class Source:
    """The repo of the current folder, read only."""

    def __init__(self, context):
        self.context = context
        found = run(context, ["rev-parse", "--show-toplevel"], context.cwd, check=False)
        if found.returncode != 0:
            raise Refusal("no_repo")
        self.top = Path(found.stdout.strip())
        head = run(context, ["symbolic-ref", "-q", "HEAD"], context.cwd, check=False)
        ref = head.stdout.strip()
        if head.returncode != 0 or not ref.startswith("refs/heads/"):
            raise Refusal("detached")
        self.branch = ref[len("refs/heads/"):]
        if (self.branch.startswith("-") or ":" in self.branch or run(
                context, ["check-ref-format", ref], context.cwd, check=False).returncode != 0):
            raise Refusal("branch_name", branch=self.branch)
        tip = run(context, ["rev-parse", "--verify", "-q", ref + "^{commit}"], context.cwd, check=False)
        if tip.returncode != 0:
            raise Refusal("no_commit", branch=self.branch)
        self.sha = tip.stdout.strip()
        urls = run(context, ["config", "--local", "--get-all", "remote.origin.url"],
                   context.cwd, check=False).stdout.splitlines()
        if len(urls) != 1:
            raise Refusal("origin")
        self.url = urls[0]

    def path(self, *args):
        value = run(self.context, ["rev-parse", "--path-format=absolute", *args], self.context.cwd)
        return Path(value.stdout.strip())


class Remote:
    """The origin URL, parsed. `kind` is github, host (any other network remote) or local."""

    def __init__(self, url, allow_local):
        self.url = self.push_url = url
        self.kind, self.host, self.owner, self.name = "host", "", "", ""
        if url.startswith("-") or "::" in url or any(c.isspace() or ord(c) < 32 for c in url):
            raise Refusal("url")
        scp = None
        if "://" in url:
            try:
                parts = urlsplit(url)
                port = parts.port
            except ValueError:
                raise Refusal("url")
            if parts.scheme not in ("https", "ssh"):
                raise Refusal("url")
            if parts.password is not None or parts.query or parts.fragment:
                raise Refusal("url_secret")
            self.host, path = (parts.hostname or ""), parts.path
            if (parts.username or "").startswith("-"):
                raise Refusal("url")
        else:
            scp = SCP.fullmatch(url)
            if not scp:
                if allow_local and os.path.isabs(url):
                    self.kind = "local"
                    return
                raise Refusal("url")
            self.host, path, port = scp["host"], scp["path"], None
            if (scp["user"] or "").startswith("-"):
                raise Refusal("url")
        if not HOST.fullmatch(self.host):
            raise Refusal("url")
        self.host = self.host.lower()
        if self.host != "github.com":
            return
        pieces = path.strip("/").split("/")
        if len(pieces) == 2 and pieces[1].endswith(".git"):
            pieces[1] = pieces[1][:-4]
        if port is not None or len(pieces) != 2 or not OWNER.fullmatch(pieces[0]) \
                or not NAME.fullmatch(pieces[1]):
            raise Refusal("url")
        self.kind, (self.owner, self.name) = "github", pieces
        if url.startswith("https://"):
            self.push_url = f"https://github.com/{self.owner}/{self.name}.git"


class Sandbox:
    """The throwaway repo that holds one branch at one commit and talks to the remote."""

    def __init__(self, source):
        self.context, self.source = source.context, source
        parent = self.context.state_dir() / "tmp"       # not /tmp: a sandboxed session writes there
        parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = Path(tempfile.mkdtemp(dir=parent))

    def __enter__(self):
        source = self.source
        try:
            common = source.path("--git-common-dir")
            form = run(self.context, ["rev-parse", "--show-object-format"], self.context.cwd).stdout.strip()
            run(self.context, ["init", "--bare", "--quiet", "--template=",
                               f"--object-format={form}", str(self.path)], self.path)
            info = self.path / "objects" / "info"
            info.mkdir(parents=True, exist_ok=True)
            (info / "alternates").write_text(f"{common / 'objects'}\n", encoding="utf-8")
            if (common / "shallow").is_file():
                shutil.copyfile(common / "shallow", self.path / "shallow")
            self.git("update-ref", f"refs/heads/{source.branch}", source.sha)
            self.git("symbolic-ref", "HEAD", f"refs/heads/{source.branch}")
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        shutil.rmtree(self.path, ignore_errors=True)

    def git(self, *args, **options):
        return run(self.context, list(args), self.path, **options)

    def uncommitted(self):
        """Changed and untracked files, seen with a copy of the index and none of the repo's config."""
        index = self.source.path("--git-path", "index")
        if index.is_file():
            shutil.copy2(index, self.path / "index")
        exclude = self.source.path("--git-common-dir") / "info" / "exclude"
        if exclude.is_file():
            (self.path / "info").mkdir(exist_ok=True)
            shutil.copyfile(exclude, self.path / "info" / "exclude")
        ignore = self.context.home / ".config" / "git" / "ignore"
        result = self.git("-c", "core.bare=false", "-c", f"core.excludesFile={ignore}",
                          f"--git-dir={self.path}", f"--work-tree={self.source.top}", "status",
                          "--porcelain=v1", "-z", "--ignore-submodules=all", "--no-renames",
                          check=False)
        if result.returncode != 0:
            return None
        return [entry for entry in result.stdout.split("\0") if entry]

    def remote_refs(self, url, auth):
        """(default branch or None, {branch: id}) as the remote answers now."""
        result = self.git(*auth.args, "ls-remote", "--symref", "--", url,
                          env=auth.env, pass_fds=auth.fds)
        default, heads = None, {}
        for line in result.stdout.splitlines():
            value, _, name = line.partition("\t")
            if value.startswith("ref: refs/heads/") and name == "HEAD":
                default = value[len("ref: refs/heads/"):]
            elif name.startswith("refs/heads/"):
                heads[name[len("refs/heads/"):]] = value
        return default, heads

    def outgoing(self, heads):
        """Rev arguments that select what a push sends: the tip, minus what the remote already has."""
        known = [value for value in dict.fromkeys(heads.values())
                 if self.git("cat-file", "-e", value + "^{commit}", check=False).returncode == 0]
        return [self.source.sha, *("^" + value for value in known)]

    def push(self, url, auth):
        ref = f"refs/heads/{self.source.branch}"
        self.git(*auth.args, "push", "--porcelain", "--no-follow-tags", "--", url, f"{ref}:{ref}",
                 env=auth.env, pass_fds=auth.fds)


class Auth:
    """Hands the token to git through an anonymous in-memory file: never argv, environment or disk."""

    def __init__(self, context, token=None):
        self.env, self.args, self.fds = git_env(context), [], ()
        self.fd = None
        if token:
            self.fd = os.memfd_create("publish-credential")
            os.write(self.fd, f"username=x-access-token\npassword={token}\n".encode())
            helper = f'!f() {{ test "$1" != get || cat /proc/self/fd/{self.fd}; }}; f'
            self.args = ["-c", f"credential.https://github.com.helper={helper}"]
            self.fds = (self.fd,)

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
