"""The review of the canonical decisions: the ledger, the stale rule, the plain text and the screen.

Every decision is synthetic and lives in a temporary `docs/decisions/`; the real data and the real
ledger are never read or written. The screen is headless (Textual pilot).
"""
import asyncio
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
sys.path.insert(0, str(ROOT / "src"))

import decisions as core  # noqa: E402
import decisions_cmd  # noqa: E402
import decisions_edit as edit  # noqa: E402
import decisions_layers as layers  # noqa: E402
import decisions_view as view  # noqa: E402
from i18n import t  # noqa: E402

try:
    import textual  # noqa: F401
    HAVE_TEXTUAL = True
except ImportError:
    HAVE_TEXTUAL = False


def record(identifier, text=None, topic="um-assunto", kind="rule", status="decided",
           strength="hard", parent=None):
    return {
        "id": identifier, "topic": topic, "scope": "arch", "kind": kind, "status": status,
        "strength": strength, "text": text or f"Uma decisão {identifier}.", "quote": None,
        "parent": parent, "enforced_by": None, "contradicts_hint": None,
    }


LAW = (layers.PROJECT, layers.LAW)


class StateFixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()
        self.data = self.root / "docs" / "decisions" / "data"
        self.data.mkdir(parents=True)
        self.file = self.data / "test.jsonl"
        self.reviews = self.root / "docs" / "decisions" / "reviews.jsonl"

    def write(self, records):
        rows = []
        for number, item in enumerate(records, 1):
            item = dict(item)
            item.setdefault("source", {"file": "docs/decisions/data/test.jsonl",
                                       "lines": f"{number}-{number}"})
            rows.append(json.dumps(item, ensure_ascii=False))
        self.file.write_text("\n".join(rows) + "\n", encoding="utf-8")

    def load(self):
        return core.load_decisions(self.data, root=self.root)


class LoadTest(StateFixture):
    def test_decisions_come_in_file_order_with_a_fingerprint(self):
        self.write([record("arq-001"), record("arq-002", text="Outra.")])
        found = self.load()
        self.assertEqual([item.id for item in found], ["arq-001", "arq-002"])
        self.assertEqual(found[0].file, "test.jsonl")
        self.assertEqual(found[0].verdict, core.PENDING)
        self.assertNotEqual(found[0].fingerprint, found[1].fingerprint)

    def test_ledger_is_append_only_and_the_last_line_wins(self):
        self.write([record("arq-001")])
        decision = self.load()[0]
        before = self.file.read_text(encoding="utf-8")
        core.record_review(self.reviews, decision, core.APPROVED)
        core.record_review(self.reviews, decision, core.REJECTED, "O texto contradiz o README.")
        rows = [json.loads(line) for line in self.reviews.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([row["verdict"] for row in rows], ["approved", "rejected"])
        self.assertEqual(rows[-1]["note"], "O texto contradiz o README.")
        self.assertEqual(self.file.read_text(encoding="utf-8"), before)
        reviews = core.load_reviews(self.reviews)
        self.assertEqual(reviews["arq-001"].verdict, core.REJECTED)

    def test_rejecting_without_a_note_is_refused(self):
        self.write([record("arq-001")])
        decision = self.load()[0]
        with self.assertRaises(core.ReviewError) as caught:
            core.record_review(self.reviews, decision, core.REJECTED, "  ")
        self.assertEqual(caught.exception.key, "decisions.error.note_required")
        self.assertFalse(self.reviews.exists())

    def test_an_edited_decision_makes_the_old_review_stale(self):
        self.write([record("arq-001", text="Antes.")])
        decision = self.load()[0]
        core.record_review(self.reviews, decision, core.APPROVED)
        self.write([record("arq-001", text="Depois.")])
        changed = self.load()[0]
        changed.review = core.load_reviews(self.reviews)["arq-001"]
        self.assertEqual(changed.verdict, core.STALE)
        self.assertTrue(core.needs_review(changed))

    def test_malformed_ledger_line_is_refused_with_the_place(self):
        self.reviews.write_text('{"decision": "arq-001"}\n', encoding="utf-8")
        with self.assertRaises(core.ReviewError) as caught:
            core.load_reviews(self.reviews)
        self.assertEqual(caught.exception.key, "decisions.error.review_line")
        self.assertEqual(caught.exception.values["line"], 1)


class EditTest(StateFixture):
    def test_apply_field_writes_the_jsonl_and_rolls_back_an_invalid_one(self):
        self.write([record("arq-001", text="Antes.")])
        decision = self.load()[0]
        edit.apply_field(self.data, decision, "text", "Depois.")
        self.assertEqual(self.load()[0].text, "Depois.")
        with self.assertRaises(core.ReviewError):
            edit.apply_field(self.data, self.load()[0], "kind", "invalido")
        self.assertEqual(self.load()[0].text, "Depois.")

    def test_apply_field_refuses_a_read_only_field(self):
        self.write([record("arq-001")])
        with self.assertRaises(core.ReviewError):
            edit.apply_field(self.data, self.load()[0], "id", "outro-001")


class ViewTest(StateFixture):
    def test_counts_separate_pending_from_stale(self):
        self.write([record("arq-001"), record("arq-002")])
        found = self.load()
        core.record_review(self.reviews, found[0], core.APPROVED)
        found[0].review = core.load_reviews(self.reviews)["arq-001"]
        found[1].review = core.Review(core.APPROVED, None, "outra")
        numbers = core.counts(found)
        self.assertEqual(numbers["total"], 2)
        self.assertEqual(numbers["approved"], 1)
        self.assertEqual(numbers["stale"], 1)
        self.assertEqual(numbers["todo"], 1)

    def test_counts_line_shows_the_percentage_evaluated(self):
        self.write([record("arq-001"), record("arq-002")])
        found = self.load()
        core.record_review(self.reviews, found[0], core.APPROVED)
        found[0].review = core.load_reviews(self.reviews)["arq-001"]
        self.assertIn(t("decisions.header.percent", percent=50),
                      view.counts_line(core.counts(found)))

    def test_plain_text_names_the_filter_and_the_review_state(self):
        self.write([record("arq-001", text="O contrato do repositório é o estado canônico.")])
        found = self.load()
        pending = view.plain(found, "pending")
        self.assertIn("arq-001", pending)
        self.assertIn(t("decisions.verdict.pending"), pending)
        approved = view.plain(found, "approved")
        self.assertIn(t("decisions.plain.empty", filter=t("decisions.filter.approved")), approved)

    def test_detail_pairs_show_the_note(self):
        self.write([record("arq-001")])
        decision = self.load()[0]
        decision.review = core.Review(core.REJECTED, "Falta a fonte.", decision.fingerprint)
        text = view.detail_text(decision)
        self.assertIn("Falta a fonte.", text)
        self.assertIn(t("decisions.verdict.rejected"), text)


class TreeTest(StateFixture):
    def test_a_pending_child_keeps_its_approved_parent_as_context(self):
        self.write([record("arq-001", text="Pai."),
                    record("arq-002", text="Filho pendente.", parent="arq-001")])
        found = self.load()
        core.record_review(self.reviews, found[0], core.APPROVED)
        found[0].review = core.load_reviews(self.reviews)["arq-001"]
        rows = layers.rows(found, LAW, "pending")
        self.assertEqual([(item.id, depth, shown) for item, depth, shown in rows],
                         [("arq-001", 0, False), ("arq-002", 1, True)])
        self.assertEqual(core.subtree_pending(found)["arq-001"], 1)

    def test_the_list_indents_the_child_and_names_the_pending_subtree(self):
        self.write([record("arq-001", text="Pai."),
                    record("arq-002", text="Filho pendente.", parent="arq-001")])
        found = self.load()
        by_id, children = core.tree_maps(found)
        pending = core.subtree_pending(found)
        parent_title, parent_detail = view.decision_line(
            found[0], depth=0, children=len(children.get("arq-001", [])),
            pending_below=pending.get("arq-001", 0))
        child_title, _child_detail = view.decision_line(
            found[1], depth=1, children=0, pending_below=0)
        self.assertTrue(parent_title.startswith("▸ Pai."))
        self.assertTrue(child_title.startswith("  · Filho pendente."))
        self.assertIn(t("decisions.decisions.pending_below", count=1), parent_detail)

    def test_extra_ids_keep_a_filtered_out_node_in_the_tree(self):
        self.write([record("arq-001", text="Aprovada."), record("arq-002", text="Pendente.")])
        found = self.load()
        core.record_review(self.reviews, found[0], core.APPROVED)
        found[0].review = core.load_reviews(self.reviews)["arq-001"]
        rows = layers.rows(found, LAW, "pending", extra_ids={"arq-001"})
        self.assertEqual([(item.id, shown) for item, _depth, shown in rows],
                         [("arq-001", False), ("arq-002", True)])

    def test_similar_hints_mark_a_near_duplicate_in_the_same_topic(self):
        self.write([record("arq-001", topic="alfa",
                           text="A proteção está na chave e não no código."),
                    record("arq-002", topic="alfa",
                           text="A proteção fica na chave, não no código."),
                    record("arq-003", topic="beta",
                           text="A proteção está na chave e não no código.")])
        hints = core.similar_hints(self.load())
        self.assertEqual([other for other, _score in hints["arq-001"]], ["arq-002"])
        self.assertNotIn("arq-003", [other for other, _score in hints.get("arq-003", [])])

    def test_layers_come_in_legislator_order_and_the_ai_part_is_apart(self):
        rows = [("constitution.jsonl", record("con-001", kind="principle", text="Princípio.")),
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
                row["source"] = {"file": f"docs/decisions/data/{name}",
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

    def test_the_detail_shows_the_parent_chain_and_the_children(self):
        self.write([record("arq-001", text="Pai."),
                    record("arq-002", text="Filho.", parent="arq-001"),
                    record("arq-003", text="Neto.", parent="arq-002")])
        found = self.load()
        by_id, children = core.tree_maps(found)
        pending = core.subtree_pending(found)
        pairs = dict(view.detail_pairs(found[2], by_id=by_id, children=children,
                                       pending_below=pending.get("arq-003", 0)))
        self.assertIn("arq-002", pairs[t("decisions.field.parent")])
        self.assertEqual(pairs[t("decisions.field.children")], t("decisions.field.leaf"))
        self.assertEqual([node.id for node in core.ancestors(found[2], by_id)],
                         ["arq-001", "arq-002"])


class CommandTest(StateFixture):
    def call_cmd(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = decisions_cmd.main(["review", *args], interactive=False,
                                      data_dir=self.data, reviews_path=self.reviews)
        return code, output.getvalue()

    def test_plain_prints_without_a_terminal(self):
        self.write([record("arq-001")])
        code, output = self.call_cmd("--plain", "--all")
        self.assertEqual(code, 0)
        self.assertIn("arq-001", output)
        self.assertIn(t("decisions.plain.title"), output)

    def test_topic_and_file_filter(self):
        self.write([record("arq-001", topic="alfa"), record("arq-002", topic="beta")])
        code, output = self.call_cmd("--plain", "--all", "--topic", "beta")
        self.assertEqual(code, 0)
        self.assertNotIn("arq-001", output)
        self.assertIn("arq-002", output)
        code, output = self.call_cmd("--plain", "--all", "--file", "test.jsonl")
        self.assertEqual(code, 0)
        self.assertIn("arq-001", output)
        code, output = self.call_cmd("--plain", "--all", "--file", "outro.jsonl")
        self.assertEqual(code, 0)
        self.assertIn(t("decisions.none"), output)

    def test_usage_is_two_and_help_is_zero(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(decisions_cmd.main([], interactive=False), 2)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(decisions_cmd.main(["--help"], interactive=False), 0)


class ScreenTest(StateFixture):
    def app(self, filter_name="pending"):
        import decisions_tui
        return decisions_tui.DecisionsApp(data_dir=self.data, reviews_path=self.reviews,
                                          filter_name=filter_name, start_layer=LAW)

    def drive(self, body, app=None):
        app = self.app() if app is None else app

        async def run():
            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause(0.3)
                await body(app, pilot)

        asyncio.run(run())

    def test_rejection_asks_for_the_note_and_approval_writes_the_ledger(self):
        self.write([record("arq-001", text="Primeira."), record("arq-002", text="Segunda.")])

        async def body(app, pilot):
            screen = app.screen
            self.assertEqual(type(screen).__name__, "DecisionsScreen")
            self.assertEqual([item.id for item in screen.entries], ["arq-001", "arq-002"])
            await pilot.press("r")
            await pilot.pause(0.2)
            self.assertEqual(type(app.screen).__name__, "NoteScreen")
            await pilot.press(*"nota")
            await pilot.press("enter")
            await pilot.pause(0.4)
            rows = [json.loads(line)
                    for line in self.reviews.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(rows[0]["decision"], "arq-001")
            self.assertEqual(rows[0]["verdict"], core.REJECTED)
            self.assertEqual(rows[0]["note"], "nota")
            self.assertEqual([item.id for item in screen.entries], ["arq-002"])
            await pilot.press("a")
            await pilot.pause(0.4)
            rows = [json.loads(line)
                    for line in self.reviews.read_text(encoding="utf-8").splitlines()]
            self.assertEqual([row["decision"] for row in rows], ["arq-001", "arq-002"])
            self.assertEqual(rows[1]["verdict"], core.APPROVED)

        self.drive(body)

    def test_empty_note_keeps_the_screen_open(self):
        self.write([record("arq-001")])

        async def body(app, pilot):
            await pilot.press("r")
            await pilot.pause(0.2)
            await pilot.press("enter")
            await pilot.pause(0.2)
            self.assertEqual(type(app.screen).__name__, "NoteScreen")
            self.assertFalse(self.reviews.exists())

        self.drive(body)

    def test_filter_cycles_and_detail_opens(self):
        self.write([record("arq-001")])

        async def body(app, pilot):
            await pilot.press("f")
            await pilot.pause(0.2)
            self.assertEqual(app.filter_name, "approved")
            await pilot.press("f", "f", "f")
            await pilot.pause(0.2)
            self.assertEqual(app.filter_name, "pending")
            await pilot.press("enter")
            await pilot.pause(0.3)
            self.assertEqual(type(app.screen).__name__, "DecisionScreen")

        self.drive(body)

    def test_arrows_walk_the_file_queue_without_going_back_to_the_list(self):
        self.write([record("arq-001", text="Primeira."), record("arq-002", text="Segunda."),
                    record("arq-003", text="Terceira.")])

        async def body(app, pilot):
            await pilot.press("enter")
            await pilot.pause(0.2)
            detail = app.screen
            self.assertEqual(type(detail).__name__, "DecisionScreen")
            self.assertEqual(detail.decision_id, "arq-001")
            await pilot.press("right")
            await pilot.pause(0.1)
            self.assertEqual(detail.decision_id, "arq-002")
            await pilot.press("right")
            await pilot.pause(0.1)
            self.assertEqual(detail.decision_id, "arq-003")
            await pilot.press("right")
            await pilot.pause(0.1)
            self.assertEqual(detail.decision_id, "arq-003")  # não cruza o fim do arquivo
            await pilot.press("left")
            await pilot.pause(0.1)
            self.assertEqual(detail.decision_id, "arq-002")
            await pilot.press("escape")
            await pilot.pause(0.2)
            self.assertEqual(type(app.screen).__name__, "DecisionsScreen")
            self.assertEqual(app.screen.focus_id, "arq-002")

        self.drive(body)

    def test_arrows_follow_the_full_tree_after_a_review(self):
        self.write([record("arq-001", text="Primeira."), record("arq-002", text="Segunda.")])

        async def body(app, pilot):
            await pilot.press("enter")
            await pilot.pause(0.2)
            detail = app.screen
            await pilot.press("a")
            await pilot.pause(0.3)
            self.assertEqual(detail.decision_id, "arq-001")  # aprovar não troca o item aberto
            await pilot.press("right")
            await pilot.pause(0.2)
            self.assertEqual(detail.decision_id, "arq-002")
            await pilot.press("left")
            await pilot.pause(0.2)
            self.assertEqual(detail.decision_id, "arq-001")  # a árvore inteira continua no caminho

        self.drive(body)

    def test_the_walk_reaches_a_node_the_filter_hides_and_the_list_follows(self):
        self.write([record("arq-001", text="Aprovada."), record("arq-002", text="Pendente.")])
        core.record_review(self.reviews, self.load()[0], core.APPROVED)

        async def body(app, pilot):
            screen = app.screen
            self.assertEqual([item.id for item in screen.entries], ["arq-002"])
            await pilot.press("enter")
            await pilot.pause(0.2)
            detail = app.screen
            self.assertEqual(detail.decision_id, "arq-002")
            await pilot.press("left")
            await pilot.pause(0.2)
            self.assertEqual(detail.decision_id, "arq-001")
            await pilot.press("escape")
            await pilot.pause(0.2)
            box = app.screen.query_one("#decisions")
            self.assertIn("arq-001", [item.id for item in app.screen.entries])
            self.assertEqual(app.screen.entries[box.index].id, "arq-001")

        self.drive(body)

    def test_pending_filter_keeps_the_tree_and_walks_into_a_child(self):
        self.write([record("arq-001", text="Pai."),
                    record("arq-002", text="Filho pendente.", parent="arq-001")])
        core.record_review(self.reviews, self.load()[0], core.APPROVED)

        async def body(app, pilot):
            screen = app.screen
            self.assertEqual([item.id for item in screen.entries], ["arq-001", "arq-002"])
            await pilot.press("enter")  # o pai aprovado aparece como contexto do filho
            await pilot.pause(0.2)
            detail = app.screen
            self.assertEqual(detail.decision_id, "arq-001")
            await pilot.press("right")
            await pilot.pause(0.2)
            self.assertEqual(detail.decision_id, "arq-002")

        self.drive(body)

    def test_arrow_keys_do_not_cross_into_another_layer(self):
        self.write([record("arq-001", text="Lei."),
                    record("arq-002", kind="principle", text="Regra geral.")])

        async def body(app, pilot):
            await pilot.press("enter")
            await pilot.pause(0.2)
            detail = app.screen
            self.assertEqual(detail.decision_id, "arq-001")
            await pilot.press("right")
            await pilot.pause(0.1)
            self.assertEqual(detail.decision_id, "arq-001")  # a regra geral é outra camada

        self.drive(body)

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
        self.write([record("arq-001", kind="principle", text="Geral."),
                    record("arq-002", text="Lei.", parent="arq-001")])
        import decisions_tui
        app = decisions_tui.DecisionsApp(data_dir=self.data, reviews_path=self.reviews)

        async def body(app, pilot):
            self.assertEqual(type(app.screen).__name__, "LayersScreen")
            self.assertEqual([key for key, _group in app.screen.entries],
                             [(layers.PROJECT, layers.GENERAL), LAW])
            await pilot.press("enter")
            await pilot.pause(0.2)
            self.assertEqual(app.screen.key, (layers.PROJECT, layers.GENERAL))

        self.drive(body, app)

    def test_an_approved_parent_shown_as_context_keeps_its_green(self):
        self.write([record("arq-001", text="Pai."),
                    record("arq-002", text="Filho pendente.", parent="arq-001")])
        core.record_review(self.reviews, self.load()[0], core.APPROVED)

        async def body(app, pilot):
            screen = app.screen
            self.assertEqual([item.id for item in screen.entries], ["arq-001", "arq-002"])
            row = screen.query_one("#decisions").children[0]
            spans = row.query_one("Static").content.spans
            self.assertIn(app.st._style(view.verdict_color(core.APPROVED), False),
                          [str(span.style) for span in spans])

        self.drive(body)

    def test_the_detail_shows_the_whole_text_without_ellipsis(self):
        long_text = "Uma decisão completa, sem corte e sem três pontinhos. " * 8
        self.write([record("arq-001", text=long_text)])

        async def body(app, pilot):
            await pilot.press("enter")
            await pilot.pause(0.3)
            row = app.screen.query_one("#fields").children[1]
            content = row.query_one("Static").content.plain
            self.assertIn("Uma decisão completa", content)
            self.assertNotIn("…", content)

        self.drive(body)

    def test_up_down_selects_a_field_and_enter_opens_the_editor(self):
        self.write([record("arq-001", text="Antes.")])

        async def body(app, pilot):
            await pilot.press("enter")
            await pilot.pause(0.2)
            detail = app.screen
            self.assertEqual(detail.decision_id, "arq-001")
            self.assertEqual(detail.selected_field(), "text")
            await pilot.press("down")
            await pilot.pause(0.1)
            self.assertEqual(detail.selected_field(), "topic")
            await pilot.press("enter")
            await pilot.pause(0.2)
            self.assertEqual(type(app.screen).__name__, "FieldScreen")
            await pilot.press("escape")
            await pilot.pause(0.2)
            self.assertEqual(type(app.screen).__name__, "DecisionScreen")

        self.drive(body)

    def test_editing_a_field_writes_it_and_approval_records_the_edit(self):
        self.write([record("arq-001", text="Antes.")])

        async def body(app, pilot):
            await pilot.press("enter")
            await pilot.pause(0.2)
            detail = app.screen
            box = detail.query_one("#fields")
            box.index = next(index for index, row in enumerate(detail.fields)
                             if row[0] == "quote")
            await pilot.press("enter")
            await pilot.pause(0.2)
            self.assertEqual(type(app.screen).__name__, "FieldScreen")
            await pilot.press(*"uma", "space", *"citacao")
            await pilot.press("enter")
            await pilot.pause(0.4)
            self.assertEqual(self.load()[0].quote, "uma citacao")
            await pilot.press("a")
            await pilot.pause(0.4)
            rows = [json.loads(line)
                    for line in self.reviews.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(rows[-1]["decision"], "arq-001")
            self.assertEqual(rows[-1]["verdict"], core.APPROVED)

        self.drive(body)

    def test_approving_under_all_keeps_the_cursor_on_the_same_row(self):
        self.write([record("arq-001"), record("arq-002"), record("arq-003")])

        async def body(app, pilot):
            box = app.screen.query_one("#decisions")
            await pilot.press("down")
            await pilot.pause(0.1)
            self.assertEqual(box.index, 1)
            await pilot.press("a")
            await pilot.pause(0.4)
            self.assertEqual(box.index, 1)
            self.assertEqual(app.screen.entries[box.index].id, "arq-002")

        self.drive(body, self.app(filter_name="all"))


if __name__ == "__main__":
    unittest.main()
