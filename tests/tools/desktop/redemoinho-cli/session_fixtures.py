"""Helpers shared by the test_session_*.py files: the temporary `backlog/` folder and the sample specs.

Nothing here is a test; the session files are `.json` data in a temporary folder (mode 0700, files
0600), so nothing touches the real `backlog/`.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
REPO = ROOT.parent.parent.parent
sys.path.insert(0, str(ROOT))
from redemoinho_cli.features.backlog import model as sessions  # noqa: E402
from redemoinho_cli.features.backlog import queue  # noqa: E402
from redemoinho_cli.features.backlog import runner as core  # noqa: E402

DEMO = {
    "schema": 2, "title": "Demo", "session": "demo-1", "summary": "Resumo curto.",
    "done": [{"text": "criou o arquivo", "ref": "abc123"}],
    "decisions": [
        {"key": "modo", "question": "Agora?", "options": ["agora", "depois"], "recommended": "agora"},
        {"key": "scan", "question": "Scan limpo?", "options": ["revisei", "parar"], "recommended": "revisei",
         "risk": "seguranca", "consequence": "Sem revisar, segredo entra."}],
    "tasks": [
        {"name": "eco", "description": "diz oi", "argv": ["true"]},
        {"name": "adm", "description": "precisa admin", "argv": ["true"], "admin": True, "needs": "scan=revisei"},
        {"name": "apagar", "description": "irreversivel", "argv": ["false"], "danger": True}],
}

GATED = {
    "schema": 2, "title": "Demo", "session": "demo-1",
    "decisions": [{"key": "revisao", "question": "Revisou o scan?", "options": ["revisei, pode seguir", "parar"],
                   "recommended": "revisei, pode seguir", "risk": "seguranca", "after": ["eco"]}],
    "tasks": [{"name": "eco", "description": "diz oi", "argv": ["true"]}],
}

ALTERNATIVES = {
    "schema": 2, "title": "Alternativas", "session": "alt-1",
    "decisions": [{"key": "destino", "question": "Onde fica?", "options": ["nas", "github"], "recommended": "nas"}],
    "tasks": [{"name": "para_nas", "description": "vai para o NAS", "argv": ["true"], "needs": "destino=nas",
               "label": "Envia ao NAS"},
              {"name": "para_github", "description": "vai para o GitHub", "argv": ["true"],
               "needs": "destino=github", "label": "Envia ao GitHub"}],
}


PARTS = {"done": "Mudou o arquivo.", "see": "Abra o arquivo.", "consequence": "Só você sabe se serve."}


def told(item):
    """The queue item with the three parts that a new entry needs (`--check`)."""
    return {**PARTS, **item}


def entry_of(state, which):
    """The queue entry with the id `which`, as the screen lists it."""
    return next(e for e in queue.entries(state) if e["id"] == which)


def plain(sections):
    """The words of the sections of `tui/text.py`, one row per line."""
    lines = []
    for section in sections:
        lines.append("".join(part[0] for part in section.title))
        lines += [" ".join(filter(None, [label, "".join(part[0] for part in parts)])) for label, parts in section.rows]
    return "\n".join(lines)


def screen_lines(app):
    """What the person sees: one string per line of the terminal."""
    return [strip.text for strip in app.screen._compositor.render_strips()]


def write_spec(path, spec):
    """A session file as the session writes it: data only, mode 0600."""
    path = Path(path)
    path.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    path.chmod(0o600)


def quiet_call(argv, **kw):
    """Runs the task without touching the test terminal; an elevated command is never really run."""
    if "su" + "do" in " ".join(argv):
        return 0
    return subprocess.call(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, **kw)


class SessionFixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name).resolve() / "backlog"
        self.dir.mkdir(mode=0o700)
        old = sessions.BASE
        sessions.BASE = self.dir
        self.addCleanup(setattr, sessions, "BASE", old)
        self.log, self.answers = self.dir / "sessoes.log", self.dir / "decisoes"
        self.path = self.dir / "sessao-demo-1.json"
        write_spec(self.path, DEMO)

    def fail_runner(self, *_a, **_k):
        raise AssertionError("must not run anything")



class GatedFixture(SessionFixture):
    def setUp(self):
        super().setUp()
        write_spec(self.path, GATED)

    def ok_log(self, ts="2000-01-01T00:00:00Z", code=0):
        with self.log.open("a", encoding="utf-8") as fh:
            fh.write(f"{ts} {'info' if code == 0 else 'error'} demo-1 eco "
                     f"{'ok' if code == 0 else 'falhou'} exit={code}\n")


def session_app(colors=None):
    """The `redemoinho backlog` app over the temporary `backlog/` (the only space in the test). It starts on the
    core's menu, as an explicit `--repo` does: the first level would hide a core with nothing to look at."""
    from redemoinho_cli.features.backlog.tui import app as backlog_tui
    from redemoinho_cli.features.backlog.tui import screens as session_tui
    from redemoinho_cli.features.backlog import spaces
    found = spaces.discover()
    colors = session_tui.brand_palette() if colors is None else colors
    return backlog_tui.BacklogApp(found, colors=colors,
                                  start=found[0])


async def open_session(pilot, app):
    """From the space's main menu (the first screen), Enter on the first session opens it."""
    await pilot.press("enter")
    await pilot.pause(0.3)
    assert type(app.screen).__name__ == "DetailScreen", type(app.screen).__name__
