"""The review "as a legislator" (redemoinho_cli/features/decisions/layers.py): layer by layer, text first.

The project's root principles, general rules and laws come first, the AI part after, marked as
separate; a line shows the lines it comes from as context. Synthetic state in a temporary folder;
the screen is headless.
"""
import asyncio
import json
import unittest

from test_decisions_review import HAVE_TEXTUAL, LAW, StateFixture, record

from redemoinho_cli.features.decisions import layers
from redemoinho_cli.features.decisions import view
from redemoinho_cli.base.i18n import t


class LayerTest(StateFixture):
    def test_layers_come_in_legislator_order_and_the_ai_part_is_apart(self):
        rows = [("architecture.jsonl", record("con-001", kind="principle", text="Princípio.")),
                ("architecture.jsonl", record("arq-001", kind="principle", text="Geral.",
                                              parent="con-001")),
                ("architecture.jsonl", record("arq-002", text="Lei.", parent="arq-001")),
                ("harness.jsonl", record("har-001", kind="principle", text="Custo conta.",
                                         topic="ia")),
                ("harness.jsonl", record("har-002", text="Modelo barato.", parent="har-001",
                                         topic="ia"))]
        self.file.unlink(missing_ok=True)
        for name in {name for name, _row in rows}:
            body = []
            for number, (_name, row) in enumerate([r for r in rows if r[0] == name], 1):
                row["source"] = {"file": f"decisions/data/{name}",
                                 "lines": f"{number}-{number}"}
                body.append(json.dumps(row, ensure_ascii=False))
            (self.data / name).write_text("\n".join(body) + "\n", encoding="utf-8")
        found = self.load()
        self.assertEqual([(key, [d.id for d in group]) for key, group in layers.present(found)],
                         [((layers.PROJECT, layers.TOP), ["con-001"]),
                          ((layers.PROJECT, layers.GENERAL), ["arq-001"]),
                          ((layers.PROJECT, layers.LAW), ["arq-002"]),
                          ((layers.AI, layers.TOP), ["har-001"]),
                          ((layers.AI, layers.LAW), ["har-002"])])
        law = next(d for d in found if d.id == "arq-002")
        self.assertEqual([node.id for node in layers.context(law, found)], ["con-001", "arq-001"])
        self.assertEqual(layers.weak_parent(law, found).id, "arq-001")
        text = view.plain(found, "all")
        self.assertLess(text.index("Princípio."), text.index("Geral."))
        self.assertLess(text.index("Geral."), text.index("Lei."))
        self.assertIn(t("decisions.part.ai"), text)
        self.assertIn(t("decisions.parent.weak", verdict=t("decisions.verdict.pending").lower()),
                      text)
        self.assertIn(t("decisions.layer.progress", todo=1, total=1), text)

    def test_the_row_puts_the_text_first_and_the_id_last(self):
        self.write([record("arq-001", text="O texto vem antes.")])
        title, detail = view.decision_line(self.load()[0])
        self.assertIn("O texto vem antes.", title)
        self.assertNotIn("arq-001", title)
        self.assertTrue(detail.endswith("arq-001"))
        self.assertIn(t("decisions.level.law.project"), detail)



@unittest.skipUnless(HAVE_TEXTUAL, "python-textual is optional")
class LayerScreenTest(StateFixture):
    def drive(self, body, app=None):
        from redemoinho_cli.features.decisions.tui import app as decisions_tui
        if app is None:
            app = decisions_tui.DecisionsApp(data_dir=self.data, reviews_path=self.reviews,
                                             start_layer=LAW)

        async def run():
            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause(0.3)
                await body(app, pilot)

        asyncio.run(run())

    def test_the_detail_shows_the_lines_above_as_context(self):
        self.write([record("arq-001", kind="principle", text="A regra geral de cima."),
                    record("arq-002", text="A lei de baixo.", parent="arq-001")])

        async def body(app, pilot):
            await pilot.press("enter")
            await pilot.pause(0.3)
            head = app.screen.query_one("#head").content.plain
            self.assertIn("A regra geral de cima.", head)
            self.assertIn(t("decisions.parent.weak",
                            verdict=t("decisions.verdict.pending").lower()), head)
            self.assertIn(t("decisions.layer.progress", todo=1, total=1), head)

        self.drive(body)

    def test_the_first_screen_lists_the_layers_in_order(self):
        self.write([record("arq-000", kind="principle", text="Raiz."),
                    record("arq-001", kind="principle", text="Geral.", parent="arq-000"),
                    record("arq-002", text="Lei.", parent="arq-001")])
        from redemoinho_cli.features.decisions.tui import app as decisions_tui
        app = decisions_tui.DecisionsApp(data_dir=self.data, reviews_path=self.reviews)

        async def body(app, pilot):
            self.assertEqual(type(app.screen).__name__, "LayersScreen")
            self.assertEqual([key for key, _group in app.screen.entries],
                             [(layers.PROJECT, layers.TOP), (layers.PROJECT, layers.GENERAL), LAW])
            await pilot.press("enter")
            await pilot.pause(0.2)
            self.assertEqual(app.screen.key, (layers.PROJECT, layers.TOP))

        self.drive(body, app)


if __name__ == "__main__":
    unittest.main()
