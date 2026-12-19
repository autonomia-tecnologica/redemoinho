"""`redemoinho publish`: send the current branch to `origin` and open the pull request.

It exists so an AI session can use the person's credential without receiving it (sec-200, arch-053).
It refuses the main branch (unless the instance declares the repo), and has no way to force, tag,
delete or merge. Exit codes: 0 done, 1 refused or failed, 2 usage, 3 checks inconclusive.
"""
import argparse
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

import publish_github as github
from publish_config import Context, Log, Refusal, github_token, load_policy, POLICY_RELATIVE
from publish_git import Auth, Remote, Sandbox, Source, redact_url
from redemoinho_cli.base.i18n import t

FORBIDDEN = ("-f", "-d", "--force", "--force-with-lease", "--force-if-includes", "--tags", "--tag",
             "--follow-tags", "--delete", "--mirror", "--all", "--prune", "--merge")
BODY_LIMIT = 65536
POLL_SECONDS = 15
NO_CHECKS_SECONDS = 120
# Same rule as the commit hook: no co-author or tool trace, and the last line is the attribution.
ATTRIBUTION = "AI Generated"
TRACE = re.compile(r"^\s*co-authored-by:|generated with|noreply@anthropic\.com|🤖", re.I | re.M)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Refusal("usage", error=message)


def parse(argv):
    parser = _Parser(prog="redemoinho publish", allow_abbrev=False, description=t("publish.help"))
    parser.add_argument("--title", help=t("publish.help.title"))
    parser.add_argument("--body-file", help=t("publish.help.body_file"))
    parser.add_argument("--dry-run", action="store_true", help=t("publish.help.dry_run"))
    parser.add_argument("--checks", action="store_true", help=t("publish.help.checks"))
    parser.add_argument("--timeout", type=int, default=1800, help=t("publish.help.timeout"))
    for word in argv:
        if word.split("=", 1)[0] in FORBIDDEN or word.startswith(("+", "refs/")):
            raise Refusal("forbidden", option=word)
    options = parser.parse_args(argv)
    if options.checks and (options.title or options.body_file or options.dry_run):
        raise Refusal("usage", error="--checks")
    return options


def read_body(context, source, raw):
    """The PR body. Only a file of the repo or of /tmp: publish must not post a file it was pointed at."""
    path = Path(raw) if os.path.isabs(raw) else context.cwd / raw
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        with os.fdopen(descriptor, "rb") as stream:
            real = Path(os.readlink(f"/proc/self/fd/{stream.fileno()}"))
            roots = [Path("/tmp")]
            top = source.top.resolve()
            if not context.home.resolve().is_relative_to(top):
                roots.append(top)
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode) \
                    or not any(real.is_relative_to(root) for root in roots):
                raise Refusal("body_place", path=str(path))
            data = stream.read(BODY_LIMIT + 1)
    except OSError as error:
        raise Refusal("body_read", path=str(path), error=error.strerror or "")
    if len(data) > BODY_LIMIT:
        raise Refusal("body_size", limit=BODY_LIMIT)
    return data.decode("utf-8", errors="replace")


def check_attribution(title, body):
    """A new pull request follows the commit rule; it is refused before anything is pushed."""
    if TRACE.search(f"{title}\n{body}"):
        raise Refusal("pr_trace", attribution=ATTRIBUTION)
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    if not lines or lines[-1] != ATTRIBUTION:
        raise Refusal("pr_attribution", attribution=ATTRIBUTION)


def scan(context, sandbox, env, revisions, texts):
    """gitleaks over the diffs that will be sent and over the messages, title and body."""
    gitleaks = context.tool("gitleaks")
    if not gitleaks:
        raise Refusal("missing_tool", tool="gitleaks")
    flags = ["--no-banner", "--no-color", "--redact", "--ignore-gitleaks-allow", "--verbose"]
    # The throwaway repo has no .gitleaks.toml or .gitleaksignore of the published repo.
    log_opts = " ".join(["--text", "--no-ext-diff", "--no-textconv", "--diff-merges=separate",
                         "--full-history", *revisions])
    messages = sandbox.git("log", "--format=%an <%ae>%n%B", *revisions).stdout
    for args, stdin in ((["git", *flags, f"--log-opts={log_opts}", str(sandbox.path)], ""),
                        (["stdin", *flags], "\n".join([messages, *texts]))):
        result = subprocess.run([gitleaks, *args], cwd=str(sandbox.path), env=env, input=stdin,
                                capture_output=True, text=True, errors="replace", timeout=900)
        if result.returncode != 0:
            raise Refusal("secret", report=(result.stdout + result.stderr).strip()[-4000:])


class Publisher:
    def __init__(self, context):
        self.context = context
        self.token = None
        self.entry = {"repo": "", "branch": "", "commit": ""}

    def say(self, key, stream=None, **values):
        self.emit(t(f"publish.{key}", **values), stream)

    def emit(self, text, stream=None):
        if self.token:
            text = text.replace(self.token, "***")
        print(text, file=stream or self.context.out or sys.stdout, flush=True)

    def warn(self, key, **values):
        self.say(key, stream=self.context.err or sys.stderr, **values)

    def api(self, remote, policy):
        self.token = self.token or github_token(self.context, remote.owner, policy)
        return (self.context.github or github.GitHub)(self.token)

    def open_source(self):
        source = Source(self.context)
        self.entry.update(repo=redact_url(source.url), branch=source.branch, commit=source.sha)
        remote = Remote(source.url, self.context.allow_local)
        return source, remote

    def check_host(self, remote, policy):
        if remote.kind == "host" and remote.host not in (h.lower() for h in policy["hosts"]):
            raise Refusal("host", host=remote.host, policy=str(self.context.checkout / POLICY_RELATIVE))

    # --- publish ----------------------------------------------------------------------------

    def publish(self, options, log):
        context = self.context
        source, remote = self.open_source()
        policy = load_policy(context)
        self.check_host(remote, policy)
        declared = source.url in policy["main_push"]
        if source.branch in ("main", "master") and not declared:
            raise Refusal("main", branch=source.branch)
        body = read_body(context, source, options.body_file) if options.body_file else ""

        with Sandbox(source) as sandbox:
            dirty = sandbox.uncommitted()
            if dirty is None:
                self.warn("warn.status")
            elif dirty:
                self.warn("warn.uncommitted", files="\n".join("  " + item for item in dirty))
            api = self.api(remote, policy) if remote.kind == "github" else None
            auth = Auth(context, self.token if remote.push_url.startswith("https://") else None)
            try:
                url = context.transport(remote.push_url)
                default, heads = sandbox.remote_refs(url, auth)
                repository = github.repository(api, remote) if api else {}
                mains = {"main", "master", default, repository.get("default_branch")}
                is_main = source.branch in mains
                if not declared:
                    if is_main:
                        raise Refusal("main", branch=source.branch)
                    if default is None:
                        raise Refusal("unknown_main" if heads else "empty_remote")
                elif is_main and api and repository.get("private") is not True:
                    raise Refusal("public_main")

                base = repository.get("default_branch") or default
                if api and base:
                    self.warn_unprotected(api, remote, base)
                title = options.title or sandbox.git("log", "-1", "--format=%s").stdout.strip()
                revisions = sandbox.outgoing(heads)
                scan(context, sandbox, auth.env, revisions, [title, body])

                wants_pull = api is not None and not is_main
                pull = github.open_pull(api, remote, source.branch, base) if wants_pull else None
                if wants_pull and not pull:
                    check_attribution(title, body)
                if options.dry_run:
                    count = sandbox.git("rev-list", "--count", *revisions).stdout.strip()
                    self.say("dry.push", branch=source.branch, commit=source.sha[:12],
                             url=redact_url(remote.push_url), count=count)
                    if pull:
                        self.say("pull.exists", url=pull["html_url"])
                    elif wants_pull:
                        self.say("dry.pull", base=base, title=title)
                    return "dry-run"

                log.write(**self.entry, result="push-started")
                sandbox.push(url, auth)
                self.entry["result"] = "pushed"
                self.say("pushed", branch=source.branch, commit=source.sha[:12])
            finally:
                auth.close()
        if not wants_pull:
            return "pushed"
        if pull:
            self.say("pull.exists", url=pull["html_url"])
            if options.title or options.body_file:
                self.warn("warn.pull_unchanged")
            return "pushed, pr exists"
        pull = github.create_pull(api, remote, source.branch, base, title, body)
        self.say("pull.created", url=pull["html_url"])
        return "pushed, pr created"

    def warn_unprotected(self, api, remote, base):
        try:
            if github.unprotected(api, remote, base):
                self.warn("warn.unprotected", branch=base)
        except github.ApiError as error:
            self.warn("warn.protection_unknown", branch=base, error=str(error))

    # --- checks -----------------------------------------------------------------------------

    def checks(self, options):
        context = self.context
        source, remote = self.open_source()
        if remote.kind != "github":
            raise Refusal("checks_github")
        api = self.api(remote, load_policy(context))
        base = github.repository(api, remote)["default_branch"]
        pull = github.open_pull(api, remote, source.branch, base)
        if not pull:
            raise Refusal("no_pull", branch=source.branch)
        sha = pull["head"]["sha"]
        self.entry["commit"] = sha
        self.say("checks.head", url=pull["html_url"], commit=sha[:12])
        if sha != source.sha:
            self.warn("warn.head_differs", local=source.sha[:12])
        start, previous = context.clock(), None
        while True:
            found = github.checks(api, remote, sha)
            done = bool(found) and all(state != "pending" for _, state in found)
            if found != previous:
                for name, state in found:
                    self.say(f"checks.{state}", name=name)
                if done:             # silence here looked like a hang
                    self.say("checks.confirming", seconds=POLL_SECONDS)
            elif done:               # the same finished list twice: no late check appeared
                break
            previous = found
            waited = context.clock() - start
            if not found and waited >= NO_CHECKS_SECONDS:
                self.warn("checks.none")
                return 3, "checks none"
            if waited >= options.timeout:
                self.warn("checks.timeout", seconds=options.timeout)
                return 3, "checks timeout"
            context.sleep(POLL_SECONDS)
        if any(state == "fail" for _, state in found):
            self.warn("checks.failed")
            return 1, "checks failed"
        self.say("checks.passed")
        return 0, "checks passed"


def main(argv, context=None):
    context = context or Context()
    publisher = Publisher(context)
    log, code, result = None, 1, "error"
    try:
        if {"-h", "--help"} & set(argv):          # help needs no log: nothing is attempted
            parse(["--help"])
        log = Log(context)
        options = parse(list(argv))
        if options.checks:
            code, result = publisher.checks(options)
        else:
            result = publisher.publish(options, log)
            code = 0
    except SystemExit as stop:                    # --help
        return stop.code or 0
    except Refusal as refusal:
        code = 2 if refusal.code == "usage" else 1
        result = f"refused: {refusal.code}"
        publisher.emit(str(refusal), context.err or sys.stderr)
    except github.ApiError as error:
        result = f"error: api {error.status}"
        publisher.warn("error.api", error=str(error))
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError) as error:
        result = f"error: {type(error).__name__}"
        publisher.warn("error.unexpected", kind=type(error).__name__)
    if publisher.entry.get("result") == "pushed" and code != 0:
        result = f"pushed, then {result}"
    if log:
        try:
            log.write(**{**publisher.entry, "result": result})
        except OSError:
            publisher.warn("warn.log")
    return code
