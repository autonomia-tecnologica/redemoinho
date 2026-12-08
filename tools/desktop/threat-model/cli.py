#!/usr/bin/env python3
"""Command line of the threat model: `fetch`, `import`, `validate`, `triage`, `evaluate`, `report`.

    python3 tools/desktop/threat-model/cli.py fetch      # download the pinned STIX (idempotent)
    python3 tools/desktop/threat-model/cli.py import     # STIX -> catalog/<domain>/ (or --check)
    python3 tools/desktop/threat-model/cli.py validate   # state sources and model files
    python3 tools/desktop/threat-model/cli.py validate --complete   # also every catalog entry triaged
    python3 tools/desktop/threat-model/cli.py triage     # count of catalog entries per applicability
    python3 tools/desktop/threat-model/cli.py evaluate   # JSON of the state evaluator, per technique
    python3 tools/desktop/threat-model/cli.py report     # pt-BR report from state and translations

Paths default to this repository (deps file, `frameworks/`, `catalog/`, `model/`, `i18n/`) and
can be overridden by argument; nothing of the demand is fixed in code.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from threatmodel import fetch, i18n, importer, indicators, report  # noqa: E402
from threatmodel.coverage import triage_counts, triage_problems  # noqa: E402
from threatmodel.pins import PinError, load_pins  # noqa: E402
from threatmodel.schema import CatalogIndex, model_problems, sources_used  # noqa: E402
from threatmodel.sources import catalog_index, source_ids, sources_problems  # noqa: E402
from threatmodel.stix import StixError  # noqa: E402

ROOT = HERE.parents[2]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="threat-model", description="modelo de ameaça")
    parser.add_argument("--deps", type=Path, default=ROOT / "deps" / "pins" / "mitre-attack.txt",
                        help="arquivo de versões fixas (deps/pins/mitre-attack.txt)")
    sub = parser.add_subparsers(dest="command", required=True)
    get = sub.add_parser("fetch", help="baixa o STIX fixado, confere o hash; idempotente")
    get.add_argument("--frameworks", type=Path, default=ROOT / "frameworks")
    imp = sub.add_parser("import", help="gera o catálogo derivado a partir do STIX")
    imp.add_argument("--source", type=Path, default=None,
                     help="pasta com os JSON (padrão: frameworks/mitre-attack/<versão>/)")
    imp.add_argument("--out", type=Path, default=HERE / "catalog")
    imp.add_argument("--check", action="store_true", help="só compara; sai 1 se divergir")
    val = sub.add_parser("validate", help="valida o inventário de estado e os arquivos do modelo")
    val.add_argument("--root", type=Path, default=ROOT)
    val.add_argument("--sources", type=Path, default=HERE / "state-sources.yaml")
    val.add_argument("--catalog", type=Path, default=HERE / "catalog")
    val.add_argument("--model", type=Path, default=HERE / "model")
    val.add_argument("--complete", action="store_true",
                     help="exige triagem de toda entrada do catálogo")
    tri = sub.add_parser("triage", help="contagem das entradas do catálogo por aplicabilidade")
    tri.add_argument("--catalog", type=Path, default=HERE / "catalog")
    tri.add_argument("--model", type=Path, default=HERE / "model")
    ev = sub.add_parser("evaluate", help="JSON do levantador determinístico, por técnica")
    ev.add_argument("--root", type=Path, default=ROOT)
    ev.add_argument("--sources", type=Path, default=HERE / "state-sources.yaml")
    ev.add_argument("--catalog", type=Path, default=HERE / "catalog")
    ev.add_argument("--model", type=Path, default=HERE / "model")
    ev.add_argument("--out", type=Path, default=None)
    rep = sub.add_parser("report", help="relatório em pt-BR gerado do estado e das traduções")
    rep.add_argument("--root", type=Path, default=ROOT)
    rep.add_argument("--sources", type=Path, default=HERE / "state-sources.yaml")
    rep.add_argument("--catalog", type=Path, default=HERE / "catalog")
    rep.add_argument("--model", type=Path, default=HERE / "model")
    rep.add_argument("--i18n", type=Path, default=HERE / "i18n" / "pt-BR.yaml")
    rep.add_argument("--out", type=Path, default=None)
    return parser


def _validate(args: argparse.Namespace) -> list[str]:
    inventory = yaml.safe_load(args.sources.read_text(encoding="utf-8"))
    problems = [f"{args.sources.name}: {p}" for p in sources_problems(inventory, args.root)]
    known = source_ids(inventory) if not problems else {}
    indexes: dict[str, CatalogIndex | None] = {}
    for path in sorted(args.model.glob("*/T*.yaml")) if args.model.is_dir() else []:
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        domain_dir = args.catalog / path.parent.name
        if path.parent.name not in indexes:
            indexes[path.parent.name] = catalog_index(domain_dir) if domain_dir.is_dir() else None
        index = indexes[path.parent.name]
        found = model_problems(doc, index)
        if isinstance(doc, dict) and doc.get("technique") != path.stem:
            found.append(f"o nome do arquivo precisa ser {doc.get('technique')}.yaml")
        if isinstance(doc, dict) and doc.get("domain") != path.parent.name:
            found.append(f"domain {doc.get('domain')!r} difere da pasta {path.parent.name!r}")
        if not found and known:
            found += [f"fonte de estado desconhecida: {s}"
                      for s in sorted(sources_used(doc) - set(known))]
        problems += [f"{path.relative_to(args.model)}: {p}" for p in found]
    if args.complete:
        problems += triage_problems(args.catalog, args.model)
    return problems


def _triage(args: argparse.Namespace) -> list[str]:
    lines = []
    for domain, counts in triage_counts(args.catalog, args.model).items():
        parts = ", ".join(f"{state}: {n}" for state, n in sorted(counts.items()))
        lines.append(f"{domain}: {sum(counts.values())} entradas ({parts})")
    return lines


def _evaluate(args: argparse.Namespace) -> str:
    built = report.build(args.root, args.catalog, args.model, args.sources)
    payload = {
        "domains": {
            domain: {
                "entries": {
                    ident: {
                        **result,
                        "counted": indicators.is_counted(ident, data["catalog"]),
                    }
                    for ident, result in data["entries"].items()
                },
                "summary": built["summaries"][domain],
            }
            for domain, data in built["domains"].items()
        },
        "summary": built["total"],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _report(args: argparse.Namespace) -> list[str]:
    raw = yaml.safe_load(args.i18n.read_text(encoding="utf-8"))
    problems = i18n.shape_problems(raw)
    if problems:
        return problems
    translations = i18n.load(args.i18n)
    missing = i18n.translation_problems(args.catalog, args.model, translations)
    if missing:
        return [f"{args.i18n.name}: {problem}" for problem in missing]
    text = report.render(args.root, args.catalog, args.model, args.sources, translations)
    if args.out is not None:
        args.out.write_text(text, encoding="utf-8")
        return [f"relatório em {args.out}"]
    return text.rstrip("\n").splitlines()


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        pins = load_pins(args.deps)
        if args.command == "fetch":
            lines = fetch.fetch_all(pins, args.frameworks)
            status = 0
        elif args.command == "import":
            source = args.source or fetch.version_dir(ROOT / "frameworks", pins[0].version)
            terms = (HERE / "attack-terms.txt").read_text(encoding="utf-8")
            lines = importer.run(pins, source, args.out, terms, args.check)
            status = 1 if any(line.startswith("diverge:") for line in lines) else 0
        elif args.command == "triage":
            lines = _triage(args)
            status = 0
        elif args.command == "evaluate":
            lines = _evaluate(args).rstrip("\n").splitlines()
            status = 0
        elif args.command == "report":
            lines = _report(args)
            status = 1 if any(
                "sem tradução" in line or line.startswith("i18n:") for line in lines
            ) else 0
        else:
            lines = _validate(args)
            status = 1 if lines else 0
            lines = lines or ["ok: inventário de estado e modelo válidos"]
    except (PinError, fetch.FetchError, StixError, OSError, ValueError) as error:
        print(f"erro: {error}", file=sys.stderr)
        return 1
    for line in lines:
        print(line)
    return status


if __name__ == "__main__":
    sys.exit(main())
