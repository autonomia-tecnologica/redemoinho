"""The decision screen takes an open answer: any text typed under the options, as the decision itself
(src/pending_tui.py DecideScreen, the `open` input). The engine's rules are in test_pending_core.py."""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pending_fixtures import (  # noqa: E402
    PendingFixture, open_session, pending_app, write_spec,
)
import pending_core as core  # noqa: E402
import pending_tui  # noqa: E402

SPEC = {
    "schema": 2, "title": "Aberta", "session": "open-1",
    "decisions": [{"key": "cor", "question": "Qual cor?", "options": ["azul", "verde"], "recommended": "azul"}],
    "tasks": [{"name": "eco", "description": "diz oi", "argv": ["true"]}],
}


class OpenAnswerScreen(PendingFixture):
    def test_typed_text_under_the_options_is_the_answer(self):
        write_spec(self.path, SPEC)
        app = pending_app()
        app.notify = lambda *a, **k: None
        got, limit = [], []

        async def drive():
            async with app.run_test(size=(100, 36)) as pilot:
                await open_session(pilot, app)
                screen = app.screen
                item = screen.state["decisions"][0]
                app.push_screen(pending_tui.DecideScreen(item, screen.st, screen.state), got.append)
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
