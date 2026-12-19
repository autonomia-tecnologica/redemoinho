"""`redemoinho triagem "<pedido>"`: the owner of the effect "a request with no path yet" (har-209).

The lookup is deterministic: it tokenizes the request and counts how many distinct words each known
thing shares with it (commands, extension commands, decisions, open backlog items, extras). The
verdict is a candidate, not a judgment: the session reads the evidence, says which of the three
outcomes holds (exists, exists incomplete, does not exist) and proposes the path. The command always
ends with the autonomy level the AI would have, so the person sees what is being delegated.
"""
import json
import re
import unicodedata
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]            # tools/desktop/redemoinho-cli
REPO = ROOT.parents[2]
LEVELS = ("read", "propose", "approve", "log")
DEFAULT_LEVEL = "propose"
STOPWORDS = frozenset(
    "a o as os um uma uns umas de do da dos das em no na nos nas por para com sem que e ou mas ao aos "
    "se eu voce vc me te quero queria preciso pode podia fazer faz fazendo ser ter tem tipo isso essa "
    "esse esta este ja so mais menos muito pra pro the".split())
MIN_STRONG = 2
# Verbs people use for the same effect map to one word, so "postar" finds what says "publicar".
SYNONYMS = {"postar": "publicar", "publica": "publicar", "subir": "publicar", "upload": "publicar",
            "enviar": "publicar", "mandar": "publicar", "implantar": "deploy", "aplicar": "deploy",
            "deletar": "apagar", "remover": "apagar", "excluir": "apagar"}


def words(text):
    """Distinct lowercase words without accents, minus stopwords and tokens under three letters."""
    plain = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    found = {w for w in re.findall(r"[a-z0-9]+", plain) if len(w) >= 3 and w not in STOPWORDS}
    return {SYNONYMS.get(w, w[:-1] if w.endswith("s") and len(w) > 4 else w) for w in found}


def _score(request_words, text):
    return len(request_words & words(text))


def _load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def command_entries(root=ROOT):
    """(name, text, autonomy) for each core command and each extension command declared."""
    data = _load_json(Path(root) / "commands.json")
    out = []
    for name, entry in (data.get("commands") or {}).items():
        out.append((name, " ".join([name, entry.get("description", ""), *entry.get("subcommands", {}).values()]),
                    entry.get("autonomy")))
    repo = Path(root).resolve().parents[2]
    for folder in data.get("extensions") or []:
        manifest = _load_json(repo / folder / "redemoinho-extension.json")
        for name, entry in (manifest.get("commands") or {}).items():
            out.append((name, " ".join([name, entry.get("description", ""),
                                        *(entry.get("subcommands") or {}).values()]), entry.get("autonomy")))
    return out


def decision_entries(repo=REPO):
    out = []
    for path in sorted((Path(repo) / "decisions" / "data").glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                node = json.loads(line)
                out.append((node["id"], f"{node.get('topic', '')} {node.get('text', '')}"))
    return out


def backlog_entries(repo=REPO):
    out = []
    try:
        lines = (Path(repo) / "backlog" / "backlog.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        if not line.strip():
            continue
        node = json.loads(line)
        if node.get("record") == "task":
            fields = node.get("fields") or {}
            out.append((f"#{node['id']}", f"{node['title']} {fields.get('Descrição', '')}"))
    return out


def extras_entries(repo=REPO):
    out = []
    base = Path(repo) / "extras"
    for readme in sorted(base.glob("*/README.md")) if base.is_dir() else []:
        out.append((f"extras/{readme.parent.name}", readme.read_text(encoding="utf-8")))
    return out


def best(request_words, entries, limit=3):
    scored = [(_score(request_words, text), name) for name, text, *_ in entries]
    return [(n, s) for s, n in sorted(scored, key=lambda item: (-item[0], item[1])) if s > 0][:limit]


def triage(request, root=ROOT, repo=None):
    """Evidence per source and the candidate outcome: exists, incomplete or missing."""
    repo = Path(repo) if repo else Path(root).resolve().parents[2]
    asked = words(request)
    commands = command_entries(root)
    found = {
        "commands": best(asked, commands),
        "extras": best(asked, extras_entries(repo)),
        "decisions": best(asked, decision_entries(repo)),
        "backlog": best(asked, backlog_entries(repo)),
    }
    top = found["commands"][0] if found["commands"] else None
    if top and top[1] >= MIN_STRONG:
        outcome = "exists"
    elif top or found["extras"] or found["backlog"]:
        outcome = "incomplete"
    else:
        outcome = "missing"
    level = DEFAULT_LEVEL
    if top:
        declared = next((a for n, _t, a in commands if n == top[0]), None)
        level = declared if declared in LEVELS else DEFAULT_LEVEL
    return {"words": sorted(asked), "found": found, "outcome": outcome, "level": level,
            "declared": bool(top and next((a for n, _t, a in commands if n == top[0]), None) in LEVELS)}


def main(ctx, argv):
    request = " ".join(argv).strip()
    if not request or request.startswith("-"):
        ctx.out.err(ctx.t("usage", program="redemoinho"))
        return 2
    result = triage(request, root=ctx.paths.repo / "tools" / "desktop" / "redemoinho-cli", repo=ctx.paths.repo)
    say = ctx.out.say
    say(ctx.t("request", request=request))
    for source, hits in result["found"].items():
        shown = ", ".join(f"{name} ({score})" for name, score in hits) or ctx.t("none")
        say(ctx.t(f"source.{source}", hits=shown))
    say(ctx.t(f"outcome.{result['outcome']}"))
    say(ctx.t("level", level=ctx.t(f"level.{result['level']}"),
              declared=ctx.t("declared" if result["declared"] else "default")))
    say(ctx.t("next"))
    return 0
