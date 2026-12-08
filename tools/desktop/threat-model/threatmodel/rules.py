"""Grammar of the rules that read the defined state.

A rule is data, not code: a check, or `all`/`any`/`not` over rules. Checks only read versioned
files of the repository (never `instance/` values, never the network) and each one names the file
and the key or pattern it reads, which is the evidence. This module validates the shape; the
evaluator is a later slice and runs the same grammar.
"""

from __future__ import annotations

import re
from typing import Any

VALUE_OPS = {
    "present", "absent", "equals", "in", "contains", "not_contains",
    "all_equal", "all_in", "none_equal",
}
NEEDS_VALUE = VALUE_OPS - {"present", "absent"}
KEY = re.compile(r"^[A-Za-z0-9_.\-]+(?:\[\*\])?(?:\.[A-Za-z0-9_\-]+(?:\[\*\])?)*$")
SOURCE_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
FORBIDDEN_PREFIXES = ("instance/", "tools/desktop/threat-model/", "frameworks/")

# check name -> (required fields, optional fields)
CHECKS: dict[str, tuple[set[str], set[str]]] = {
    "file_exists": ({"path"}, set()),
    "yaml_value": ({"file", "key", "op"}, {"value"}),
    "json_value": ({"file", "key", "op"}, {"value"}),
    "hujson_value": ({"file", "key", "op"}, {"value"}),
    "text_match": ({"file", "pattern", "expect"}, set()),
    "required_var": ({"role", "var"}, set()),
    "source": ({"id"}, set()),
}
COMMON = {"check", "note"}


def path_problems(where: str, path: Any) -> list[str]:
    if not isinstance(path, str) or not path:
        return [f"{where}: caminho vazio"]
    if path.startswith("/") or path.startswith("~") or ".." in path.split("/"):
        return [f"{where}: caminho precisa ser relativo à raiz do repo, sem '..'"]
    if path.startswith(FORBIDDEN_PREFIXES):
        return [f"{where}: a regra não lê {path} (instância só pela forma; nada do próprio modelo)"]
    return []


def _check_problems(where: str, rule: dict[str, Any]) -> list[str]:
    name = rule.get("check")
    if name not in CHECKS:
        return [f"{where}: check desconhecido {name!r} (válidos: {', '.join(sorted(CHECKS))})"]
    required, optional = CHECKS[name]
    problems = [f"{where}: falta o campo {field!r}" for field in sorted(required - set(rule))]
    extra = set(rule) - required - optional - COMMON
    problems += [f"{where}: campo desconhecido {field!r}" for field in sorted(extra)]
    for field in ("path", "file"):
        if field in rule:
            problems += path_problems(f"{where}.{field}", rule[field])
    if "op" in rule:
        op = rule["op"]
        if op not in VALUE_OPS:
            problems.append(f"{where}: op desconhecido {op!r}")
        elif op in NEEDS_VALUE and "value" not in rule:
            problems.append(f"{where}: op {op!r} exige 'value'")
    if "key" in rule and not (isinstance(rule["key"], str) and KEY.match(rule["key"])):
        problems.append(f"{where}: chave fora do formato a.b[*].c")
    if name == "text_match":
        if rule.get("expect") not in {"present", "absent"}:
            problems.append(f"{where}: expect é present ou absent")
        try:
            re.compile(str(rule.get("pattern", "")))
        except re.error as error:
            problems.append(f"{where}: regex inválida ({error})")
    if name == "source" and not SOURCE_ID.match(str(rule.get("id", ""))):
        problems.append(f"{where}: id de fonte de estado fora do formato kebab-case")
    return problems


def rule_problems(rule: Any, where: str = "rule") -> list[str]:
    """Problems of a rule tree; empty list means the shape is valid."""
    if not isinstance(rule, dict) or not rule:
        return [f"{where}: regra precisa ser um mapa"]
    combinators = [key for key in ("all", "any", "not") if key in rule]
    if combinators:
        if len(rule) != 1:
            return [f"{where}: combinador sozinho no mapa ({', '.join(sorted(rule))})"]
        key = combinators[0]
        if key == "not":
            return rule_problems(rule["not"], f"{where}.not")
        items = rule[key]
        if not isinstance(items, list) or not items:
            return [f"{where}.{key}: lista não vazia de regras"]
        problems: list[str] = []
        for index, item in enumerate(items):
            problems += rule_problems(item, f"{where}.{key}[{index}]")
        return problems
    return _check_problems(where, rule)


def referenced_sources(rule: Any) -> set[str]:
    """Ids of state sources a rule depends on (`check: source`)."""
    if not isinstance(rule, dict):
        return set()
    if rule.get("check") == "source":
        return {str(rule.get("id"))}
    found: set[str] = set()
    for key in ("all", "any"):
        for item in rule.get(key, []) or []:
            found |= referenced_sources(item)
    if "not" in rule:
        found |= referenced_sources(rule["not"])
    return found
