#!/usr/bin/env python3
"""Validate canonical JSONL decisions and generate a human-readable report.

Each line is a node. `topic` is the conflict key, and `parent` links the tree
within the same file. JSONL sources point to canonical records; remaining Markdown
sources are historical references.

Usage:
  python3 tools/decisions/validate.py --check [directory]   # exit 1 on errors
  python3 tools/decisions/validate.py --report [directory]  # full report
  python3 tools/decisions/validate.py --open [directory]    # open questions
  python3 tools/decisions/validate.py --topic TOPIC [directory]

Standard library only. Validates schema, IDs, parents, sources, and citations.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import defaultdict
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA = ROOT / "docs" / "decisions" / "data"

REQUIRED = (
    "id", "topic", "scope", "kind", "status", "strength", "text", "quote",
    "source", "parent", "enforced_by", "contradicts_hint",
)
KINDS = {"principle", "rule", "constraint", "fact", "question"}
STATUSES = {"decided", "open"}
STRENGTHS = {"hard", "soft", None}
SCOPES = {"manifesto", "readme", "arch", "seguranca", "harness", "outro"}
ID = re.compile(r"^[a-z0-9]+-\d{3}$")
TOPIC = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
ARCH_OWNER = "arch-001"     # the only node allowed to cite the old Markdown contract
ARCH_NAME = "ARCH.md"
DUPLICATE_ERROR = 0.85      # the same topic with almost the same text is a duplicate
DUPLICATE_WARN = 0.50
STOPWORDS = set(
    "a o as os um uma de do da das dos e ou que se no na nos nas para por com sem como ao aos "
    "e sao ser mais menos ja nao em entre sobre cada".split())

CAMADA = re.compile(r"^camada:[a-z0-9]+(?:-[a-z0-9]+)*$")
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


def load(data_dir: Path, root: Path = ROOT):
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
            if row["scope"] not in SCOPES and not CAMADA.match(row["scope"]):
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
            if row["id"] != ARCH_OWNER:
                for field in ("text", "quote", "contradicts_hint"):
                    value = row.get(field)
                    if value and ARCH_NAME in str(value):
                        errors.append(f"{where}: só {ARCH_OWNER} cita {ARCH_NAME} ({field})")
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

        file_ids = {row["id"] for row in rows}
        for row in rows:
            if row["parent"] is not None and row["parent"] not in file_ids:
                errors.append(f"{row['_where']}: parent {row['parent']} não existe em {path.name}")
        by_file[path.name] = rows
        nodes.extend(rows)

    # Check for cycles in each file's parent tree.
    for name, rows in by_file.items():
        parents = {row["id"]: row["parent"] for row in rows}
        for row in rows:
            seen, current = set(), row["id"]
            while current is not None and current in parents:
                if current in seen:
                    errors.append(f"{name}: ciclo no parent a partir de {row['id']}")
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


def report(nodes: list[dict], errors: list[str], warnings: list[str], full: bool = True) -> str:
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

    children: dict[tuple[str, str | None], list[dict]] = defaultdict(list)
    for node in nodes:
        children[(node["_where"].split(":")[0], node["parent"])].append(node)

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


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Valida e relata o estado de decisões em JSONL.")
    parser.add_argument("data_dir", nargs="?", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--check", action="store_true", help="sai 1 se houver erro")
    parser.add_argument("--report", action="store_true", help="imprime o relatório completo")
    parser.add_argument("--summary", action="store_true", help="imprime o relatório sem a árvore")
    parser.add_argument("--open", action="store_true", help="lista as abertas prontas para decidir")
    parser.add_argument("--topic", help="mostra os nós decididos de um assunto")
    args = parser.parse_args(argv)

    nodes, errors, warnings = load(args.data_dir)
    if args.topic:
        for node in nodes:
            if node["topic"] == args.topic and node["status"] == "decided":
                print(f"{node['id']} ({node['scope']}, {node['strength']}): {node['text']} [{where(node)}]")
        return 0
    if args.open:
        for node in ready(nodes):
            print(f"{node['id']} ({node['scope']}): {node['text']} [{where(node)}]")
        return 0
    if args.summary:
        print(report(nodes, errors, warnings, full=False), end="")
        return 1 if errors else 0
    if args.report:
        print(report(nodes, errors, warnings, full=True), end="")
        return 1 if errors else 0
    print(f"{len(nodes)} nós, {len(errors)} erros, {len(warnings)} avisos")
    for error in errors[:20]:
        print(f"erro: {error}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
