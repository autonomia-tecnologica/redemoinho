"""STIX 2.1 bundle of ATT&CK to the compact catalog of one domain.

Keeps only what the model reads: tactics in matrix order, techniques and subtechniques (id, name,
tactics, platforms, mitigations, detection strategies, data components, URL). Revoked and
deprecated objects are dropped, the long English description is not copied, and every list is
sorted, so the same bundle always gives the same catalog.
"""

from __future__ import annotations

from typing import Any

KILL_CHAINS = {"mitre-attack", "mitre-mobile-attack"}


class StixError(ValueError):
    """The bundle is not the pinned ATT&CK collection."""


def _active(obj: dict[str, Any]) -> bool:
    return not obj.get("revoked") and not obj.get("x_mitre_deprecated")


def _attack_ref(obj: dict[str, Any]) -> tuple[str, str] | None:
    for ref in obj.get("external_references", []):
        if ref.get("source_name") == "mitre-attack" and ref.get("external_id"):
            return ref["external_id"], ref.get("url", "")
    return None


def _collection(objects: list[dict[str, Any]], version: str) -> dict[str, Any]:
    found = [obj for obj in objects if obj.get("type") == "x-mitre-collection"]
    if len(found) != 1:
        raise StixError("o bundle precisa de exatamente uma x-mitre-collection")
    collection = found[0]
    expected = version.removeprefix("v")
    if collection.get("x_mitre_version") != expected:
        raise StixError(
            f"versão do bundle {collection.get('x_mitre_version')!r} difere da fixada {expected!r}"
        )
    if collection.get("spec_version") != "2.1":
        raise StixError("o bundle não é STIX 2.1")
    return collection


def _notice(objects: list[dict[str, Any]], collection: dict[str, Any]) -> str:
    refs = set(collection.get("object_marking_refs", []))
    for obj in objects:
        if obj.get("type") == "marking-definition" and obj.get("id") in refs:
            statement = obj.get("definition", {}).get("statement")
            if statement:
                return str(statement)
    raise StixError("o bundle não traz o aviso de copyright (marking-definition)")


def _tactics(objects: list[dict[str, Any]], by_id: dict[str, dict[str, Any]]) -> list[dict]:
    order: list[str] = []
    for matrix in sorted(
        (o for o in objects if o.get("type") == "x-mitre-matrix" and _active(o)),
        key=lambda o: o["id"],
    ):
        order += [ref for ref in matrix.get("tactic_refs", []) if ref not in order]
    tactics = []
    for ref in order:
        tactic = by_id.get(ref)
        if not tactic or not _active(tactic):
            continue
        attack = _attack_ref(tactic)
        if attack:
            tactics.append(
                {
                    "id": attack[0],
                    "name": tactic["name"],
                    "shortname": tactic["x_mitre_shortname"],
                    "url": attack[1],
                }
            )
    if not tactics:
        raise StixError("nenhuma tática ativa na matriz")
    return tactics


def _named(obj: dict[str, Any], prefix: str) -> dict[str, str] | None:
    attack = _attack_ref(obj)
    if not attack or not attack[0].startswith(prefix) or not _active(obj):
        return None
    return {"id": attack[0], "name": obj["name"], "url": attack[1]}


def _components_of(strategy: dict, by_id: dict[str, dict], comp_ids: dict[str, str]) -> set[str]:
    found: set[str] = set()
    for analytic_ref in strategy.get("x_mitre_analytic_refs", []):
        analytic = by_id.get(analytic_ref)
        if not analytic or not _active(analytic):
            continue
        for source in analytic.get("x_mitre_log_source_references", []):
            component = comp_ids.get(source.get("x_mitre_data_component_ref", ""))
            if component:
                found.add(component)
    return found


def build_catalog(bundle: dict[str, Any], version: str) -> dict[str, Any]:
    """Compact catalog of one domain from a parsed STIX bundle."""
    objects = bundle.get("objects")
    if bundle.get("type") != "bundle" or not isinstance(objects, list):
        raise StixError("não é um bundle STIX")
    collection = _collection(objects, version)
    by_id = {obj["id"]: obj for obj in objects if "id" in obj}
    tactics = _tactics(objects, by_id)
    shortnames = {tactic["shortname"]: tactic["id"] for tactic in tactics}

    mitigations: dict[str, dict] = {}
    strategies: dict[str, dict] = {}
    components: dict[str, dict] = {}
    for obj in objects:
        kind = obj.get("type")
        if kind == "course-of-action" and (item := _named(obj, "M")):
            mitigations[obj["id"]] = item
        elif kind == "x-mitre-detection-strategy" and (item := _named(obj, "DET")):
            strategies[obj["id"]] = item
        elif kind == "x-mitre-data-component" and (item := _named(obj, "DC")):
            components[obj["id"]] = item
    comp_ids = {stix_id: item["id"] for stix_id, item in components.items()}

    techniques: dict[str, dict] = {}
    for obj in objects:
        if obj.get("type") != "attack-pattern" or not _active(obj):
            continue
        attack = _attack_ref(obj)
        if not attack:
            continue
        tech_tactics = sorted(
            {
                shortnames[phase["phase_name"]]
                for phase in obj.get("kill_chain_phases", [])
                if phase.get("kill_chain_name") in KILL_CHAINS
                and phase.get("phase_name") in shortnames
            }
        )
        if not tech_tactics:
            continue
        entry: dict[str, Any] = {"id": attack[0], "name": obj["name"]}
        if obj.get("x_mitre_is_subtechnique"):
            entry["parent"] = attack[0].split(".")[0]
        entry.update(
            {
                "tactics": tech_tactics,
                "platforms": sorted(obj.get("x_mitre_platforms", [])),
                "mitigations": set(),
                "detection_strategies": set(),
                "data_components": set(),
                "url": attack[1],
            }
        )
        techniques[obj["id"]] = entry

    for rel in objects:
        if rel.get("type") != "relationship" or not _active(rel):
            continue
        target = techniques.get(rel.get("target_ref", ""))
        if target is None:
            continue
        source = rel.get("source_ref", "")
        if rel.get("relationship_type") == "mitigates" and source in mitigations:
            target["mitigations"].add(mitigations[source]["id"])
        elif rel.get("relationship_type") == "detects" and source in strategies:
            target["detection_strategies"].add(strategies[source]["id"])
            target["data_components"] |= _components_of(by_id[source], by_id, comp_ids)

    for entry in techniques.values():
        for key in ("mitigations", "detection_strategies", "data_components"):
            entry[key] = sorted(entry[key])

    def by_ident(items):
        return sorted(items, key=lambda item: item["id"])

    return {
        "domain": collection.get("name", ""),
        "notice": _notice(objects, collection),
        "tactics": tactics,
        "techniques": by_ident(techniques.values()),
        "mitigations": by_ident(mitigations.values()),
        "detection_strategies": by_ident(strategies.values()),
        "data_components": by_ident(components.values()),
    }
