"""The single queue of a session file (queue.py): order and position, pure rules.

Every item (decision, command, review) is a node; an edge says "this one comes before that one":
`requires` (command after commands), `needs` (command after the decision or review it waits for) and
`after` (decision or review after commands). `order` sorts the nodes topologically and keeps the base
order (the order the session wrote, its recommendation) whenever nothing forces a change: at each step it
takes the first node of the base order whose prerequisites are already placed. A cycle is an error.

`entries` turns a state (session_core.state) into what the screen lists: position, status, what the item
comes after, what it unlocks, the session's `why` and the next thing to do. No file, no terminal, no clock.

A node is `(group, id)`: group "c" for a command, "a" for something answered (decision or review), so a
schema 2 file, which kept one namespace per list, never mixes a command and a decision with the same name.
"""

from redemoinho_cli.features.backlog.state import decision_failed

SECURITY = "seguranca"


class CycleError(ValueError):
    """The links go round; `nodes` is the cycle, in order."""

    def __init__(self, nodes):
        super().__init__("cycle")
        self.nodes = nodes


def node(item):
    """The node of a parsed item (a task has `name`, a decision or review has `key`)."""
    return ("c", item["name"]) if "name" in item else ("a", item["key"])


def prerequisites(decisions, tasks):
    """{node: [nodes that must come before it]} from the three links."""
    pre = {}
    for task in tasks:
        needs = (task.get("needs") or "").partition("=")[0]
        pre[node(task)] = [("c", name) for name in task.get("requires") or []] + ([("a", needs)] if needs else [])
    for item in decisions:
        pre[node(item)] = [("c", name) for name in item.get("after") or []]
    return pre


def dependents(pre):
    """{node: [nodes that wait for it]}, the reverse of `prerequisites`."""
    out = {}
    for later, before in pre.items():
        for first in before:
            out.setdefault(first, []).append(later)
    return out


def order(nodes, pre):
    """The nodes in a topological order that keeps `nodes`' order when it can; raises CycleError."""
    rank = {n: i for i, n in enumerate(nodes)}
    placed, out, left = set(), [], list(nodes)
    while left:
        ready = next((n for n in left if all(p in placed or p not in rank for p in pre.get(n, []))), None)
        if ready is None:
            raise CycleError(_cycle(left, pre))
        left.remove(ready)
        placed.add(ready)
        out.append(ready)
    return out


def _cycle(left, pre):
    """One cycle among the nodes that could not be placed (each of them waits for another of them)."""
    session, path, current = set(left), [], left[0]
    while current not in path:
        path.append(current)
        current = next(p for p in pre.get(current, []) if p in session)
    return path[path.index(current):] + [current]


def queue_nodes(state):
    """The queue of a state: the parsed order, or (a state built by hand) security decisions, the other
    decisions and the commands, sorted by the links."""
    if state.get("queue"):
        return [("c", q["id"]) if q["kind"] == "command" else ("a", q["id"]) for q in state["queue"]]
    decisions = state.get("decisions", [])
    base = [node(d) for d in sorted(decisions, key=lambda d: d.get("risk") != SECURITY)]
    base += [node(t) for t in state.get("tasks", [])]
    return order(base, prerequisites(decisions, state.get("tasks", [])))


def items_by_node(state):
    found = {node(d): d for d in state.get("decisions", [])}
    found.update({node(t): t for t in state.get("tasks", [])})
    return found


def title(state, which):
    """What the person reads for a node: the command's label (or name), the question of a decision."""
    item = items_by_node(state).get(which)
    if item is None:
        return which[1]
    return (item.get("label") or item["name"]) if which[0] == "c" else item["question"]


def _discarded(item, answers):
    key, _, value = (item.get("needs") or "").partition("=")
    return bool(key) and answers.get(key) is not None and answers[key] != value


def status(item, gated=()):
    """`done`, `failed`, `waiting` or `ready` for one decision, review or command of the state. A decision
    answered with one of its `bad` options is `failed` (its answer does not count as done).

    A command that tolerates failure counts as done after any exit, except one a decision waits on
    (`gated`, the names in some `after`): that decision only opens on an ok result, so the command
    stays `failed` and the screen does not show it done while the decision is still locked."""
    if "name" not in item:
        if decision_failed(item):
            return "failed"
        if item.get("answer"):
            return "done"
        return "waiting" if item.get("locked") else "ready"
    result = item.get("result")
    if result and (result.get("ok") or (item.get("tolerate_failure") and item["name"] not in gated)):
        return "done"
    if result:
        return "failed"
    return "waiting" if item.get("blocked") else "ready"


def entries(state):
    """The queue as the screen lists it, discarded alternatives left out. Each entry: `kind`, `id`,
    `item`, `position` (1, 2, ...), `status`, `before` (nodes it comes after), `open_before` (those not
    done yet), `unlocks` (nodes that wait for it), `why` (the session's reason) and `next` (the first
    item ready to act on; a danger command is never the suggestion)."""
    answers = {d["key"]: d.get("answer") for d in state.get("decisions", [])}
    by = items_by_node(state)
    pre = prerequisites(state.get("decisions", []), state.get("tasks", []))
    after = dependents(pre)
    gated = {name for d in state.get("decisions", []) for name in d.get("after") or []}
    out = []
    for which in queue_nodes(state):
        item = by.get(which)
        if item is None or (which[0] == "c" and _discarded(item, answers)):
            continue
        before = [p for p in pre.get(which, []) if p in by and not (p[0] == "c" and _discarded(by[p], answers))]
        out.append({"kind": item.get("kind") or ("command" if which[0] == "c" else "decision"),
                    "id": which[1], "node": which, "item": item, "position": len(out) + 1,
                    "status": status(item, gated), "before": before,
                    "open_before": [p for p in before if status(by[p], gated) != "done"],
                    "unlocks": [n for n in after.get(which, []) if n in by
                                and not (n[0] == "c" and _discarded(by[n], answers))],
                    "why": item.get("why") or "", "next": False})
    first = next((e for e in out if e["status"] == "ready" and not e["item"].get("danger")), None)
    if first:
        first["next"] = True
    return out


def first_actionable(entries):
    """A única entrada que a ordem estrita deixa agir: a primeira que não está `done` nem `waiting`.

    Um comando que falhou continua sendo a primeira: é ele que precisa rodar de novo antes de a fila
    andar. `entries` pode incluir as concluídas; elas são puladas."""
    return next((e for e in entries if e["status"] in ("ready", "failed")), None)


def next_entry(state):
    """The entry the person should look at first, or None when nothing is ready."""
    return next((e for e in entries(state) if e["next"]), None)
