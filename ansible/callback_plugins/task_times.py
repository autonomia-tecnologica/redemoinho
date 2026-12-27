"""No fim do playbook, lista as tarefas que mais demoraram (somando as voltas de cada uma)."""
import time

from ansible.plugins.callback import CallbackBase

TOP = 15


class CallbackModule(CallbackBase):
    CALLBACK_VERSION = 2.0
    CALLBACK_TYPE = "aggregate"
    CALLBACK_NAME = "task_times"
    CALLBACK_NEEDS_ENABLED = True

    def __init__(self):
        super().__init__()
        self.totals = {}
        self.current = None
        self.began = 0.0

    def _close(self):
        if self.current is not None:
            self.totals[self.current] = self.totals.get(self.current, 0.0) + time.monotonic() - self.began
            self.current = None

    def v2_playbook_on_task_start(self, task, is_conditional):
        self._close()
        self.current, self.began = task.get_name(), time.monotonic()

    def v2_playbook_on_stats(self, stats):
        self._close()
        slow = sorted(self.totals.items(), key=lambda item: -item[1])[:TOP]
        self._display.display("\nTarefas mais lentas (total %.0fs):" % sum(self.totals.values()))
        for name, seconds in slow:
            self._display.display("  %6.1fs  %s" % (seconds, name))
