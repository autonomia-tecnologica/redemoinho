"""Review states: their brand colors and why a rejected decision never reaches an agent.

Pending, stale (alterada), rejected and approved are painted with the CLI scheme of
`redemoinho_cli/base/colors.py`: brand accent, orange warning, red error and a quiet green. A
rejected decision stays in the state but every agent-facing view leaves it out, even after an edit.
Every decision is synthetic and lives in a temporary `docs/decisions/`; the screen is headless.
"""
import asyncio
import contextlib
import io
import unittest

from test_decisions_review import HAVE_TEXTUAL, StateFixture, record

from redemoinho_cli.features.decisions import records as core
from redemoinho_cli.features.decisions import command as decisions_cmd
from redemoinho_cli.features.decisions import view
from redemoinho_cli.ui import screen as tui_common
from redemoinho_cli.base.i18n import t
from redemoinho_cli.base import colors as cli_colors


class StateColorTest(StateFixture):
    def test_review_states_use_the_cli_scheme_styles(self):
        self.assertEqual({verdict: view.verdict_color(verdict) for verdict in
                          (core.PENDING, core.STALE, core.REJECTED, core.APPROVED)},
                         {core.PENDING: "brand", core.STALE: "warn", core.REJECTED: "error",
                          core.APPROVED: "ok"})
        for style in view.VERDICT_STYLE.values():
            self.assertIn(style, cli_colors.STYLES)
        self.assertTrue(view.verdict_bold(core.PENDING))
        self.assertFalse(view.verdict_bold(core.APPROVED))

    def test_the_screen_palette_takes_text_and_states_from_the_cli_scheme(self):
        colors = tui_common.brand_palette()
        scheme = cli_colors.PALETTES["dark"]
        for name in ("brand", "text", "muted", "ok", "warn", "error"):
            self.assertEqual(colors[name], scheme[name])
        self.assertEqual(colors["bad"], scheme["error"])
        self.assertEqual(colors["bg"], tui_common.palette()["bg"])

    def test_plain_paints_the_state_only_with_color_and_shows_the_note(self):
        self.write([record("arq-001"), record("arq-002", text="Outra.")])
        found = self.load()
        found[0].review = core.Review(core.REJECTED, "Falta a fonte.", found[0].fingerprint)
        found[1].review = core.Review(core.APPROVED, None, "outra")
        environ = {"FORCE_COLOR": "1", "COLORTERM": "truecolor"}
        theme = cli_colors.Theme(io.StringIO(), environ)
        painted = view.plain(found, "all", theme=theme)
        self.assertIn(theme.paint("error", t("decisions.verdict.rejected")), painted)
        self.assertIn(theme.paint("warn", t("decisions.verdict.stale")), painted)
        self.assertIn(theme.paint("error", t("decisions.plain.note", note="Falta a fonte.")),
                      painted)
        bare = view.plain(found, "all", theme=cli_colors.Theme(io.StringIO(), {"NO_COLOR": "1"}))
        self.assertNotIn("\x1b[", bare)
        self.assertEqual(bare, view.plain(found, "all"))

    def test_an_edit_after_a_rejection_is_named_and_keeps_the_note(self):
        self.write([record("arq-001")])
        decision = self.load()[0]
        decision.review = core.Review(core.REJECTED, "Falta a fonte.", "antiga")
        self.assertEqual(decision.verdict, core.STALE)
        self.assertEqual(view.state_word(decision), t("decisions.verdict.stale_rejected"))
        _title, detail = view.decision_line(decision)
        self.assertIn("Falta a fonte.", detail)
        self.assertIn("Falta a fonte.", view.detail_text(decision))


class RejectedIsInertTest(StateFixture):
    """A decision the person rejected stays in the state but never reaches an agent as a rule."""

    def setUp(self):
        super().setUp()
        rows = [record("har-001", text="Regra aprovada.", topic="alfa"),
                record("har-002", text="Regra reprovada.", topic="alfa")]
        for row in rows:
            row["scope"] = "harness"
        self.write(rows)
        found = self.load()
        core.record_review(self.reviews, found[1], core.REJECTED, "Isso não vale.")

    def call(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
            code = decisions_cmd.main(list(args), interactive=False, data_dir=self.data,
                                      reviews_path=self.reviews)
        return code, output.getvalue()

    def test_digest_and_context_leave_the_rejected_out(self):
        digest = core.harness_digest(self.data, root=self.root, reviews_path=self.reviews)
        self.assertIn("har-001", digest)
        self.assertNotIn("har-002", digest)
        code, output = self.call("context")
        self.assertEqual(code, 0)
        self.assertIn("har-001", output)
        self.assertNotIn("har-002", output)
        self.assertIn(t("decisions.context.notice", left_out=1), output)

    def test_an_edit_after_the_rejection_does_not_bring_it_back(self):
        rows = [record("har-001", text="Regra aprovada.", topic="alfa"),
                record("har-002", text="Regra reescrita.", topic="alfa")]
        self.write(rows)
        found = core.load_reviewed(self.data, root=self.root, reviews_path=self.reviews)
        self.assertEqual(found[1].verdict, core.STALE)
        self.assertTrue(found[1].rejected_by_person)
        self.assertEqual([item.id for item in core.in_force(found)], ["har-001"])

    def test_topic_open_and_summary_leave_the_rejected_out(self):
        code, output = self.call("topic", "alfa", str(self.data))
        self.assertEqual(code, 0)
        self.assertIn("har-001", output)
        self.assertNotIn("har-002", output)
        _code, output = self.call("summary", str(self.data))
        self.assertIn("Reprovadas pela pessoa", output)
        rejected_section = output.split("Reprovadas pela pessoa", 1)[1].split("##", 1)[0]
        self.assertIn("har-002", rejected_section)
        self.assertNotIn("Regra reprovada.", output)

    def test_an_unknown_domain_is_refused(self):
        code, _output = self.call("context", "nada")
        self.assertEqual(code, 2)


class PlaceIsNotMeaningTest(StateFixture):
    """A new parent or another domain file is not a new meaning: the review stays valid."""

    def test_parent_and_scope_do_not_change_the_fingerprint(self):
        base = record("arq-001", text="Mesma regra.")
        moved = dict(base, parent="arq-009", scope="security")
        self.assertEqual(core.fingerprint(base), core.fingerprint(moved))
        self.assertNotEqual(core.fingerprint(base), core.fingerprint(dict(base, text="Outra.")))
        self.assertNotEqual(core.fingerprint(base), core.fingerprint(dict(base, kind="principle")))

    def test_an_approval_survives_a_move_to_another_parent(self):
        self.write([record("arq-001", text="Pai."), record("arq-002", text="Filho.")])
        found = self.load()
        core.record_review(self.reviews, found[1], core.APPROVED)
        self.write([record("arq-001", text="Pai."),
                    record("arq-002", text="Filho.", parent="arq-001")])
        found = core.load_reviewed(self.data, root=self.root, reviews_path=self.reviews)
        self.assertEqual(found[1].verdict, core.APPROVED)

    def test_the_migration_keeps_every_verdict_and_note_and_only_rehashes(self):
        seen = record("arq-001", text="Vista.", parent="arq-009")
        rejected = record("arq-002", text="Reprovada.")
        unknown = {"decision": "arq-003", "verdict": "approved", "note": None,
                   "fingerprint": "sem-versao"}
        rows = [{"decision": "arq-001", "verdict": "approved", "note": None,
                 "fingerprint": core.legacy_fingerprint(seen)},
                {"decision": "arq-002", "verdict": "rejected", "note": "Falta a fonte.",
                 "fingerprint": core.legacy_fingerprint(rejected)},
                unknown]
        new, changed = core.migrate_review_rows(rows, {"arq-001": [seen], "arq-002": [rejected]})
        self.assertEqual(changed, 2)
        self.assertEqual([(r["decision"], r["verdict"], r["note"]) for r in new],
                         [(r["decision"], r["verdict"], r["note"]) for r in rows])
        self.assertEqual(new[0]["fingerprint"], core.fingerprint(dict(seen, parent=None)))
        self.assertEqual(new[1]["fingerprint"], core.fingerprint(rejected))
        self.assertEqual(new[2], unknown)
        self.assertEqual(rows[0]["fingerprint"], core.legacy_fingerprint(seen))


@unittest.skipUnless(HAVE_TEXTUAL, "python-textual is optional")
@unittest.skipUnless(HAVE_TEXTUAL, "python-textual is optional")
class StateScreenTest(StateFixture):
    def app(self, filter_name="pending"):
        from redemoinho_cli.features.decisions.tui import app as decisions_tui
        return decisions_tui.DecisionsApp(data_dir=self.data, reviews_path=self.reviews,
                                          filter_name=filter_name,
                                          start_layer=("project", "law"))

    def drive(self, body, app=None):
        app = self.app() if app is None else app

        async def run():
            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause(0.3)
                await body(app, pilot)

        asyncio.run(run())

    def test_each_review_state_has_its_brand_color_and_the_rejection_shows_the_note(self):
        self.write([record("arq-001", text="Nova."), record("arq-002", text="Aprovada."),
                    record("arq-003", text="Reprovada."), record("arq-004", text="Antes.")])
        found = self.load()
        core.record_review(self.reviews, found[1], core.APPROVED)
        core.record_review(self.reviews, found[2], core.REJECTED, "Falta a fonte.")
        core.record_review(self.reviews, found[3], core.APPROVED)
        self.write([record("arq-001", text="Nova."), record("arq-002", text="Aprovada."),
                    record("arq-003", text="Reprovada."), record("arq-004", text="Depois.")])
        scheme = cli_colors.PALETTES["dark"]

        async def body(app, pilot):
            screen = app.screen
            styles = {}
            for item, row in zip(screen.entries, screen.query_one("#decisions").children):
                content = row.query_one("Static").content
                styles[item.id] = str(content.spans[0].style)
                if item.id == "arq-003":
                    self.assertIn("Falta a fonte.", content.plain)
            self.assertEqual(styles["arq-001"], f"bold {scheme['brand']}")
            self.assertEqual(styles["arq-002"], scheme["ok"])
            self.assertEqual(styles["arq-003"], f"bold {scheme['error']}")
            self.assertEqual(styles["arq-004"], f"bold {scheme['warn']}")

        self.drive(body, app=self.app(filter_name="all"))


if __name__ == "__main__":
    unittest.main()
