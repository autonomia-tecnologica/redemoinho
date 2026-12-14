"""Validate canonical JSONL decisions and generate a human-readable report.

Each line is a node. `topic` is the conflict key, and `parent` links the tree
across the whole state, so a domain rule can hang from a constitution principle.
`merged_from` (optional) lists the archived ids a node absorbed. JSONL sources point to canonical records; remaining Markdown
sources are historical references.

Standard library only. Validates schema, IDs, parents, sources, and citations. The
callers pass the data folder and the repository root, so this module holds no
script paths of its own.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from itertools import combinations
from pathlib import Path

REQUIRED = (
    "id", "topic", "scope", "kind", "status", "strength", "text", "quote",
    "source", "parent", "enforced_by", "contradicts_hint",
)
KINDS = {"principle", "rule", "constraint", "fact", "question"}
STATUSES = {"decided", "open"}
STRENGTHS = {"hard", "soft", None}
SCOPES = {"manifesto", "readme", "arch", "security", "harness", "other"}
ID = re.compile(r"^[a-z0-9]+-\d{3}$")
TOPIC = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DUPLICATE_ERROR = 0.85      # the same topic with almost the same text is a duplicate
DUPLICATE_WARN = 0.50
STOPWORDS = set(
    "a o as os um uma de do da das dos e ou que se no na nos nas para por com sem como ao aos "
    "e sao ser mais menos ja nao em entre sobre cada".split())

# The constitution holds only principles, and they are roots; every other domain file may hold any
# decided kind. The AI part lives in its own domain and nothing of the project hangs from it, so the
# project stands without it (a domain rule may still hang from a constitution principle).
CONSTITUTION = "constitution.jsonl"
AI_DOMAIN = "harness.jsonl"
FOLDER = re.compile(r"^folder:[a-z0-9]+(?:-[a-z0-9]+)*$")
LINES = re.compile(r"^(\d+)-(\d+)$")


def norm(text: str) -> str:
    """Normalize Markdown for citation checks across markup and line wrapping."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"[`*_~]", "", text)
    text = re.sub(r"^\s*[>#-]+\s*", "", text, flags=re.M)
    text = text.replace("\u2014", "-").replace("\u2013", "-")
    text = text.replace("\u201c", '"').replace("\u201d", '"').replace("\u2019", "'")
    return re.sub(r"\s+", " ", text).strip()


def _tokens(text: str) -> set[str]:
    text = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return {word for word in re.findall(r"[a-z0-9]+", text)
            if len(word) > 2 and word not in STOPWORDS}


def _similarity(first: str, second: str) -> float:
    left, right = _tokens(first), _tokens(second)
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def duplicate_pairs(nodes: list[dict], threshold: float = DUPLICATE_WARN):
    """Pairs of decisions on the same topic whose texts say almost the same thing."""
    by_topic: dict[str, list[dict]] = defaultdict(list)
    for node in nodes:
        by_topic[node["topic"]].append(node)
    found = []
    for rows in by_topic.values():
        for first, second in combinations(rows, 2):
            score = _similarity(first["text"], second["text"])
            if score >= threshold:
                found.append((first, second, score))
    return sorted(found, key=lambda item: -item[2])


def load(data_dir, root):
    """Read every `*.jsonl` in `data_dir`, resolving `source.file` against `root`."""
    data_dir = Path(data_dir)
    root = Path(root)
    nodes: list[dict] = []
    errors: list[str] = []
    warnings: list[str] = []
    ids: dict[str, str] = {}
    by_file: dict[str, list[dict]] = defaultdict(list)

    for path in sorted(data_dir.glob("*.jsonl")):
        rows: list[dict] = []
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError as exc:
                errors.append(f"{path.name}:{number}: JSON inválido ({exc})")
                continue
            missing = [key for key in REQUIRED if key not in row]
            if missing:
                errors.append(f"{path.name}:{number}: faltam campos {missing}")
                continue
            row["_where"] = f"{path.name}:{number}"
            rows.append(row)

        for row in rows:
            where = row["_where"]
            if not ID.match(row["id"]):
                errors.append(f"{where}: id inválido {row['id']!r}")
            if row["id"] in ids:
                errors.append(f"{where}: id repetido {row['id']} (também em {ids[row['id']]})")
            ids[row["id"]] = where
            if not TOPIC.match(row["topic"]):
                errors.append(f"{where}: topic inválido {row['topic']!r}")
            if row["scope"] not in SCOPES and not FOLDER.match(row["scope"]):
                errors.append(f"{where}: scope inválido {row['scope']!r}")
            if row["kind"] not in KINDS:
                errors.append(f"{where}: kind inválido {row['kind']!r}")
            if row["status"] not in STATUSES:
                errors.append(f"{where}: status inválido {row['status']!r}")
            if row["strength"] not in STRENGTHS:
                errors.append(f"{where}: strength inválido {row['strength']!r}")
            if row["kind"] == "question" and row["status"] != "open":
                errors.append(f"{where}: question precisa de status open")
            if row["status"] == "open" and row["kind"] != "question":
                errors.append(f"{where}: open precisa de kind question")
            if row["kind"] in {"fact", "question"} and row["strength"] is not None:
                errors.append(f"{where}: fact/question não tem strength")
            if not str(row["text"]).strip():
                errors.append(f"{where}: text vazio")
            if row["parent"] is not None and not ID.match(str(row["parent"])):
                errors.append(f"{where}: parent inválido {row['parent']!r}")
            if row["enforced_by"] is not None and not str(row["enforced_by"]).strip():
                errors.append(f"{where}: enforced_by vazio (use null)")

            source = row["source"]
            if not isinstance(source, dict) or "file" not in source or "lines" not in source:
                errors.append(f"{where}: source precisa de file e lines")
            else:
                rel = str(source["file"])
                lines = str(source["lines"])
                match = LINES.match(lines)
                target = root / rel
                if not target.is_file():
                    errors.append(f"{where}: source.file não existe: {rel}")
                elif not match:
                    errors.append(f"{where}: source.lines fora de 'inicio-fim': {lines!r}")
                else:
                    start, end = (int(x) for x in match.groups())
                    total = len(target.read_text(encoding="utf-8").splitlines())
                    if start < 1 or end < start or end > total:
                        errors.append(f"{where}: source.lines {lines} fora do arquivo (1-{total})")
                    elif row.get("quote") and not rel.endswith(".jsonl"):
                        chunk = norm("\n".join(target.read_text(encoding="utf-8").splitlines()[start - 1 : end]))
                        if norm(str(row["quote"])) not in chunk:
                            warnings.append(f"{where}: citação não é trecho literal de {rel}:{lines}")

            if path.name == CONSTITUTION and row["kind"] != "principle":
                errors.append(f"{where}: {CONSTITUTION} só guarda principle, não {row['kind']}")
            if not isinstance(row.get("inject", True), bool):
                errors.append(f"{where}: inject precisa ser true ou false")
            globs = row.get("paths", [])
            if not isinstance(globs, list) or not all(isinstance(x, str) and x for x in globs):
                errors.append(f"{where}: paths precisa ser lista de padrões")
            merged = row.get("merged_from")
            if merged is not None and (not isinstance(merged, list) or not merged
                                       or not all(isinstance(x, str) and ID.match(x) for x in merged)):
                errors.append(f"{where}: merged_from precisa ser lista de ids")
        by_file[path.name] = rows
        nodes.extend(rows)

    # The parent tree spans the whole state: a domain rule may hang from a constitution principle.
    parents = {row["id"]: row["parent"] for row in nodes}
    for row in nodes:
        if row["parent"] is not None and row["parent"] not in parents:
            errors.append(f"{row['_where']}: parent {row['parent']} não existe no estado")
        merged = row.get("merged_from")
        if isinstance(merged, list):
            for old in merged:
                if old in parents:
                    errors.append(f"{row['_where']}: merged_from cita {old}, que ainda está ativo")
    file_of = {row["id"]: row["_where"].split(":")[0] for row in nodes}
    for row in nodes:
        name, parent = file_of[row["id"]], row["parent"]
        if name == CONSTITUTION and parent is not None:
            errors.append(f"{row['_where']}: princípio da constituição não tem pai ({parent})")
        if parent in file_of and file_of[parent] == AI_DOMAIN and name != AI_DOMAIN:
            errors.append(f"{row['_where']}: nó de {name} pende de {parent}, da parte de IA "
                          f"({AI_DOMAIN}); o projeto não depende dela")
    for row in nodes:
        seen, current = set(), row["id"]
        while current is not None and current in parents:
            if current in seen:
                errors.append(f"{row['_where']}: ciclo no parent a partir de {row['id']}")
                break
            seen.add(current)
            current = parents[current]
    for first, second, score in duplicate_pairs(nodes, DUPLICATE_ERROR):
        errors.append(f"{first['_where']} e {second['_where']}: duplicata provável ({score:.2f})")
    return nodes, errors, warnings


def cross_file(nodes: list[dict]) -> dict[str, list[dict]]:
    topics: dict[str, list[dict]] = defaultdict(list)
    for node in nodes:
        topics[node["topic"]].append(node)
    return {
        topic: rows
        for topic, rows in topics.items()
        if len({row["_where"].split(":")[0] for row in rows if row["status"] == "decided"}) > 1
    }


def ready(nodes: list[dict]) -> list[dict]:
    by_id = {node["id"]: node for node in nodes}
    out = []
    for node in nodes:
        if node["status"] != "open":
            continue
        parent = node["parent"]
        if parent is None or by_id[parent]["status"] == "decided":
            out.append(node)
    return out


def where(node: dict) -> str:
    source = node["source"]
    return f"{source['file']}:{source['lines']}"


def report(nodes: list[dict], errors: list[str], warnings: list[str], full: bool = True,
           rejected: set[str] | frozenset[str] = frozenset()) -> str:
    """The state report. `rejected` ids are listed by id only and left out of every rule list."""
    inert = [node for node in nodes if node["id"] in rejected]
    nodes = [node for node in nodes if node["id"] not in rejected]
    decided = sum(node["status"] == "decided" for node in nodes)
    open_nodes = sum(node["status"] == "open" for node in nodes)
    brake = sum(bool(node["enforced_by"]) for node in nodes)
    out = ["# Estado de decisões: relatório", ""]
    out.append(f"Nós: {len(nodes)} · decididos: {decided} · abertos: {open_nodes} · com freio em código: {brake}")
    out += ["", "## Erros de validação", *([f"- {e}" for e in errors] or ["- nenhum"]), ""]
    out += ["## Avisos", f"{len(warnings)} (citação não literal; revisar se vale)", ""]
    if warnings and full:
        out += [f"- {w}" for w in warnings[:40]]
        out.append("")
    out += ["## Reprovadas pela pessoa (inertes, não valem como regra)", ""]
    out += [f"- `{node['id']}` [{node['_where']}]" for node in inert] or ["- nenhuma"]
    out.append("")

    out += ["## Possíveis duplicatas (mesmo topic)", ""]
    duplicates = duplicate_pairs(nodes, DUPLICATE_WARN)
    if duplicates:
        out += [f"- `{first['id']}` e `{second['id']}` ({score:.2f}) em {first['topic']}"
                for first, second, score in duplicates]
    else:
        out.append("- nenhuma")
    out.append("")

    out += ["## Mesmo assunto com decisão em mais de um documento (candidatos a conflito)", ""]
    conflicts = cross_file(nodes)
    for topic in sorted(conflicts):
        out.append(f"### {topic}")
        for node in conflicts[topic]:
            if node["status"] == "decided":
                out.append(f"- `{node['id']}` ({node['scope']}, {node['strength']}) {node['text']} [{where(node)}]")
        out.append("")
    if not conflicts:
        out += ["- nenhum", ""]

    out += ["## Contradições apontadas pelos extratores", ""]
    hinted = [node for node in nodes if node["contradicts_hint"]]
    out += [f"- `{node['id']}` [{where(node)}]: {node['contradicts_hint']}" for node in hinted]
    if not hinted:
        out.append("- nenhuma")
    out.append("")

    out += ["## Abertas prontas para decidir (pai decidido ou sem pai)", ""]
    for node in ready(nodes):
        out.append(f"- `{node['id']}` ({node['scope']}) {node['text']} [{where(node)}]")
    if not ready(nodes):
        out.append("- nenhuma")
    out.append("")

    hard = [node for node in nodes if node["status"] == "decided" and node["strength"] == "hard"
            and not node["enforced_by"] and node["kind"] in {"rule", "constraint"}]
    out += ["## Regras duras só em texto (sem freio em código)", ""]
    out.append(f"{len(hard)} regras duras sem `enforced_by`.")
    if full:
        out += [f"- `{node['id']}` {node['text']} [{where(node)}]" for node in hard[:120]]
    out.append("")

    if not full:
        return "\n".join(out) + "\n"

    # A parent in another domain (or one left out) makes the node a root of its own file's tree.
    file_of = {node["id"]: node["_where"].split(":")[0] for node in nodes}
    children: dict[tuple[str, str | None], list[dict]] = defaultdict(list)
    for node in nodes:
        name = file_of[node["id"]]
        parent = node["parent"] if file_of.get(node["parent"]) == name else None
        children[(name, parent)].append(node)

    out += ["## Árvore por documento", ""]
    for name in sorted({node["_where"].split(":")[0] for node in nodes}):
        out += ["", f"### {name}", ""]

        def walk(parent, depth):
            for node in children[(name, parent)]:
                mark = "?" if node["status"] == "open" else "•"
                out.append(f"{'  ' * depth}- {mark} `{node['id']}` [{node['kind']}] {node['text']}")
                walk(node["id"], depth + 1)

        walk(None, 0)
    return "\n".join(out) + "\n"
