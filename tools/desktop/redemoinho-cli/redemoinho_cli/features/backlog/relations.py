"""Who affects whom in a session file: the two links between a decision and a command (pure rules).

`needs` ("decision=value" on a command): the command waits for that answer; another answer discards it.
`after` (a list of commands on a decision): the decision can be answered only after those commands ran ok.
Pure, like state.py: it reads the state dict and returns names; the words the person reads come
from tui/text.py. No file, no terminal, no clock.
"""
from redemoinho_cli.features.backlog.state import discarded, is_danger, live_tasks


def split_needs(needs):
    """(key, value) of a `needs` string; ("", "") when the command waits for no decision."""
    key, _, value = (needs or "").partition("=")
    return key, value


def releases(state, key, option=None):
    """Commands whose `needs` is this decision's key with `option` (any value when `option` is None)."""
    return [task["name"] for task in state.get("tasks", [])
            if split_needs(task.get("needs"))[0] == key
            and (option is None or split_needs(task.get("needs"))[1] == option)]


def discards(state, key, chosen):
    """Commands that die because the decision `key` was answered `chosen` (the other alternatives)."""
    return [task["name"] for task in state.get("tasks", [])
            if split_needs(task.get("needs"))[0] == key
            and split_needs(task.get("needs"))[1] != chosen]


def decision_links(state, decision, option=None):
    """What one decision affects: the commands it releases (for `option`, or all) and the commands it
    waits for (`after`)."""
    return {"releases": releases(state, decision["key"], option), "waits": list(decision.get("after") or [])}


def unlocks(state, task_name):
    """Decisions that wait for this command (its name is in their `after`)."""
    return [item["key"] for item in state.get("decisions", []) if task_name in (item.get("after") or [])]


def task_links(state, task):
    """What one command is waiting on or was discarded by, plus the decisions that wait for it.

    `status`: "waiting" (the decision `key` has no answer yet), "discarded" (answered with `chosen`, not
    `value`), "released" (answered with `value`) or None (the command waits for nothing).
    """
    key, value = split_needs(task.get("needs"))
    answers = {item["key"]: item.get("answer") for item in state.get("decisions", [])}
    links = {"status": None, "key": key, "value": value, "chosen": None,
             "unlocks": unlocks(state, task["name"])}
    if not key:
        return links
    chosen = answers.get(key)
    if chosen is None:
        links["status"] = "waiting"
    elif discarded(state, task):
        links.update(status="discarded", chosen=chosen)
    else:
        links["status"] = "released"
    return links


def requires(state, task):
    """(names this command runs after, those of them still without an ok result)."""
    return list(task.get("requires") or []), list(task.get("waiting_tasks") or [])


def needed_by(state, task_name):
    """Commands that run only after this one (it is in their `requires`)."""
    return [item["name"] for item in state.get("tasks", []) if task_name in (item.get("requires") or [])]


def open_commands(state):
    """Live commands with no result yet, danger ones left out (they never close the file): what is left."""
    return [task["name"] for task in live_tasks(state) if not task.get("result") and not is_danger(task)]
