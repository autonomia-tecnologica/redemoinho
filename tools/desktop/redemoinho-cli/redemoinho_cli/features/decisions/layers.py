"""The review order "as a legislator": layer by layer, from the constitution down to the laws.

A layer is a part (the project, or the AI part kept apart in `harness.jsonl`) and a level
(constitution, general rule or law). The review screen and `--plain` walk the project first, the
constitution whole, then its general rules, then its laws; the AI part comes after, marked as
separate. Inside a layer the order is the parent tree, so siblings stay together, and the depth is
counted only among ancestors in the same layer. Pure data: nothing here reads a file or draws.
"""
from redemoinho_cli.features.decisions import records as core

CONSTITUTION_FILE = "constitution.jsonl"
AI_FILE = "harness.jsonl"
PROJECT, AI = "project", "ai"
TOP, GENERAL, LAW = "top", "general", "law"
LAYERS = ((PROJECT, TOP), (PROJECT, GENERAL), (PROJECT, LAW), (AI, TOP), (AI, GENERAL), (AI, LAW))


def part(decision):
    return AI if decision.file == AI_FILE else PROJECT


def level(decision):
    """Constitution (or the AI part's own root principle), general rule, or law."""
    if decision.kind != "principle":
        return LAW
    if decision.file == CONSTITUTION_FILE:
        return TOP
    if decision.file == AI_FILE and decision.parent is None:
        return TOP
    return GENERAL


def layer(decision):
    return part(decision), level(decision)


def tree_order(decisions):
    """Every decision in depth-first order of the parent tree, roots in file order."""
    by_id, children = core.tree_maps(decisions)
    out, seen = [], set()

    def walk(decision):
        if decision.id in seen:
            return
        seen.add(decision.id)
        out.append(decision)
        for child in children.get(decision.id, []):
            walk(child)

    for decision in decisions:
        if decision.parent not in by_id:
            walk(decision)
    for decision in decisions:     # a cycle the validator refuses still shows up
        walk(decision)
    return out


def present(decisions):
    """The layers that hold at least one decision, in review order, as `(layer, decisions)`."""
    ordered = tree_order(decisions)
    out = []
    for key in LAYERS:
        group = [decision for decision in ordered if layer(decision) == key]
        if group:
            out.append((key, group))
    return out


def members(decisions, key):
    return [decision for decision in tree_order(decisions) if layer(decision) == key]


def rows(decisions, key, filter_name, extra_ids=()):
    """The rows of one layer as `(decision, depth, in_filter)`.

    A decision is shown when it matches the filter; an ancestor in the same layer that does not
    match stays as context, so a child is never shown without the line it comes from. `extra_ids`
    keeps the node the detail is showing in the list even when the filter would hide it."""
    by_id, _children = core.tree_maps(decisions)
    group = members(decisions, key)
    ids = {decision.id for decision in group}
    visible = {decision.id for decision in group if core.matches(decision, filter_name)}
    keep = set(visible) | (set(extra_ids) & ids)
    for decision in group:
        if decision.id in keep:
            keep.update(node.id for node in core.ancestors(decision, by_id) if node.id in ids)
    out = []
    for decision in group:
        if decision.id in keep:
            depth = sum(1 for node in core.ancestors(decision, by_id) if node.id in ids)
            out.append((decision, depth, decision.id in visible))
    return out


def context(decision, decisions):
    """The lines above the decision, from its root principle down to its parent."""
    by_id, _children = core.tree_maps(decisions)
    return core.ancestors(decision, by_id)


def weak_parent(decision, decisions):
    """The parent when it is not approved (pending, changed or rejected), else None."""
    by_id, _children = core.tree_maps(decisions)
    parent = by_id.get(decision.parent)
    if parent is not None and parent.verdict != core.APPROVED:
        return parent
    return None
