"""Single source of the AI environment rules: what runs outside the sandbox, which credential paths a
sandboxed command may read, and which commands are allowed or denied.

The approved rules live in the versioned source `docs/harness/environment.json` and, optionally, in
`instance/harness/environment.json`, which has the same schema and is summed with the repo source for
that instance. Ids are unique across both files and the instance file never changes the repo rules.
Nothing in this module decides what a tool's own settings look like: `ai_env_render` turns the rules
into each tool's configuration. A proposal never touches either source: it waits in
`instance/harness/` until the person approves it in an interactive terminal (`ai_env_cmd`).

Rule shape (all keys required unless noted):
  id          slug, unique
  kind        sandbox_exclude | allow | deny | credential_read
  pattern     command pattern (`git push *`) or, for credential_read, an absolute or `~/` path
  category    media | lab | network | credential | tooling
  owner       the area that answers for the rule (lab, teach, git, github ...), never a person's name
  reason      why the rule exists, one sentence
  decisions   decision ids that back it (may be empty only for tooling)
  tools       optional: render only for these tools; absent means every tool
  approved    {"by": "person", "at": "YYYY-MM-DD", "via": "approve" | "migrated"} (not in proposals)
"""
import json
import os
import re
import tempfile
from pathlib import Path

from redemoinho_cli.base.i18n import t

SCHEMA = 1
KINDS = ("sandbox_exclude", "allow", "deny", "credential_read")
CATEGORIES = ("media", "lab", "network", "credential", "tooling")
SENSITIVE_CATEGORIES = ("network", "credential")
APPROVAL_VIA = ("approve", "migrated")
RULE_ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DECISION_ID = re.compile(r"^[a-z]+-\d+$")
TOOL_NAME = re.compile(r"^[a-z][a-z0-9-]*$")

# A pattern that covers a whole interpreter or shell is an umbrella, not a form of use (har-101, har-177).
UMBRELLAS = frozenset({
    "bash", "sh", "zsh", "fish", "dash", "python", "python3", "node", "perl", "ruby", "env",
    "doas", "su", "xargs", "eval", "exec", "nohup", "time", "watch", "curl", "wget", "bwrap",
})
# An exception only applies to one simple command, so a compound pattern could never match.
COMPOUND = (";", "|", "&", "<", ">", "`", "$(", "\n")
TOO_BROAD_PATHS = frozenset({"~", "/", "/home", "/etc", "/usr", "/var", "/root"})

SOURCE_RELATIVE = Path("docs") / "harness" / "environment.json"
INSTANCE_SOURCE_RELATIVE = Path("instance") / "harness" / "environment.json"
PENDING_RELATIVE = Path("instance") / "harness" / "environment-pending.json"


class EnvError(Exception):
    """A rule, a document or an operation is invalid; the message is already pt-BR."""


def repo_root():
    """The checkout: REDEMOINHO_ROOT, else the monorepo this CLI runs from."""
    return Path(os.environ.get("REDEMOINHO_ROOT") or Path(__file__).resolve().parents[6])


def source_path(root):
    return Path(root) / SOURCE_RELATIVE


def instance_source_path(root):
    return Path(root) / INSTANCE_SOURCE_RELATIVE


def pending_path(root):
    return Path(root) / PENDING_RELATIVE


def empty_document():
    return {"schema": SCHEMA, "rules": []}


def _first_word(pattern):
    return pattern.strip().split(None, 1)[0] if pattern.strip() else ""


def _command_problems(rule):
    """Problems of a command pattern: compound, umbrella, or made only of wildcards."""
    pattern = rule["pattern"]
    kind = rule["kind"]
    problems = []
    if any(mark in pattern for mark in COMPOUND):
        problems.append(("aienv.err.compound", {"id": rule["id"], "pattern": pattern}))
    stripped = pattern.replace("*", "").replace(":", "").strip()
    if not stripped:
        problems.append(("aienv.err.umbrella", {"id": rule["id"], "pattern": pattern}))
    elif kind in ("allow", "sandbox_exclude"):
        word = _first_word(pattern)
        rest = pattern.strip()[len(word):].strip()
        if word in UMBRELLAS and rest in ("", "*", ":*"):
            problems.append(("aienv.err.umbrella", {"id": rule["id"], "pattern": pattern}))
    return problems


def _path_problems(rule):
    pattern = rule["pattern"]
    problems = []
    if not (pattern.startswith("/") or pattern.partition("/")[:2] == ("~", "/")):
        problems.append(("aienv.err.path_form", {"id": rule["id"], "pattern": pattern}))
    elif "*" in pattern or pattern.rstrip("/") in TOO_BROAD_PATHS or pattern.rstrip("/").count("/") < 2:
        problems.append(("aienv.err.path_broad", {"id": rule["id"], "pattern": pattern}))
    return problems


def _approval_problems(rule):
    approved = rule.get("approved")
    if not isinstance(approved, dict):
        return [("aienv.err.not_approved", {"id": rule["id"]})]
    if approved.get("by") != "person" or approved.get("via") not in APPROVAL_VIA \
            or not DATE.match(str(approved.get("at") or "")):
        return [("aienv.err.approval_shape", {"id": rule["id"]})]
    return []


def rule_problems(rule, approved=True):
    """List of (i18n key, params) for one rule; empty means valid. `approved=False` checks a proposal."""
    if not isinstance(rule, dict):
        return [("aienv.err.rule_shape", {})]
    ident = str(rule.get("id") or "?")
    problems = []
    for key in ("id", "kind", "pattern", "category", "owner", "reason"):
        if not isinstance(rule.get(key), str) or not rule[key].strip():
            problems.append(("aienv.err.missing", {"id": ident, "field": key}))
    if problems:
        return problems
    if not RULE_ID.match(rule["id"]):
        problems.append(("aienv.err.id_form", {"id": ident}))
    if rule["kind"] not in KINDS:
        problems.append(("aienv.err.kind", {"id": ident, "kind": rule["kind"], "kinds": ", ".join(KINDS)}))
        return problems
    if rule["category"] not in CATEGORIES:
        problems.append(("aienv.err.category", {"id": ident, "category": rule["category"],
                                                 "categories": ", ".join(CATEGORIES)}))
    decisions = rule.get("decisions")
    if not isinstance(decisions, list) or not all(isinstance(d, str) and DECISION_ID.match(d) for d in decisions):
        problems.append(("aienv.err.decisions_shape", {"id": ident}))
    elif not decisions and rule["category"] != "tooling":
        problems.append(("aienv.err.decisions_missing", {"id": ident}))
    tools = rule.get("tools")
    if tools is not None and (not isinstance(tools, list) or not tools
                              or not all(isinstance(x, str) and TOOL_NAME.match(x) for x in tools)):
        problems.append(("aienv.err.tools_shape", {"id": ident}))
    problems += _path_problems(rule) if rule["kind"] == "credential_read" else _command_problems(rule)
    if rule["kind"] == "credential_read" and rule["category"] != "credential":
        problems.append(("aienv.err.credential_category", {"id": ident}))
    if approved:
        problems += _approval_problems(rule)
    elif "approved" in rule:
        problems.append(("aienv.err.proposal_approved", {"id": ident}))
    return problems


def document_problems(document, approved=True):
    if not isinstance(document, dict) or document.get("schema") != SCHEMA \
            or not isinstance(document.get("rules"), list):
        return [("aienv.err.document_shape", {"schema": SCHEMA})]
    problems, seen = [], set()
    for rule in document["rules"]:
        problems += rule_problems(rule, approved=approved)
        ident = rule.get("id") if isinstance(rule, dict) else None
        if ident in seen:
            problems.append(("aienv.err.duplicate", {"id": str(ident)}))
        seen.add(ident)
    return problems


def render_problems(problems):
    return [t(key, **params) for key, params in problems]


def load(path, approved=True):
    """The document at `path`, validated. A missing file is an empty document; a bad one raises EnvError."""
    path = Path(path)
    if not path.is_file():
        return empty_document()
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise EnvError(t("aienv.err.unreadable", path=str(path), error=str(error)))
    problems = document_problems(document, approved=approved)
    if problems:
        raise EnvError("\n".join([t("aienv.err.invalid", path=str(path))] + render_problems(problems)))
    return document


def save(path, document, approved=True):
    """Atomic write of a validated document; the file keeps one rule per block, stable order."""
    problems = document_problems(document, approved=approved)
    if problems:
        raise EnvError("\n".join(render_problems(problems)))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(document, indent=2, ensure_ascii=False) + "\n")
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def effective_rules(root, tool=None):
    """Approved rules of the repo source and the instance source, optionally the ones for `tool`.

    Both files are validated with `approved=True`; a missing instance file is an empty document and an
    id repeated across the two sources is refused instead of silently overriding a repo rule."""
    rules, seen = [], set()
    for path in (source_path(root), instance_source_path(root)):
        for rule in load(path)["rules"]:
            if rule["id"] in seen:
                raise EnvError(t("aienv.err.duplicate", id=rule["id"]))
            seen.add(rule["id"])
            rules.append(rule)
    return [rule for rule in rules if tool is None or tool in (rule.get("tools") or [tool])]


def pending_rules(root):
    return load(pending_path(root), approved=False)["rules"]


def propose(root, rule):
    """Queue a proposal. It stays inert: the source is not touched and nothing is rendered from it."""
    rule = dict(rule)
    rule.pop("approved", None)
    problems = rule_problems(rule, approved=False)
    if problems:
        raise EnvError("\n".join(render_problems(problems)))
    document = load(pending_path(root), approved=False)
    known = {r["id"] for r in document["rules"]} | {r["id"] for r in effective_rules(root)}
    if rule["id"] in known:
        raise EnvError(t("aienv.err.id_taken", id=rule["id"]))
    document["rules"].append(rule)
    save(pending_path(root), document, approved=False)
    return rule


def find_pending(root, ident):
    for rule in pending_rules(root):
        if rule["id"] == ident:
            return rule
    raise EnvError(t("aienv.err.no_pending", id=ident))


def reject(root, ident):
    find_pending(root, ident)
    document = load(pending_path(root), approved=False)
    document["rules"] = [r for r in document["rules"] if r["id"] != ident]
    save(pending_path(root), document, approved=False)


def approve(root, ident, today, instance=False):
    """Move a proposal into the repo source or the instance source, as approved by the person.

    The caller has already confirmed. Both sources share the id namespace, so a rule from one never
    overrides a rule of the other."""
    rule = dict(find_pending(root, ident))
    rule["approved"] = {"by": "person", "at": today, "via": "approve"}
    if any(r["id"] == ident for r in effective_rules(root)):
        raise EnvError(t("aienv.err.id_taken", id=ident))
    path = instance_source_path(root) if instance else source_path(root)
    source = load(path)
    source["rules"].append(rule)
    save(path, source)
    reject(root, ident)
    return rule
