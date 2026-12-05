"""Pure rules of a session file's state (src/session_state.py): no file, no terminal, no clock.

They read the state dict that `session_core.state` builds and the screens and `--wait` share them, so the
person and the session see the same "closed", "failed" and "discarded". The file reads stay in sessions.py.
"""

SECURITY = "seguranca"


def failed_tasks(state):
    """Names of the tasks whose last result failed. A failure the script tolerates does not count."""
    return [task["name"] for task in state.get("tasks", [])
            if task.get("result") and not task["result"].get("ok") and not task.get("tolerate_failure")]


def decision_failed(item):
    """A decision answered with one of its `bad` options: the answer means the check failed."""
    answer = item.get("answer")
    return answer is not None and answer in (item.get("bad") or [])


def failed_decisions(state):
    return [item for item in state.get("decisions", []) if decision_failed(item)]


def missing_answers(state):
    """Decisions the person still has to decide: unanswered, and failed ones (their answer does not count)."""
    return [item for item in state.get("decisions", []) if not item.get("answer") or decision_failed(item)]


def is_danger(task):
    """A danger task runs only after the typed confirmation."""
    return bool(task.get("danger"))


def runnable(task):
    """Not waiting for a decision."""
    return not task.get("blocked")


def discarded(state, task):
    """True for a task that waits for a decision already answered with another value: an alternative the
    person did not pick. It never runs, so the screen hides it and the counters leave it out."""
    key, _, value = (task.get("needs") or "").partition("=")
    answers = {item["key"]: item.get("answer") for item in state.get("decisions", [])}
    if key and answers.get(key) is not None and answers[key] != value:
        return True
    # A command that requires a discarded one can never run either.
    by_name = {t["name"]: t for t in state.get("tasks", [])}
    return any(name in by_name and name != task.get("name") and discarded(state, by_name[name])
               for name in task.get("requires") or [])


def live_tasks(state):
    """The tasks the person can still act on: everything except the discarded alternatives."""
    return [task for task in state.get("tasks", []) if not discarded(state, task)]


def summary(state):
    """Counters the screens show: decisions left (security among them; a failed decision is left too),
    tasks ok/failed/left. Danger tasks stay out of the counters: the session file can close without them.
    A discarded alternative is not a task left."""
    missing = missing_answers(state)
    tasks = [task for task in live_tasks(state) if not is_danger(task)]
    ran = [task for task in tasks if task.get("result")]
    return {
        "missing": len(missing),
        "missing_security": sum(1 for item in missing if item.get("risk") == SECURITY),
        "tasks": len(tasks),
        "ok": sum(1 for task in ran if task["result"].get("ok")),
        "failed": sum(1 for task in ran if not task["result"].get("ok")),
    }


def ready_to_close(state):
    """No decision left (a failed one is left) and every runnable task ran ok: the person can say "pronto"."""
    counts = summary(state)
    return counts["missing"] == 0 and counts["ok"] == counts["tasks"]


def finished(state):
    """A session the person can delete with Del: everything closed (`ready_to_close`) and nothing failed, a
    failed decision or task included. An open or failed session is never finished, so Del never takes it.
    A danger command that never ran keeps the session open too: Del would throw that command away."""
    unrun_danger = [t for t in live_tasks(state) if is_danger(t) and not (t.get("result") or {}).get("ok")]
    return (ready_to_close(state) and not failed_decisions(state) and not failed_tasks(state)
            and not unrun_danger)


def task_result_at(state, name):
    """Timestamp of the last log result of a task, or None."""
    for task in state.get("tasks", []):
        if task["name"] == name and task.get("result"):
            return task["result"].get("at")
    return None


def session_event(state, before, seen=None):
    """The first thing `--wait` reports for this state, or None while nothing happened.

    Order: a failed task (its name), then a failed decision (answered with one of its `bad` options: reported
    for as long as it stays failed, even if it was already so when the wait began), then a decision answered
    with a value it did not have in `before` (the answers when the wait began), then everything closed. A
    task failure already there at the start is reported at once too; so is a state that is already closed.

    `seen` ({task: timestamp of the failure the waiter already knew}) makes a failure count only when it is
    newer than that one: the same task failing AGAIN is a new event even though the state looks the same.
    """
    live = {task["name"] for task in live_tasks(state)}
    failed = [name for name in failed_tasks(state) if name in live
              and (seen is None or seen.get(name) != (task_result_at(state, name)))]
    if failed:
        return ("failed", failed[0])
    wrong = failed_decisions(state)
    if wrong:
        return ("decision_failed", (wrong[0]["key"], wrong[0]["answer"]))
    for item in state.get("decisions", []):
        if item.get("answer") is not None and before.get(item["key"]) != item["answer"]:
            return ("answered", (item["key"], item["answer"]))
    if ready_to_close(state):
        return ("closed", None)
    return None
