"""Deterministic evaluator of the state rules (the `levantador`).

It reads only versioned files of the repository, never the network, never the instance values
(the instance enters only through the shape of a required variable) and never executes code. For
each entry it reports whether the defined state allows detection, which mitigation rules pass and
where a rule lacks evidence (file and key). It never marks an entry as mitigated: that is the
architect decision recorded in the state.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

_MISSING = object()


@dataclass
class Result:
    """Outcome of a rule (or of the whole entry)."""

    ok: bool = False
    evaluable: bool = True
    evidence: list[str] = field(default_factory=list)
    gaps: list[dict[str, Any]] = field(default_factory=list)


def _short(value: Any) -> str:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def _resolve(node: Any, key: str) -> Any:
    """Values of `a.b[*].c`; `_MISSING` when a mapping key does not exist."""
    tokens = key.split(".")
    values = _walk(node, tokens)
    return values


def _walk(node: Any, tokens: list[str]) -> Any:
    if not tokens:
        return [node]
    token, rest = tokens[0], tokens[1:]
    star = token.endswith("[*]")
    name = token[:-3] if star else token
    if name:
        if not isinstance(node, dict) or name not in node:
            return _MISSING
        node = node[name]
    if star:
        if not isinstance(node, list):
            return _MISSING
        collected: list[Any] = []
        for item in node:
            found = _walk(item, rest)
            if found is _MISSING:
                return _MISSING
            collected.extend(found)
        return collected
    return _walk(node, rest)


def _gap(file: str | None, key: str | None, reason: str) -> dict[str, Any]:
    return {"file": file, "key": key, "reason": reason}


def _value_result(op: str, values: Any, expected: Any, file: str, key: str) -> Result:
    if values is _MISSING:
        if op == "absent":
            return Result(ok=True, evidence=[f"{file}:{key} ausente"])
        return Result(ok=False, evaluable=False,
                      gaps=[_gap(file, key, "chave ausente para a operação")])
    assert isinstance(values, list)
    evidence = [f"{file}:{key}={_short(value)}" for value in values]
    if op == "present":
        ok = any(value is not None for value in values)
    elif op == "absent":
        ok = not any(value is not None for value in values)
    elif op == "equals":
        ok = all(value == expected for value in values)
    elif op == "in":
        ok = isinstance(expected, list) and all(value in expected for value in values)
    elif op == "contains":
        ok = all(isinstance(value, (str, list, dict)) and expected in value for value in values)
    elif op == "not_contains":
        ok = all(not (isinstance(value, (str, list, dict)) and expected in value) for value in values)
    elif op == "all_equal":
        ok = all(value == values[0] for value in values)
    elif op == "all_in":
        ok = isinstance(expected, list) and all(value in expected for value in values)
    elif op == "none_equal":
        ok = all(value != expected for value in values)
    else:  # the grammar rejects this; fail closed
        return Result(ok=False, evaluable=False,
                      gaps=[_gap(file, key, f"operação desconhecida {op!r}")])
    return Result(ok=ok, evidence=evidence)


def _strip_hujson(text: str) -> str:
    """Remove `//` and `/* */` comments and trailing commas from HUJSON (outside strings)."""
    output: list[str] = []
    index, length = 0, len(text)
    in_string = False
    while index < length:
        char = text[index]
        if in_string:
            output.append(char)
            if char == "\\" and index + 1 < length:
                output.append(text[index + 1])
                index += 2
                continue
            if char == '"':
                in_string = False
            index += 1
            continue
        if char == '"':
            in_string = True
            output.append(char)
            index += 1
            continue
        if text.startswith("//", index):
            newline = text.find("\n", index)
            index = length if newline == -1 else newline
            continue
        if text.startswith("/*", index):
            end = text.find("*/", index + 2)
            index = length if end == -1 else end + 2
            continue
        output.append(char)
        index += 1
    stripped = "".join(output)
    return re.sub(r",(\s*[}\]])", r"\1", stripped)


def _load_structured(path: Path, kind: str) -> Any:
    text = path.read_text(encoding="utf-8")
    if kind == "yaml":
        return yaml.safe_load(text)
    if kind == "hujson":
        return json.loads(_strip_hujson(text))
    return json.loads(text)


def _check(rule: dict[str, Any], root: Path, sources: dict[str, str]) -> Result:
    name = rule.get("check")
    if name == "file_exists":
        path = Path(rule["path"])
        exists = (root / path).is_file()
        return Result(ok=exists, evidence=[f"{path}: existe" if exists else f"{path}: ausente"],
                      gaps=[] if exists else [_gap(str(path), None, "arquivo ausente")])
    if name in {"yaml_value", "json_value", "hujson_value"}:
        file, key = rule["file"], rule["key"]
        path = root / file
        if not path.is_file():
            return Result(ok=False, evaluable=False,
                          gaps=[_gap(file, key, "arquivo ausente")])
        try:
            document = _load_structured(path, name.removesuffix("_value"))
        except (OSError, ValueError, yaml.YAMLError) as error:
            return Result(ok=False, evaluable=False,
                          gaps=[_gap(file, key, f"arquivo ilegível ({error})")])
        return _value_result(rule["op"], _resolve(document, key), rule.get("value"), file, key)
    if name == "text_match":
        file, pattern = rule["file"], rule["pattern"]
        path = root / file
        if not path.is_file():
            return Result(ok=False, evaluable=False,
                          gaps=[_gap(file, None, "arquivo ausente")])
        lines = path.read_text(encoding="utf-8").splitlines()
        matches = [(number, line) for number, line in enumerate(lines, start=1)
                   if re.search(pattern, line)]
        found = bool(matches)
        expect = rule["expect"]
        first = f"{file}:{matches[0][0]}: {matches[0][1].strip()}" if matches else f"{file}: padrão ausente"
        return Result(ok=found if expect == "present" else not found, evidence=[first])
    if name == "required_var":
        role, var = rule["role"], rule["var"]
        file = f"ansible/roles/{role}/defaults/main.yml"
        key = f"{role}_required_vars"
        path = root / file
        if not path.is_file():
            return Result(ok=False, evaluable=False,
                          gaps=[_gap(file, key, "arquivo ausente")])
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        required = document.get(key) if isinstance(document, dict) else None
        if not isinstance(required, list):
            return Result(ok=False, evaluable=False,
                          gaps=[_gap(file, key, "variável obrigatória não declarada")])
        present = var in required
        return Result(ok=present,
                      evidence=[f"{file}:{key} {'contém' if present else 'não contém'} {var}"])
    if name == "source":
        ident = str(rule["id"])
        if ident not in sources:
            return Result(ok=False, evaluable=False,
                          gaps=[{"source": ident, "reason": "fonte não declarada no inventário"}])
        status = sources[ident]
        if status == "undefined":
            return Result(ok=False, evaluable=False,
                          gaps=[{"source": ident, "reason": "estado não definido"}])
        return Result(ok=True, evidence=[f"fonte {ident}: {status}"])
    return Result(ok=False, evaluable=False,
                  gaps=[{"reason": f"check desconhecido {name!r}"}])


def evaluate_rule(rule: Any, root: Path, sources: dict[str, str]) -> Result:
    """Evaluate one rule tree against the versioned state under `root`."""
    if not isinstance(rule, dict) or not rule:
        return Result(ok=False, evaluable=False, gaps=[{"reason": "regra inválida"}])
    combinators = [key for key in ("all", "any", "not") if key in rule]
    if combinators:
        key = combinators[0]
        if key == "not":
            inner = evaluate_rule(rule["not"], root, sources)
            return Result(ok=(not inner.ok) and inner.evaluable,
                          evaluable=inner.evaluable,
                          evidence=inner.evidence, gaps=inner.gaps)
        items = [evaluate_rule(item, root, sources) for item in rule.get(key, [])]
        evidence = [line for item in items for line in item.evidence]
        gaps = [gap for item in items for gap in item.gaps]
        if key == "all":
            ok = all(item.ok for item in items)
        else:
            ok = any(item.ok for item in items)
        return Result(ok=ok, evaluable=all(item.evaluable for item in items),
                      evidence=evidence, gaps=gaps)
    return _check(rule, root, sources)


def evaluate_entry(entry: dict[str, Any], root: Path, sources: dict[str, str]) -> dict[str, Any]:
    """Evaluation of one entry: detection, mitigation evidence and gaps (never `mitigated`)."""
    applicability = entry.get("applicability")
    decision = entry.get("decision")
    result: dict[str, Any] = {
        "applicability": applicability,
        "defined": False,
        "detectable": False,
        "mitigation_evidence": [],
        "reduce_evidence": [],
        "evidence": [],
        "gaps": [],
        "decision": decision if decision in {"mitigated", "risk_accepted"} else "to_review",
    }
    if applicability == "uncontrollable":
        for item in entry.get("reduce", []) or []:
            evaluation = evaluate_rule(item.get("rule"), root, sources)
            result["evidence"].extend(evaluation.evidence)
            result["gaps"].extend(evaluation.gaps)
            if evaluation.ok and evaluation.evaluable:
                result["reduce_evidence"].append(evaluation.evidence[0])
        return result
    if applicability != "applicable":
        return result

    evaluations: list[Result] = []
    for mitigation in entry.get("mitigations", []) or []:
        if not isinstance(mitigation, dict) or "rule" not in mitigation:
            continue
        evaluation = evaluate_rule(mitigation["rule"], root, sources)
        evaluations.append(evaluation)
        if evaluation.ok and evaluation.evaluable:
            result["mitigation_evidence"].append(str(mitigation.get("id")))
    detection = entry.get("detection") or {}
    if isinstance(detection, dict) and "rule" in detection:
        evaluation = evaluate_rule(detection["rule"], root, sources)
        evaluations.append(evaluation)
        result["detectable"] = evaluation.ok and evaluation.evaluable
    for evaluation in evaluations:
        result["evidence"].extend(evaluation.evidence)
        result["gaps"].extend(evaluation.gaps)
    result["defined"] = (
        bool(evaluations)
        and all(evaluation.evaluable and evaluation.evidence for evaluation in evaluations)
    )
    if not evaluations:
        result["gaps"].append({"kind": "analysis", "reason": "sem regra de mitigação ou detecção"})
    return result


def evaluate_domain(
    entries: dict[str, dict[str, Any]], root: Path, sources: dict[str, str],
) -> dict[str, dict[str, Any]]:
    """Entry id -> evaluation, in entry-id order."""
    return {ident: evaluate_entry(entries[ident], root, sources) for ident in sorted(entries)}
