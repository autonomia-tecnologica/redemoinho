"""The decision screen takes an open answer: any text typed under the options, as the decision itself
(redemoinho_cli/features/backlog/tui/screens.py DecideScreen, the `open` input). The engine's rules are in test_session_core.py."""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from session_fixtures import (  # noqa: E402
    SessionFixture, open_session, session_app, write_spec,
)
from redemoinho_cli.features.backlog import runner as core  # noqa: E402
from redemoinho_cli.features.backlog.tui import screens as session_tui  # noqa: E402

SPEC = {
    "schema": 2, "title": "Aberta", "session": "open-1",
    "decisions": [{"key": "cor", "question": "Qual cor?", "options": ["azul", "verde"], "recommended": "azul"}],
    "tasks": [{"name": "eco", "description": "diz oi", "argv": ["true"]}],
}


class OpenAnswerScreen(SessionFixture):
    def test_typed_text_under_the_options_is_the_answer(self):
        write_spec(self.path, SPEC)
        app = session_app()
        app.notify = lambda *a, **k: None
        got, limit = [], []

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await open_session(pilot, app)
                screen = app.screen
                item = screen.state["decisions"][0]
                app.push_screen(session_tui.DecideScreen(item, screen.st, screen.state), got.append)
                await pilot.pause(0.3)
                field = app.screen.query_one("#open")
                limit.append(field.max_length)
                field.focus()
                await pilot.pause(0.1)
                await pilot.press(*"amarelo")
                await pilot.press("enter")
                await pilot.pause(0.3)

        asyncio.run(drive())
        self.assertEqual(limit, [core.OPEN_ANSWER_MAX])
        self.assertEqual(got, ["amarelo"])


if __name__ == "__main__":
    import unittest
    unittest.main()
