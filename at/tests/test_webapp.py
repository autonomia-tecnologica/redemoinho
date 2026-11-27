"""The WebApp server: its routes, its guards, and the doors of the look.

The server runs for real, on an ephemeral port, in a thread — a route tested by
calling its function is a route whose routing is not tested.
"""

from __future__ import annotations

import base64
import http.client
import io
import json
import os
import re
import socket
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import contextmanager, redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from at import i18n
from at.core import (
    actors,
    assist,
    audit,
    boot,
    jev,
    paths,
    permissions,
    secrets,
    settings,
    strongbox,
    tables,
)
from at.data import schema, store
from at.encryption import vault
from at.tests import POLL
from at.ui.webapp import app as webapp
from at.ui.webapp import keys as webapp_keys
from at.ui.webapp import strongbox_links


def interface_fields(name: str, source_name: str = "store.ts") -> set[str]:
    """The fields a `lib/*.ts` interface declares — which is what the page reads
    from an entry of the payload.

    Parsed and not listed, so that adding a field to the interface is what makes
    the server owe it: a list written here by hand would be the same manual
    promise the code already failed to keep twice.
    """
    source = (webapp.HERE / "src" / "lib" / source_name).read_text(encoding="utf-8")
    body = re.search(rf"export interface {name} \{{(.*?)\n\}}", source, re.S)
    assert body, f"the interface {name} is not in store.ts"
    return set(re.findall(r"^\s*(\w+)\??:", body.group(1), re.M))


def bundle():
    """This process, made into the FROZEN artifact for the length of a `with`.

    `sys.frozen` is the one attribute the frozen loader sets, so patching it is
    how a test is the bundle without building one — and it is the artifact that
    answers the WebApp's entrance (`paths.source`), not a flag a test could set
    any other way.
    """
    return mock.patch.object(sys, "frozen", True, create=True)


class ServerCase(unittest.TestCase):
    # What `make_server` is handed, and it is here so a class that wants a
    # DIFFERENT server says which one without rebuilding the harness: the server
    # a run from the source tree builds is this one with `asks=False`
    # (`TheDevServer`), and everything else about the folder is untouched.
    server_args: dict = {}

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.root = Path(self.scratch.name)
        self.env = mock.patch.dict(
            os.environ, {"AT_ROOT": str(self.scratch.name), "AT_LANG": "pt_BR"}
        )
        self.env.start()
        i18n.reset()
        # A Chave Principal é global do PROCESSO (`keys._main`), e um teste
        # anterior que subiu um webapp de verdade a deixa de pé: `keys.boot` lê
        # a Chave do arquivo da MÁQUINA (`~/.config/at/AT_MAIN_KEY`) quando ele
        # existe, então o teste que rodou antes do `test_webapp` deixa a Chave
        # da instância vazando para cá — e o `/api/ask`, que cai em
        # `keys.main_key()`, passa a achar que o pedido trouxe uma Chave, o que
        # desliga o hint do assist por um motivo que este teste não escolheu.
        # Zera na entrada e devolve na saída, para o teste que QUER uma Chave
        # continuar podendo pôr a sua (a classe que a liga o faz por cima).
        held_main = webapp_keys.main_key()
        webapp_keys.keep_main_key(None)
        self.addCleanup(webapp_keys.keep_main_key, held_main)
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()
        with redirect_stdout(io.StringIO()):
            tables.create("role", {"name": "primeira"})

        self.server = webapp.make_server(0, **self.server_args)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": POLL}, daemon=True,
        )
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.env.stop()
        i18n.reset()
        self.scratch.cleanup()

    # -- the two doors, so a test reads as what it does ---------------------

    def get(self, path: str,
            headers: dict | None = None) -> tuple[int, object, bytes]:
        """A refusal is an answer too: it comes back with its status, never as
        an exception a test has to catch to say what it expected."""
        request = urllib.request.Request(self.url(path), headers=headers or {})
        try:
            with urllib.request.urlopen(request) as answer:
                return answer.status, answer.headers, answer.read()
        except urllib.error.HTTPError as error:
            body = error.read()
            error.close()
            return error.code, error.headers, body

    def post(self, path: str, payload: object, headers: dict | None = None):
        status, _, answer = self.post_full(path, payload, headers)
        return status, answer

    def post_full(self, path: str, payload: object, headers: dict | None = None):
        """The write AND its answer headers — which is what a session opens by.

        It is a door of its own because `post` is read as the pair a caller
        wants; whoever needs the `Set-Cookie` asks here, and nobody has to
        unpick a tuple that is only sometimes a triple.
        """
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.url(path), data=body, method="POST",
            headers={"Content-Type": "application/json", **(headers or {})},
        )
        try:
            with urllib.request.urlopen(request) as answer:
                return answer.status, answer.headers, json.loads(answer.read())
        except urllib.error.HTTPError as error:
            headers_out, raw = error.headers, error.read()
            error.close()
            return error.code, headers_out, json.loads(raw)

    def status(self, path: str, method: str = "GET", headers: dict | None = None) -> int:
        request = urllib.request.Request(self.url(path), method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(request) as answer:
                return answer.status
        except urllib.error.HTTPError as error:
            error.close()
            return error.code

    def url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}"


class TheState(ServerCase):
    def test_it_says_whether_the_interpreter_is_on(self):
        # The page draws the box, the balloon and the chat off this one answer:
        # turning the interpreter off has to reach the screen, and the screen owns
        # no rule that could guess it.
        _, _, body = self.get("/api/state")
        self.assertIs(json.loads(body)["interpreter"], True)

    def test_the_switch_of_the_core_is_what_the_page_reads(self):
        # With it off there is no box, no balloon and no chat — and the page learns
        # it from here, because the page owns no rule that could guess it.
        settings.save({**settings.load(), "interpreter": False})
        _, _, body = self.get("/api/state")
        self.assertIs(json.loads(body)["interpreter"], False)




    def test_it_carries_the_brand(self):
        # The panel's `#brand` and the entrance's heading are the same word, and
        # it was missing from this list for as long as the list has existed: the
        # one screen that drew it was drawing nothing, and nothing said so.
        _, _, body = self.get("/api/state")
        self.assertEqual(json.loads(body)["labels"]["brand"]["pt_BR"], "AT")

    def test_it_carries_the_theme_registry_and_the_language(self):
        _, _, body = self.get("/api/state")
        state = json.loads(body)
        self.assertEqual(state["lang"], "pt_BR")
        self.assertTrue(any(theme["id"] == "at" for theme in state["themes"]))
        self.assertTrue(all(set(theme["sides"]) <= {"light", "dark"} and theme["sides"]
                             for theme in state["themes"]))
        at_row = next(theme for theme in state["themes"] if theme["id"] == "at")
        self.assertEqual(sorted(at_row["sides"]), ["dark", "light"])


class TheTablePayload(ServerCase):






    def test_an_unknown_table_is_answered_not_crashed(self):
        self.assertEqual(self.status("/api/table/no-such-table"), 404)


class TheHashedField(ServerCase):
    """The field whose value never reaches the page (§4, ).

    The record builder is where the leak was: it handed `row.get(name)` to the
    page as `raw`, so the stored value of every field travelled to the browser.
    With the field hashed, the engine refuses to hand it over — the cell draws
    the mask, and `raw` carries nothing.
    """

    SECRET = "segredo-do-ator"

    # The product ships no hashed field yet — the `actor` table is  — so
    # the page is asked about a table of the instance's own.
    KEEPER = {
        "id": "keeper",
        "order": 90,
        "name": {"one": "table.task.name.one", "many": "table.task.name.many"},
        "store": "data/keepers.jsonl",
        "primary": "name",
        "columns": ["name", "credential"],
        "fields": {
            "id": {"label": "table.field.id"},
            "name": {"label": "table.task.field.text"},
            "credential": {"label": "table.task.field.desc", "type": "hashed"},
        },
    }

    def setUp(self):
        super().setUp()
        where = paths.data_dir() / schema.SCHEMA_DIR / "keeper.json"
        where.write_text(
            json.dumps(self.KEEPER, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        schema.reset()
        with redirect_stdout(io.StringIO()):
            tables.create("keeper", {"name": "portão", "credential": self.SECRET})

    def tearDown(self):
        # The declarations are cached per process and this folder is gone: a
        # cache left behind would hand the next test a table that is not there.
        schema.reset()
        super().tearDown()

    def cell(self, name: str) -> dict:
        _, _, body = self.get("/api/table/keeper")
        record = json.loads(body)["records"][0]
        return next(field for field in record["fields"] if field["name"] == name)

    def test_the_cell_shows_the_mask(self):
        self.assertEqual(self.cell("credential")["value"], i18n.tr("table.word.hashed"))

    def test_the_payload_carries_no_stored_value_for_the_field(self):
        # Neither the credential nor the derivation it became: the answer is
        # read as bytes, because that is what leaves the process.
        _, _, body = self.get("/api/table/keeper")
        self.assertNotIn(self.SECRET.encode("utf-8"), body)
        self.assertNotIn(b"argon2id", body)
        self.assertIsNone(self.cell("credential")["raw"])

    def test_every_other_field_still_carries_what_is_stored(self):
        self.assertEqual(self.cell("name")["raw"], "portão")



class TheSealedField(ServerCase):
    """The field whose value never reaches the page either (§4, ).

    The product ships this one — `secret` is a system table — so the page is
    asked about the table itself, with no declaration of the instance's own in
    the way: the envelope stays in the folder, the cell draws the mask, and
    `raw` carries nothing.
    """

    PHRASE = "mariazinha comeu todo o pudim"
    VALUE = "credencial-de-exemplo"

    def setUp(self):
        super().setUp()
        self.row = secrets.seal("credencial", "notifier", self.VALUE, self.PHRASE)

    def cell(self, name: str) -> dict:
        _, _, body = self.get("/api/table/secret")
        record = json.loads(body)["records"][0]
        return next(field for field in record["fields"] if field["name"] == name)

    def test_the_cell_shows_the_mask(self):
        self.assertEqual(self.cell("value")["value"], i18n.tr("table.word.sealed"))

    def test_the_payload_carries_neither_the_value_nor_the_envelope(self):
        # The answer is read as bytes, because that is what leaves the process —
        # and the phrase that opens neither travels nor is anywhere in it.
        _, _, body = self.get("/api/table/secret")
        self.assertNotIn(self.VALUE.encode("utf-8"), body)
        self.assertNotIn(self.row["value"].encode("utf-8"), body)
        self.assertNotIn(self.PHRASE.encode("utf-8"), body)
        self.assertIsNone(self.cell("value")["raw"])



class TheLook(ServerCase):
    def test_base_css_is_served(self):
        status, headers, body = self.get("/base.css")
        self.assertEqual(status, 200)
        self.assertIn("text/css", headers["Content-Type"])
        self.assertEqual(body, (webapp.ASSETS / "base.css").read_bytes())

    def test_a_theme_is_resolved_by_lookup(self):
        _, _, body = self.get("/theme.css?theme=at")
        self.assertEqual(body.decode("utf-8"),
                         (webapp.THEMES / "at.css").read_text(encoding="utf-8"))

    def test_the_dark_side_is_a_second_file(self):
        _, _, body = self.get("/theme.css?theme=at&dark")
        self.assertEqual(body.decode("utf-8"),
                         (webapp.THEMES / "at-dark.css").read_text(encoding="utf-8"))

    def test_a_frozen_theme_falls_back_to_the_default(self):
        # The seven community themes are frozen (2026-10-22): an old
        # preference naming one gets `at`, never an error.
        _, _, body = self.get("/theme.css?theme=gothic")
        self.assertEqual(body.decode("utf-8"),
                         (webapp.THEMES / "at.css").read_text(encoding="utf-8"))

    def test_an_id_that_names_no_theme_falls_back_to_the_default(self):
        _, _, body = self.get("/theme.css?theme=../../etc/passwd")
        self.assertEqual(body.decode("utf-8"),
                         (webapp.THEMES / f"{webapp.DEFAULT_THEME}.css").read_text(encoding="utf-8"))

    def test_the_document_carries_the_policy(self):
        # 500 is what a checkout without a build answers, and 200 what a built
        # one does — the policy travels on both, because it is the only route
        # that runs anything.
        status, headers, _ = self.get("/")
        self.assertIn(status, (200, 500))
        self.assertEqual(headers["Content-Security-Policy"], webapp.CSP)

    @unittest.skipUnless((webapp.UI_DIR / "index.html").is_file(),
                         "the page is not built: npm ci && npm run build")
    def test_the_build_keeps_the_policy_and_the_look(self):
        # The build is where the policy is easiest to break in silence: an inline
        # `<script>` or a `data:` asset would simply never run. And the LOOK has
        # to come out of it — Vite removes a stylesheet it cannot resolve on
        # disk, which is how the first build shipped without `base.css`.
        built = (webapp.UI_DIR / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="/theme.css"', built)
        self.assertIn('href="/base.css"', built)
        self.assertIn('src="/js/boot.js"', built)
        self.assertNotIn("data:", built)
        index = (webapp.UI_ASSETS / built.split("/assets/")[1].split('"')[0])
        self.assertTrue(index.is_file())
        script = (webapp.UI_ASSETS / built.split('src="/assets/')[1].split('"')[0])
        self.assertNotIn("</script>", script.read_text(encoding="utf-8"))

    def test_boot_js_is_served(self):
        status, headers, body = self.get("/js/boot.js")
        self.assertEqual(status, 200)
        self.assertIn("text/javascript", headers["Content-Type"])
        self.assertIn(b"at.theme", body)




    @unittest.skipUnless((webapp.UI_DIR / "index.html").is_file(),
                         "the page is not built: npm ci && npm run build")
    def test_the_build_stretches_under_the_system_bars(self):
        built = (webapp.UI_DIR / "index.html").read_text(encoding="utf-8")
        self.assertIn(
            'content="width=device-width, initial-scale=1, viewport-fit=cover"', built)
        # The meta is the target the boot rewrites before the first paint.
        self.assertIn('<meta name="theme-color" content="#f6f1ff">', built)
        self.assertIn('<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#1f1233">', built)

    def test_the_bar_colour_is_read_from_the_theme_css_on_both_doors(self):
        # `js/boot.js` and `lib/theme.ts` both take the bars' colour from the
        # theme's own `--surface-canvas`; the two repeat the reading on purpose,
        # so a file that loses it loses the bars in its own half of the run.
        _, _, body = self.get("/js/boot.js")
        page = (webapp.HERE / "src" / "lib" / "theme.ts").read_text(encoding="utf-8")
        for source in (body.decode("utf-8"), page):
            self.assertIn("theme-color", source)
            self.assertIn("--surface-canvas", source)


class TheAddress(ServerCase):
    """A view has a path — `/task`, `/task/3` — and the page owns the vocabulary."""



    def test_the_server_keeps_its_own_answers(self):
        # What IS the server's own keeps its own answer: the API refuses a table
        # nobody declared, and a font nobody pinned is not served.
        self.assertEqual(self.status("/api/table/no-such-table"), 404)
        self.assertEqual(self.status("/vendor/no-such-font"), 404)



class TheDoors(ServerCase):
    """A name that is a path is refused before the disk is touched."""

    def test_an_icon_name_that_escapes_is_refused(self):
        for name in ("../app.py", "a/../code.svg", "..", ".hidden.svg", "", "code.svg/"):
            self.assertIsNone(webapp.served(webapp.ICONS, name), name)





    def test_a_hosted_key_nobody_pinned_is_refused(self):
        self.assertEqual(self.status("/vendor/no-such-font"), 404)























class TheStateContract(ServerCase):
    """Every key the page reads from `/api/state` is a key the server sends.

    The two sides are different languages, and a name that drifts between them is
    INVISIBLE: the page reads `undefined`, a part of the panel comes out empty, and
    nothing anywhere says why. It happened — the server sent `tables` and the page
    asked for `kinds`, and the sidebar listed no table at all.
    """

    def test_every_key_the_page_reads_is_a_key_the_server_sends(self):
        source = (webapp.HERE / "src" / "lib" / "store.ts").read_text(encoding="utf-8")
        reads = set(re.findall(r"state\.([a-zA-Z_]+)", source))
        self.assertTrue(reads, "the page reads no key at all — did applyState move?")
        self.assertEqual(sorted(reads - set(webapp.state_payload())), [])

    def test_the_page_starts_with_no_table_and_the_server_hands_it_some(self):
        # The other half: the keys match AND the list is not empty, because a
        # payload that is present and empty leaves the panel just as blank.
        self.assertTrue(webapp.state_payload()["tables"])

    def test_every_entry_carries_what_the_page_interface_declares(self):
        # The same defect, one floor down: it is not enough for the top-level key
        # to match — the ENTRY has to carry the names the page reads. It happened
        # twice, the second time as `name` against `label`: the sidebar listed a
        # count with no word beside it.
        state = webapp.state_payload()
        for interface, entries in (
            ("Kind", state["tables"]),
            ("ThemeRow", state["themes"]),
        ):
            self.assertTrue(entries, interface)
            declared = interface_fields(interface)
            for entry in entries:
                self.assertEqual(sorted(declared - set(entry)), [], f"{interface}: {entry}")


class ThePageWords(ServerCase):
    """Every word the page asks for by name is a word the server hands over.

    It is the same defect the state contract catches one floor down, and it is
    INVISIBLE for the same reason: the page writes `word("people")`, the server
    never sends `people`, and the line comes out empty with nothing saying why.
    Ask the page what it asks for; the catalog is what has to answer.
    """

    def asked(self) -> set[str]:
        found: set[str] = set()
        for source in (webapp.HERE / "src").rglob("*"):
            if source.suffix not in (".ts", ".vue"):
                continue
            found |= set(
                re.findall(r'word\(\s*"([a-z0-9_]+)"\s*\)', source.read_text(encoding="utf-8"))
            )
        return found


    def test_every_word_the_page_reads_is_one_the_server_sends(self):
        self.assertEqual(sorted(self.asked() - set(webapp.PAGE_WORDS)), [])


class TheProjectBranch(ServerCase):
    """The tree of the panel, and the page a project opens."""

    def setUp(self):
        super().setUp()
        with redirect_stdout(io.StringIO()):
            tables.create("project", {"name": "Autonomia", "status": "active"})
            tables.create("project", {"name": "Site", "status": "active", "parent": "1"})
            # The task that already exists from the base case names no project.
            tables.create("task", {"text": "ligada", "project": "1"})
            tables.create("task", {"text": "do site", "project": "2"})















class TheQueue(unittest.TestCase):
    """A FILA do servidor — a do kernel, a de `listen()`.

    O `socketserver` deixa 5, e o servidor é HTTP/1.0 (sem keep-alive): cada
    request é uma conexão nova. Com 300 conexões simultâneas o kernel
    descartava o SYN (298 timeouts, 6089 `TcpExtListenOverflows`) — a fila
    encheu e o pedido morreu antes de chegar.
    """

    def test_the_queue_is_deep_enough_for_the_burst(self):
        self.assertEqual(webapp.Server.request_queue_size, 128)


class TheProseDoors(ServerCase):
    def setUp(self):
        super().setUp()
        (paths.prose_dir()).mkdir(exist_ok=True)
        (paths.prose_dir() / "nota.md").write_text("# oi\n", encoding="utf-8")























class TheProseCrudRoutes(ServerCase):
    """`POST /api/file/{create,rename,delete}` — the tree's own CRUD (TASK-120,
    /7), over the same door `prose.inside` already enforces."""

    def setUp(self):
        super().setUp()
        (paths.prose_dir()).mkdir(exist_ok=True)
        (paths.prose_dir() / "nota.md").write_text("# oi\n", encoding="utf-8")

















class TheEvents(ServerCase):
    """`/api/events` — a escrita em `Biblioteca/` chega à aba aberta, sem
    recarregar (TASK-128, /3).

    O vigia que varre de verdade vive em `beat()` (provado em `test_clock.py`);
    aqui o que se prova é o FIO — o que uma conexão recebe quando ALGUÉM
    publica no `Broadcaster` do servidor, sem precisar do relógio de pé.
    """

    def open(self) -> tuple[http.client.HTTPConnection, http.client.HTTPResponse]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(conn.close)
        conn.request("GET", "/api/events")
        return conn, conn.getresponse()





class TheConvertRoute(ServerCase):
    """`POST /api/convert` — o botão direito do arquivo (TASK-165, /4)."""

    def setUp(self):
        super().setUp()
        (paths.prose_dir()).mkdir(exist_ok=True)
        (paths.prose_dir() / "nota.md").write_text("# Título\n\nUm parágrafo.", encoding="utf-8")












class TheReminderClosing(ServerCase):
    """`POST /api/reminders/close` — o "esta já foi" da pessoa sobre a instância
    corrente de um lembrete.

    O ato passa pela porta única (`at.ui.ask.run`), então a linha de auditoria é
    a mesma de toda escrita do WebApp; e o motor devolve a lista nova de
    `closed`, nunca escrevendo na tabela por conta própria.
    """

    def reminder(self, values: dict) -> dict:
        with redirect_stdout(io.StringIO()):
            return tables.create("reminder", values)

    def shown(self) -> list[dict]:
        _, _, body = self.get("/api/reminders")
        return json.loads(body)["reminders"]

    def close(self, pid: object, instance: object):
        return self.post("/api/reminders/close", {"id": pid, "instance": instance})









class TheStrongboxDoor(ServerCase):
    """`GET /api/strongbox` — a lista dos `.enc`, e só (TASK-156, /3).

    A recusa por permissão é a de `TheCeiling` (o mesmo teste que cobre TODA
    rota de leitura, `/api/strongbox` incluída) — aqui só o que a rota é dona de
    provar: o que ela lista.
    """

    def test_the_listing_carries_every_enc_and_nothing_else(self):
        (paths.strongbox_dir() / "claro.txt").write_text("ainda nao selado", encoding="utf-8")
        strongbox.seal_file(paths.strongbox_dir() / "claro.txt", b"k" * 32)
        _, _, body = self.get("/api/strongbox")
        listing = json.loads(body)
        self.assertEqual([f["path"] for f in listing["files"]], ["claro.txt.enc"])

    def test_an_empty_cofre_answers_an_empty_list(self):
        _, _, body = self.get("/api/strongbox")
        self.assertEqual(json.loads(body)["files"], [])

    def test_a_file_still_clear_does_not_show_up(self):
        (paths.strongbox_dir() / "claro.txt").write_text("ainda nao selado", encoding="utf-8")
        _, _, body = self.get("/api/strongbox")
        self.assertEqual(json.loads(body)["files"], [])


class TheStrongboxOpenDoor(ServerCase):
    """`POST /api/strongbox/open` + `GET /api/strongbox/download` — the one-time
    link that hands back the clear without ever writing it to disk.

    `_held`/`addCleanup` follow the same care `setUp` already takes with
    `keys._main`: the Vault's key is global to the PROCESS, and a test that
    changes it has to hand back what was there before it ends.
    """

    KEY = b"k" * 32

    def setUp(self):
        super().setUp()
        held = webapp_keys._keys.get(webapp_keys.STRONGBOX_KEY_ENV)
        webapp_keys._keys[webapp_keys.STRONGBOX_KEY_ENV] = self.KEY
        self.addCleanup(webapp_keys._keys.pop, webapp_keys.STRONGBOX_KEY_ENV, None)
        if held is not None:
            self.addCleanup(webapp_keys._keys.__setitem__,
                            webapp_keys.STRONGBOX_KEY_ENV, held)

    def seal(self, name: str, content: bytes, key: bytes | None = None) -> str:
        where = paths.strongbox_dir() / name
        where.parent.mkdir(parents=True, exist_ok=True)
        where.write_bytes(content)
        strongbox.seal_file(where, key if key is not None else self.KEY)
        return f"{name}{strongbox.SUFFIX}"

    def test_a_path_outside_the_listing_is_refused_before_any_link_exists(self):
        status, answer = self.post("/api/strongbox/open", {"path": "../outside.enc"})
        self.assertEqual(status, 400)
        self.assertEqual(answer["error"], "bad request")

    def test_with_no_key_this_boot_opening_is_refused(self):
        path = self.seal("photo.png", b"image bytes")
        webapp_keys._keys.pop(webapp_keys.STRONGBOX_KEY_ENV, None)
        status, answer = self.post("/api/strongbox/open", {"path": path})
        self.assertEqual(status, 503)
        self.assertEqual(answer["error"], i18n.tr("strongbox.no_key"))

    def test_a_minted_link_opens_the_clear_exactly_once(self):
        clear = b"image bytes, nothing ciphered here"
        path = self.seal("photo.png", clear)
        status, opened = self.post("/api/strongbox/open", {"path": path})
        self.assertEqual(status, 200)
        self.assertEqual(opened["kind"], "image")
        url = opened["url"]
        self.assertTrue(url.startswith("/api/strongbox/download?token="))

        status, headers, body = self.get(url)
        self.assertEqual(status, 200)
        self.assertEqual(body, clear)  # the clear, never the `.enc`
        self.assertEqual(headers["Content-Type"], "image/png")
        self.assertIn('inline; filename="photo.png"', headers["Content-Disposition"])
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")

        # Walking the SAME link a second time finds nothing — the token was
        # already spent by the first `take`, and the Vault keeps no copy of it.
        status, _, _ = self.get(url)
        self.assertEqual(status, 404)

    def test_the_open_answers_the_kind_the_page_draws(self):
        # The kind travels WITH the address, so the page knows how to draw the
        # file before it walks the one-time link (`strongbox.look`).
        text = self.seal("nota.txt", "uma nota com acento".encode("utf-8"))
        status, opened = self.post("/api/strongbox/open", {"path": text})
        self.assertEqual(status, 200)
        self.assertEqual(opened["kind"], "text")

        pdf = self.seal("doc.pdf", b"%PDF-1.7\n")
        _, opened = self.post("/api/strongbox/open", {"path": pdf})
        self.assertEqual(opened["kind"], "pdf")

        # A `.txt` that is not valid UTF-8 has no text viewer — it downloads.
        broken = self.seal("quebrado.txt", b"caf\xe9")
        _, opened = self.post("/api/strongbox/open", {"path": broken})
        self.assertEqual(opened["kind"], "other")

    def test_an_unlisted_extension_downloads_as_an_attachment(self):
        # `.html` is the case the person raised: opening this as a document
        # would run whatever is inside it in AT's own origin. It leaves as
        # `octet-stream` and `attachment`, never as `text/html`.
        path = self.seal("page.html", b"<script>alert(1)</script>")
        _, opened = self.post("/api/strongbox/open", {"path": path})
        _, headers, body = self.get(opened["url"])
        self.assertEqual(headers["Content-Type"], "application/octet-stream")
        self.assertIn('attachment; filename="page.html"', headers["Content-Disposition"])
        self.assertEqual(body, b"<script>alert(1)</script>")

    def test_an_svg_is_an_attachment_too_despite_being_an_image(self):
        # SVG is XML and may carry `<script>`: "is it an image" is not the rule.
        path = self.seal("drawing.svg", b"<svg onload='alert(1)'></svg>")
        _, opened = self.post("/api/strongbox/open", {"path": path})
        _, headers, _ = self.get(opened["url"])
        self.assertEqual(headers["Content-Type"], "application/octet-stream")
        self.assertIn("attachment", headers["Content-Disposition"])

    def test_a_file_the_key_does_not_open_is_refused_at_the_door(self):
        # The folder was sealed with a DIFFERENT key than this boot's — the
        # same answer a wrong key gets at any door of the Vault. The door is
        # the OPEN now: it reads the clear once to answer the KIND, so a file
        # the key does not open is refused BEFORE any link exists — no overlay
        # ever opens on an error.
        path = self.seal("photo.png", b"bytes", key=b"o" * 32)
        status, answer = self.post("/api/strongbox/open", {"path": path})
        self.assertEqual(status, 500)
        self.assertEqual(answer["error"], i18n.tr("strongbox.unreadable"))

    def test_an_unknown_token_answers_not_found(self):
        status, _, _ = self.get("/api/strongbox/download?token=never-existed")
        self.assertEqual(status, 404)

    def test_a_token_outside_its_ttl_answers_not_found(self):
        path = self.seal("photo.png", b"bytes")
        _, opened = self.post("/api/strongbox/open", {"path": path})
        later = strongbox_links.time.monotonic() + strongbox_links.TTL + 1
        with mock.patch.object(strongbox_links.time, "monotonic", return_value=later):
            status, _, _ = self.get(opened["url"])
        self.assertEqual(status, 404)


class TheAskDoor(ServerCase):
    """`POST /api/ask` — the box's door, and the words it reads back.

    The box has TWO SHAPES (the chat and the balloon), and they ask the same thing
    and read the same thing: this route is that one thing, and both walk it.
    """






    def test_a_sentence_outside_the_catalogue_is_refused_by_name(self):
        status, answer = self.post("/api/ask", {"text": "banana"})
        self.assertEqual(status, 200)
        self.assertEqual(answer["kind"], "refused")
        self.assertIsNone(answer["proposal"])  # nothing was proposed, nothing written
        self.assertIn("banana", answer["text"])



    def test_it_refuses_an_empty_sentence(self):
        self.assertEqual(self.post("/api/ask", {})[0], 400)
        self.assertEqual(self.post("/api/ask", {"text": "   "})[0], 400)

    def test_it_is_a_write_like_the_others_and_obeys_the_same_guards(self):
        self.assertEqual(
            self.post("/api/ask", {"text": "lista as tarefas"},
                      headers={"Origin": "http://evil.example"})[0],
            403,
        )


    def test_a_refusal_hints_the_assist_with_no_key(self):
        # "banana" refuses, e com nada para abrir a credencial o hint é a única
        # coisa que muda: o Jev lê TODA frase, então uma chave pode mudar a
        # resposta deste pedido.
        status, answer = self.post("/api/ask", {"text": "banana"})
        self.assertEqual(status, 200)
        self.assertTrue(answer["assist"])

    def test_any_refusal_hints_the_assist_with_no_key(self):
        # Não há mais gatilho: uma recusa que NÃO é de ação/tabela ausente
        # também passa pelo Jev agora, então ela também dá o hint.
        status, answer = self.post("/api/ask", {"text": "cria e lista uma tarefa"})
        self.assertEqual(status, 200)
        self.assertEqual(answer["kind"], "refused")
        self.assertTrue(answer["assist"])

    def test_an_answer_never_hints_the_assist(self):
        status, answer = self.post("/api/ask", {"text": "cria um papel auditor"})
        self.assertEqual(status, 200)
        self.assertFalse(answer["assist"])

    def test_the_switch_off_never_hints_the_assist(self):
        settings.save({**settings.load(), assist.SWITCH: False})
        status, answer = self.post("/api/ask", {"text": "banana"})
        self.assertEqual(status, 200)
        self.assertFalse(answer["assist"])


class TheAssistThroughAsk(ServerCase):
    """`POST /api/ask` with a `main_key` — the REAL path reaching Jev for real
    (TASK-180, /3), proven with a FAKE Jev client and never a real one.
    """

    MAIN_KEY = "uma-frase-bem-longa-de-exemplo-mesmo"

    def sealed(self, value: str = "a-chave-de-exemplo-do-jev") -> dict:
        return secrets.seal("jev", jev.SERVICE, value, self.MAIN_KEY)

    def fake(self, action: str, table: str, confidence: float):
        def post(url, body, headers, timeout):
            return json.dumps({
                "answers": {
                    "action": {"type": "choice", "choice": action,
                               "probabilities": {}, "confidence": confidence},
                    "table": {"type": "choice", "choice": table,
                              "probabilities": {}, "confidence": confidence},
                },
            }).encode("utf-8")
        return post







class TheAssistKnobs(ServerCase):
    """`POST /api/assist` — the Control Panel's write into the switch
    (TASK-180, /3), and `/api/state`'s read of it."""

    def test_the_state_carries_the_switch_and_no_mode(self):
        status, _, body = self.get("/api/state")
        payload = json.loads(body)
        self.assertEqual(status, 200)
        self.assertTrue(payload["assist"])
        self.assertNotIn("assist_mode", payload)

    def test_it_turns_the_switch_off_and_back_on(self):
        status, answer = self.post("/api/assist", {"enabled": False})
        self.assertEqual(status, 200)
        self.assertFalse(answer["enabled"])
        self.assertFalse(assist.enabled())
        status, answer = self.post("/api/assist", {"enabled": True})
        self.assertEqual(status, 200)
        self.assertTrue(answer["enabled"])
        self.assertTrue(assist.enabled())

    def test_it_leaves_a_line_and_a_version_like_any_other_setting(self):
        self.post("/api/assist", {"enabled": False})
        lines = store.load("audit")
        self.assertTrue(lines)
        self.assertEqual(lines[-1]["table"], permissions.SETTING)
        self.assertEqual(lines[-1]["via"], audit.WEBAPP)







class TheEntrance(ServerCase):
    """The Forms door: the credential, the session, and the refusal ().

    The base case builds a folder carrying the engine's row and nobody else —
    the folder that asks nothing — and this class is the folder that DOES ask.
    Between the two there is one row with a credential, and it is the whole
    difference between an API that answers and an API that refuses.
    """

    CREDENTIAL = "uma-frase-bem-longa"
    NAME = "Fulano Exemplo"

    def setUp(self):
        super().setUp()
        actors.create_admin(self.NAME, self.CREDENTIAL)

    def open_session(self) -> str:
        """The `Cookie` header a proved credential earns — the token alone, the
        way a browser sends it back."""
        status, headers, answer = self.post_full(
            "/api/session", {"name": self.NAME, "credential": self.CREDENTIAL}
        )
        self.assertEqual(status, 200)
        self.assertEqual(answer["actor"]["name"], self.NAME)
        return headers["Set-Cookie"].split(";")[0]

    def cookie(self, value: str) -> dict:
        return {"Cookie": value}

    # -- the door itself, and it is public ---------------------------------

    def test_the_door_says_that_it_asks_and_that_nobody_is_in(self):
        _, _, body = self.get("/api/session")
        answer = json.loads(body)
        self.assertIs(answer["auth"], True)
        self.assertIsNone(answer["actor"])
        self.assertEqual(answer["lang"], "pt_BR")

    def test_the_door_carries_no_table_and_no_count(self):
        # It is the ONE public answer of the API, and a page that described the
        # folder to whoever can reach the port would be the folder read by
        # whoever can reach the port. `version` is not a description of the
        # folder — it is the same word `at-cli --version` prints — and it is
        # what lets a second `at-cli webapp` landing on this port ask this
        # very route which release is already up.
        _, _, body = self.get("/api/session")
        answer = json.loads(body)
        self.assertEqual(
            sorted(set(answer)
                   - {"auth", "first", "folder", "actor", "lang", "labels",
                      "version"}), [])

    def test_the_words_of_the_entrance_arrive_in_both_languages(self):
        # The first screen AT ever shows speaks the active language, and it
        # learns the words HERE — there is no session to read `/api/state` with.
        # Both languages travel, the way they do in the state: switching the
        # language on screen costs no request, and the server keeps owning them.
        _, _, body = self.get("/api/session")
        labels = json.loads(body)["labels"]
        self.assertEqual(
            labels["session_name"],
            {code: i18n.text("webapp.session_name", code) for code in i18n.SUPPORTED},
        )
        self.assertEqual(labels["session_name"]["pt_BR"], "Nome")

    def test_the_entrance_payload_carries_what_the_page_reads(self):
        # The state's contract, one floor up: the page reads the door's answer by
        # NAME, so a name that drifts is invisible — the entrance comes out with
        # no word in it — and this is what makes the server owe every one.
        entry = webapp.entry_payload(self.server.sessions.open(actors.admins()[0]))
        self.assertEqual(sorted(interface_fields("Entry", "session.ts") - set(entry)), [])
        self.assertEqual(
            sorted(interface_fields("Actor", "session.ts") - set(entry["actor"])), []
        )

    # -- the credential, and the session it opens --------------------------

    def test_the_right_credential_opens_a_session(self):
        cookie = self.open_session()
        self.assertTrue(cookie.startswith("at_session="))

    def test_the_cookie_is_host_only_http_only_and_out_of_another_site(self):
        _, headers, _ = self.post_full(
            "/api/session", {"name": self.NAME, "credential": self.CREDENTIAL}
        )
        written = headers["Set-Cookie"]
        self.assertIn("HttpOnly", written)
        self.assertIn("SameSite=Strict", written)
        # No `Domain=`: that absence is the guard, and it is what stops a name
        # that resolves to this address (DNS rebinding) from carrying the cookie.
        self.assertNotIn("Domain", written)
        # And no `Secure`: the hosted path is plain HTTP on loopback, and a
        # `Secure` cookie would never come back — the flag belongs to the TLS of
        # , where the TLS exists.
        self.assertNotIn("Secure", written)

    def test_the_wrong_credential_does_not(self):
        status, headers, answer = self.post_full(
            "/api/session", {"name": self.NAME, "credential": "outra-frase-longa"}
        )
        self.assertEqual(status, 401)
        self.assertEqual(answer["error"], i18n.tr("webapp.session_refused"))
        self.assertIsNone(headers.get("Set-Cookie"))

    def test_a_name_nobody_wears_is_refused_in_the_same_words(self):
        # The answer says neither which of the two was wrong nor that the name
        # exists at all — and the miss spends the same derivation, so the clock
        # does not say it either.
        status, answer = self.post(
            "/api/session", {"name": "Ninguém", "credential": self.CREDENTIAL}
        )
        self.assertEqual(status, 401)
        self.assertEqual(answer["error"], i18n.tr("webapp.session_refused"))

    def test_a_body_that_is_not_a_pair_is_a_bad_request(self):
        self.assertEqual(self.post("/api/session", {"name": self.NAME})[0], 400)
        self.assertEqual(self.post("/api/session", {"credential": self.CREDENTIAL})[0], 400)

    def test_the_entrance_obeys_the_guards_of_every_other_write(self):
        status, _ = self.post(
            "/api/session",
            {"name": self.NAME, "credential": self.CREDENTIAL},
            headers={"Origin": "http://evil.example"},
        )
        self.assertEqual(status, 403)

    # -- the gate, which is what the session is FOR ------------------------

    def test_a_token_nobody_issued_is_no_session(self):
        status, _, body = self.get("/api/state", headers=self.cookie("at_session=forjado"))
        self.assertEqual(status, 401)
        self.assertEqual(json.loads(body)["error"], i18n.tr("webapp.session_needed"))

    def test_the_state_is_refused_without_a_session(self):
        self.assertEqual(self.status("/api/state"), 401)



    def test_with_the_session_the_page_reads(self):
        status, _, body = self.get("/api/state", headers=self.cookie(self.open_session()))
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["lang"], "pt_BR")


    def test_the_state_still_carries_the_words_of_the_entrance(self):
        # The entrance comes back when a session dies under a running page, and
        # it comes back over the labels `/api/state` left behind: a state that
        # dropped them would draw a SECOND entrance with no words in it.
        _, _, body = self.get("/api/state", headers=self.cookie(self.open_session()))
        labels = json.loads(body)["labels"]
        for key in webapp.SESSION_WORDS:
            with self.subTest(key=key):
                self.assertIn(key, labels)

    def test_the_page_and_the_look_are_served_to_whoever_has_not_entered(self):
        # The entrance has to be DRESSED before anybody is in, and it is dressed
        # by the same page and the same themes as everything else (§5).
        status, headers, _ = self.get("/")
        self.assertIn(status, (200, 500))
        self.assertEqual(headers["Content-Security-Policy"], webapp.CSP)
        self.assertEqual(self.status("/base.css"), 200)
        self.assertEqual(self.status("/theme.css?theme=at"), 200)

    def test_the_sessions_belong_to_the_server_and_not_to_the_process(self):
        # A session is a session of THIS server: another AT, in the same
        # process, does not answer for the token this one issued.
        cookie = self.open_session()
        other = webapp.make_server(0)
        port = other.server_address[1]
        thread = threading.Thread(
            target=other.serve_forever,
            kwargs={"poll_interval": POLL}, daemon=True,
        )
        thread.start()
        try:
            request = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/state", headers=self.cookie(cookie)
            )
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(request)
            self.assertEqual(caught.exception.code, 401)
            caught.exception.close()
        finally:
            other.shutdown()
            other.server_close()
            thread.join(timeout=5)


class TheBasicTransport(ServerCase):
    """Basic: the same credential of Forms, by the other transport ().

    The permission lives in `settings.json` and never a secret does (§3,
    Configurações gerais): while it is off the header is refused, and turned on,
    the credential that opens the entrance opens this door.
    """

    NAME = "Fulano Exemplo"
    CREDENTIAL = "uma-frase-bem-longa"

    def setUp(self):
        super().setUp()
        actors.create_admin(self.NAME, self.CREDENTIAL)

    def allow(self) -> None:
        """The folder's permission, written the way a person would write it."""
        settings.save({**settings.load(), webapp.BASIC_KEY: True})

    def header(self, name: str | None = None,
               credential: str | None = None) -> dict:
        pair = f"{name or self.NAME}:{credential or self.CREDENTIAL}"
        return {"Authorization": "Basic " + base64.b64encode(pair.encode()).decode()}

    def test_while_the_permission_is_off_the_header_is_refused(self):
        self.assertFalse(webapp.basic_allowed())
        self.assertEqual(self.status("/api/state", headers=self.header()), 401)

    def test_turned_on_the_same_credential_opens_the_api(self):
        self.allow()
        status, _, body = self.get("/api/state", headers=self.header())
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["lang"], "pt_BR")

    def test_the_wrong_credential_is_refused_in_the_same_words(self):
        self.allow()
        status, _, body = self.get(
            "/api/state", headers=self.header(credential="outra-coisa")
        )
        self.assertEqual(status, 401)
        self.assertEqual(json.loads(body)["error"], i18n.tr("webapp.session_needed"))

    def test_a_header_that_is_not_a_pair_is_a_refusal_and_not_a_crash(self):
        # A stranger may send anything in a header: what travels is base64 of
        # nothing, or a payload with no colon, and neither is a request thread
        # taken down.
        self.allow()
        for value in ("Basic !!!", "Basic", "Basic " +
                      base64.b64encode(b"sem dois pontos").decode()):
            with self.subTest(value=value):
                self.assertEqual(
                    self.status("/api/state", headers={"Authorization": value}), 401
                )

    def test_the_refusal_challenges_who_tried_and_only_who_tried(self):
        self.allow()
        # An attempt is owed the challenge the browser understands — it is what
        # makes a `curl -u` and a browser arrive at the same place.
        _, headers, _ = self.get("/api/state", headers=self.header(credential="errada"))
        self.assertEqual(headers["WWW-Authenticate"], f'Basic realm="{webapp.REALM}"')
        # The page sends none, and is owed none: a challenge travelling with its
        # own 401 would pop the browser's dialog over the entrance AT drew.
        _, headers, _ = self.get("/api/state")
        self.assertIsNone(headers.get("WWW-Authenticate"))

    def test_a_folder_that_does_not_take_basic_challenges_nobody(self):
        # Nothing is offered while the permission is off, so nothing is
        # challenged: the header would be announcing a door that is shut.
        status, headers, _ = self.get("/api/state", headers=self.header())
        self.assertEqual(status, 401)
        self.assertIsNone(headers.get("WWW-Authenticate"))

    def test_the_entrance_names_the_actor_the_header_proved(self):
        self.allow()
        _, _, body = self.get("/api/session", headers=self.header())
        self.assertEqual(json.loads(body)["actor"]["name"], self.NAME)



class TheMachineTransport(ServerCase):
    """Bearer: the machine's token alone, and the agent's own door ().

    The token is the credential the `agent` row carries hashed — a machine
    communicates with a token, and it says what it is in a header of its own
    mind, not in the credential.
    """

    TOKEN = "um-token-de-maquina"
    AGENT = "robô"

    def setUp(self):
        super().setUp()
        actors.create_admin("Fulano Exemplo", "uma-frase-bem-longa")
        role = actors.role_for_admin()
        self.agent = tables.create(
            "actor",
            {
                "name": self.AGENT,
                "type": "agent",
                "role": str(store.number_of(role)),
                "credential": self.TOKEN,
            },
        )

    def bearer(self, token: str | None = None) -> dict:
        return {"Authorization": "Bearer " + (token or self.TOKEN)}

    def test_the_token_opens_the_api(self):
        status, _, body = self.get("/api/state", headers=self.bearer())
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["lang"], "pt_BR")

    def test_the_wrong_token_does_not(self):
        status, _, body = self.get("/api/state", headers=self.bearer("outro-token"))
        self.assertEqual(status, 401)
        self.assertEqual(json.loads(body)["error"], i18n.tr("webapp.session_needed"))

    def test_it_does_not_need_the_basic_permission(self):
        # Basic and the machine credential are two ways in, not one: the switch
        # governs the person's header, and the machine's door is its own.
        self.assertFalse(webapp.basic_allowed())
        self.assertEqual(self.status("/api/state", headers=self.bearer()), 200)

    def test_a_person_does_not_enter_by_the_machines_door(self):
        status, _, _ = self.get(
            "/api/state", headers=self.bearer("uma-frase-bem-longa")
        )
        self.assertEqual(status, 401)

    def test_the_machine_does_not_enter_by_forms(self):
        status, answer = self.post(
            "/api/session", {"name": self.AGENT, "credential": self.TOKEN}
        )
        self.assertEqual(status, 401)
        self.assertEqual(answer["error"], i18n.tr("webapp.session_refused"))

    def test_the_machine_does_not_enter_by_basic_either(self):
        # The Basic door is the person's — it proves by `actors.authenticate`,
        # which reads `people()` — and the machine's token is not a name's
        # credential, permission or no permission.
        settings.save({**settings.load(), webapp.BASIC_KEY: True})
        pair = f"{self.AGENT}:{self.TOKEN}".encode()
        status, _, _ = self.get(
            "/api/state",
            headers={"Authorization": "Basic " + base64.b64encode(pair).decode()},
        )
        self.assertEqual(status, 401)

    def test_the_entrance_names_the_machine(self):
        _, _, body = self.get("/api/session", headers=self.bearer())
        self.assertEqual(json.loads(body)["actor"]["name"], self.AGENT)






class TheCeiling(ServerCase):
    """The role the actor's row points at — the strict ceiling ().

    The session says WHO is in; the role says HOW FAR they reach. Every route of
    the API demands one permission of the catalogue, and the actor a request
    proved is refused (403) when its role does not carry it. What the base case
    builds is the folder that asks nobody; this one builds a folder with an
    administrator and a second person wearing a role of the test's own — and the
    machine, which is capped by the same door.
    """

    ADMIN = "Fulano Exemplo"
    ADMIN_CREDENTIAL = "uma-frase-bem-longa"
    NAME = "Leitor"
    CREDENTIAL = "outra-frase-bem-longa"

    # Every route of the API, which is what "every route" means: the reads of
    # `_get_api` and the writes of `do_POST`, minus the entrance, which is the
    # one that has to answer before anybody is in.
    READS = ("/api/state", "/api/projects", "/api/orphans", "/api/project/1",
             "/api/tree", "/api/events", "/api/file?path=nota.md",
             "/api/file/bytes?path=nota.md", "/api/search?q=nota",
             "/api/table/task", "/api/reminders", "/api/strongbox",
             "/api/strongbox/download?token=x")
    WRITES = (
        ("/api/file", {"path": "nota.md", "text": "x", "base": ""}),
        ("/api/file/create", {"path": "nova.md", "dir": False}),
        ("/api/file/rename", {"path": "nota.md", "to": "nova.md"}),
        ("/api/file/delete", {"path": "nota.md"}),
        ("/api/ask", {"text": "cria um papel auditor"}),
        ("/api/table/task", {"action": "create", "set": {"text": "x"}}),
        ("/api/table/task", {"action": "edit", "id": 1, "set": {"text": "x"}}),
        ("/api/offline/sync", {"entries": [
            {"action": "edit", "id": 1, "values": {"text": "x"},
             "edited_at": "2030-01-01T00:00:00.000Z"},
        ]}),
        ("/api/convert", {"path": "nota.md", "to": "pdf"}),
        ("/api/strongbox/open", {"path": "nao-existe.enc"}),
        ("/api/reminders/close", {"id": 1, "instance": "2026-01-01 09:00"}),
    )

    def setUp(self):
        super().setUp()
        actors.create_admin(self.ADMIN, self.ADMIN_CREDENTIAL)

    def person(self, carried: str, name: str | None = None) -> dict:
        """A person wearing a role that carries exactly `carried`."""
        role = tables.create(
            "role",
            {"name": f"papel-{len(store.load('role'))}", "permissions": carried},
        )
        return tables.create(
            "actor",
            {
                "name": name or self.NAME,
                "type": "person",
                "role": str(store.number_of(role)),
                "credential": self.CREDENTIAL,
            },
        )

    def cookie(self, name: str | None = None, credential: str | None = None) -> dict:
        status, headers, _ = self.post_full(
            "/api/session",
            {"name": name or self.NAME, "credential": credential or self.CREDENTIAL},
        )
        self.assertEqual(status, 200)
        return {"Cookie": headers["Set-Cookie"].split(";")[0]}

    # -- exactly what the role carries -------------------------------------





    def test_an_actor_pointing_at_no_role_reaches_nothing(self):
        # The rule fails CLOSED: no role is a ceiling of nothing and never of
        # everything — which is also the `engine`'s row, born pointing at none.
        tables.create(
            "actor",
            {"name": "sem papel", "type": "person", "credential": self.CREDENTIAL},
        )
        status, _, _ = self.get("/api/state", headers=self.cookie("sem papel"))
        self.assertEqual(status, 403)






class TheContextMenuActions(ServerCase):
    """TASK-120, : what a context menu may show, and never invents (§4, ).

    `_table_actions` asks the SAME ceiling `_may` would refuse a write with —
    `actors.may`, over the permission `permissions.needed` composes — but reads
    it instead of gating a route: a menu that shows nothing is not a request
    that failed. Row-independent, and it is the system's own shape and not a
    shortcut: the role's ceiling is over the TABLE, so every record of one
    table answers alike, and this asks it once per payload and not once per
    row.
    """

    ADMIN = "Fulano Exemplo"
    ADMIN_CREDENTIAL = "uma-frase-bem-longa"
    NAME = "Leitor"
    CREDENTIAL = "outra-frase-bem-longa"

    def setUp(self):
        super().setUp()
        actors.create_admin(self.ADMIN, self.ADMIN_CREDENTIAL)

    def person(self, carried: str, name: str | None = None) -> dict:
        role = tables.create(
            "role",
            {"name": f"papel-{len(store.load('role'))}", "permissions": carried},
        )
        return tables.create(
            "actor",
            {
                "name": name or self.NAME, "type": "person",
                "role": str(store.number_of(role)),
                "credential": self.CREDENTIAL,
            },
        )

    def cookie(self, name: str | None = None) -> dict:
        status, headers, _ = self.post_full(
            "/api/session", {"name": name or self.NAME, "credential": self.CREDENTIAL},
        )
        self.assertEqual(status, 200)
        return {"Cookie": headers["Set-Cookie"].split(";")[0]}







    def test_cancel_never_shows_on_a_table_with_no_lifecycle_even_when_carried(self):
        # `actor` declares no `lifecycle` at all — the permission is legal in
        # the catalogue (the engine's six are a permission each by default),
        # but the engine has no closing to perform. The structural question
        # comes BEFORE the ceiling, so a role carrying `actor:cancel` still
        # does not see it — the door the server would refuse never opens.
        self.person("actor:list,actor:cancel,actor:edit")
        _, _, body = self.get("/api/table/actor", headers=self.cookie())
        self.assertEqual(json.loads(body)["actions"], ["edit"])

    def test_delete_never_shows_on_a_table_the_declaration_marks_not_deletable(self):
        # `audit` declares `deletable: false` — the same structural refusal,
        # read off `tables.deletable` the way `cancel`'s reads `lifecycle`.
        self.person("audit:read")
        _, _, body = self.get("/api/table/audit", headers=self.cookie())
        self.assertEqual(json.loads(body)["actions"], [])







class TheRbacScreens(ServerCase):
    """The two routes the screens  lands are made of: the closed list the
    role screen draws, and the door that MINTS and revokes a machine credential.

    The screens themselves are the page's; what the server owes them is here —
    the catalogue, the two facts a record has to carry (`unknown` and
    `has_credential`), and the demand each route is refused without.
    """

    ADMIN = "Fulano Exemplo"
    ADMIN_CREDENTIAL = "uma-frase-bem-longa"
    NAME = "Leitor"
    CREDENTIAL = "outra-frase-bem-longa"

    def setUp(self):
        super().setUp()
        actors.create_admin(self.ADMIN, self.ADMIN_CREDENTIAL)

    def person(self, carried: str, name: str | None = None) -> dict:
        role = tables.create(
            "role",
            {"name": f"papel-{len(store.load('role'))}", "permissions": carried},
        )
        return tables.create(
            "actor",
            {"name": name or self.NAME, "type": "person",
             "role": str(store.number_of(role)), "credential": self.CREDENTIAL},
        )

    def cookie(self, name: str | None = None, credential: str | None = None) -> dict:
        """The `Cookie` of whoever is named — the ADMIN's by default, and the
        second person's by `self.cookie(self.NAME, self.CREDENTIAL)`."""
        status, headers, _ = self.post_full(
            "/api/session",
            {"name": name or self.ADMIN, "credential": credential or self.ADMIN_CREDENTIAL},
        )
        self.assertEqual(status, 200)
        return {"Cookie": headers["Set-Cookie"].split(";")[0]}

    def role_number(self) -> int:
        return store.number_of(actors.admin_role())

    # -- the closed list ----------------------------------------------------

    def test_it_hands_over_the_whole_closed_list(self):
        _, _, body = self.get("/api/catalogue", headers=self.cookie())
        entries = json.loads(body)["permissions"]
        self.assertEqual([entry["key"] for entry in entries], permissions.all_permissions())





    # -- what a record has to be TOLD ---------------------------------------


    def test_a_role_that_names_only_what_exists_says_nothing(self):
        _, _, body = self.get("/api/table/role", headers=self.cookie())
        record = next(one for one in json.loads(body)["records"]
                      if one["id"] == store.number_of(actors.admin_role()))
        self.assertEqual(record["unknown"], [])

    def test_an_actor_record_says_whether_it_holds_a_credential(self):
        # The credential never travels as a value (`_stored`), so the boolean is
        # the whole of what the screen that mints and revokes can read.
        engine = tables.create("actor", {"name": self.NAME, "type": "agent"})
        _, _, body = self.get("/api/table/actor", headers=self.cookie())
        records = {one["id"]: one for one in json.loads(body)["records"]}
        self.assertTrue(records[store.number_of(actors.admins()[0])]["has_credential"])
        self.assertFalse(records[engine["id"]]["has_credential"])

    # -- the machine credential ---------------------------------------------

    def mint(self, cookie: dict, **body: object) -> tuple[int, dict]:
        return self.post("/api/agent", {"action": "mint", **body}, headers=cookie)

    def test_the_mint_draws_the_token_and_hands_it_over_once(self):
        status, answer = self.mint(self.cookie(), name="robô", role=self.role_number())
        self.assertEqual(status, 200)
        token = answer["token"]
        self.assertTrue(token)
        # The row keeps the derivation and never the token — the answer carries it
        # and no later read does.
        self.assertNotIn(token, json.dumps(answer["record"]))
        row = tables.rows("actor")[-1]
        self.assertNotIn(token, row["credential"])
        self.assertEqual(row["type"], "agent")

    def test_the_minted_token_opens_the_api_by_bearer(self):
        _, answer = self.mint(self.cookie(), name="robô", role=self.role_number())
        token = answer["token"]
        self.assertEqual(
            self.status("/api/state", headers={"Authorization": "Bearer " + token}), 200
        )
        self.assertEqual(
            self.status("/api/state", headers={"Authorization": "Bearer outra-coisa"}), 401
        )

    def test_the_mint_demands_the_create_of_the_actor(self):
        self.person("actor:list,actor:edit")
        status, answer = self.mint(
            self.cookie(self.NAME, self.CREDENTIAL), name="robô", role=self.role_number()
        )
        self.assertEqual(status, 403)
        self.assertEqual(
            answer["error"],
            i18n.tr("permission.denied", permission=permissions.label("actor:create")),
        )
        self.assertEqual(actors.agents(), [])

    def test_a_role_nobody_wears_is_refused_by_name(self):
        status, answer = self.mint(self.cookie(), name="robô", role=99)
        self.assertEqual(status, 400)
        self.assertEqual(answer["error"], i18n.tr("machine.error.role_unknown", role=99))
        self.assertEqual(actors.agents(), [])

    def test_a_new_token_replaces_the_one_that_was(self):
        _, first = self.mint(self.cookie(), name="robô", role=self.role_number())
        row = actors.agents()[0]
        status, second = self.mint(self.cookie(), id=row["id"])
        self.assertEqual(status, 200)
        self.assertNotEqual(first["token"], second["token"])
        self.assertEqual(
            self.status("/api/state", headers={"Authorization": "Bearer " + first["token"]}),
            401,
        )
        self.assertEqual(
            self.status("/api/state", headers={"Authorization": "Bearer " + second["token"]}),
            200,
        )
        self.assertEqual(len(actors.agents()), 1)

    def test_revoking_closes_the_door_and_leaves_the_row(self):
        _, answer = self.mint(self.cookie(), name="robô", role=self.role_number())
        row = actors.agents()[0]
        status, _ = self.post("/api/agent", {"action": "revoke", "id": row["id"]},
                              headers=self.cookie())
        self.assertEqual(status, 200)
        self.assertEqual(
            self.status("/api/state", headers={"Authorization": "Bearer " + answer["token"]}),
            401,
        )
        self.assertEqual(len(actors.agents()), 1)
        self.assertEqual(actors.agent_row(row["id"])["credential"], "")

    def test_the_revoke_demands_the_edit_of_the_actor(self):
        self.mint(self.cookie(), name="robô", role=self.role_number())
        row = actors.agents()[0]
        self.person("actor:list")
        status, answer = self.post(
            "/api/agent", {"action": "revoke", "id": row["id"]},
            headers=self.cookie(self.NAME, self.CREDENTIAL),
        )
        self.assertEqual(status, 403)
        self.assertEqual(
            answer["error"],
            i18n.tr("permission.denied", permission=permissions.label("actor:edit")),
        )
        self.assertTrue(actors.agent_row(row["id"])["credential"])

    def test_a_person_is_not_a_machine(self):
        person = actors.admins()[0]
        status, answer = self.post("/api/agent", {"action": "revoke", "id": person["id"]},
                                   headers=self.cookie())
        self.assertEqual(status, 400)
        self.assertEqual(
            answer["error"],
            i18n.tr("machine.error.not_agent", id=person["id"]),
        )
        self.assertIsNotNone(actors.authenticate(self.ADMIN, self.ADMIN_CREDENTIAL))

    def test_an_unknown_action_is_a_bad_request(self):
        self.assertEqual(
            self.post("/api/agent", {"action": "fly"}, headers=self.cookie())[0], 400
        )

    def test_the_machine_door_obeys_the_guards_of_every_other_write(self):
        status, _ = self.post(
            "/api/agent",
            {"action": "mint", "name": "robô", "role": self.role_number()},
            headers={**self.cookie(), "Origin": "http://evil.example"},
        )
        self.assertEqual(status, 403)
        self.assertEqual(actors.agents(), [])


class TheAskCeiling(ServerCase):
    """`POST /api/ask` under a role — the interpreter's door carries the ceiling.

    §5: "o que ela pode propor é o que ela já pode fazer". The route demands
    `nlu:ask`, and the PROPOSAL demands the permission the action on the table
    is; the door is the same one the balloon, the chat and `at-cli ask` read, so
    the refusal lands on every surface at once (`at.ui.ask`).
    """

    ADMIN = "Fulano Exemplo"
    ADMIN_CREDENTIAL = "uma-frase-bem-longa"
    NAME = "Leitor"
    CREDENTIAL = "outra-frase-bem-longa"

    def setUp(self):
        super().setUp()
        actors.create_admin(self.ADMIN, self.ADMIN_CREDENTIAL)

    def person(self, carried: str) -> dict:
        role = tables.create(
            "role",
            {"name": f"papel-{len(store.load('role'))}", "permissions": carried},
        )
        return tables.create(
            "actor",
            {"name": self.NAME, "type": "person",
             "role": str(store.number_of(role)), "credential": self.CREDENTIAL},
        )

    def cookie(self, name: str | None = None, credential: str | None = None) -> dict:
        status, headers, _ = self.post_full(
            "/api/session",
            {"name": name or self.NAME, "credential": credential or self.CREDENTIAL},
        )
        self.assertEqual(status, 200)
        return {"Cookie": headers["Set-Cookie"].split(";")[0]}




    def test_the_administrator_is_not_capped(self):
        cookie = self.cookie(self.ADMIN, self.ADMIN_CREDENTIAL)
        status, answer = self.post(
            "/api/ask", {"text": "cria um papel auditor"}, headers=cookie
        )
        self.assertEqual(status, 200)
        self.assertEqual(answer["kind"], "answer")






class TheFolderWithNobodyToAsk(ServerCase):
    """The folder with no credential to prove asks nothing — and answers.

    It is §3's own sentence — "sem nenhuma forma de autenticação configurada, o
    AT escuta apenas 127.0.0.1" — and it is the state every other test in this
    file runs in. What it is NOT is an entrance: a door drawn there would be one
    nobody could open, and the page tells the two apart by `auth`.
    """

    def test_it_says_it_asks_nobody(self):
        _, _, body = self.get("/api/session")
        answer = json.loads(body)
        self.assertIs(answer["auth"], False)
        self.assertIsNone(answer["actor"])



class TheDevServer(ServerCase):
    """The server a run from the source tree builds: it asks nobody in.

    It is the SAME harness every other class here uses, with the one difference
    that matters — `asks=False`, which is what `run` hands it when the artifact
    IS the checkout (`paths.source`). Everything else about the folder is
    untouched, and that is the point: the admin is still there, the tables are
    still the tables, and nobody has to prove who they are to read them.

    What it is NOT is an open door: the folder has no entrance to open. That is
    what the API answers, and what the page reads to draw the shell instead of
    the form.
    """

    server_args = {"asks": False}

    def setUp(self):
        super().setUp()
        actors.create_admin("Fulano Exemplo", "uma-frase-bem-longa")

    def test_the_entrance_says_it_draws_none(self):
        _, _, body = self.get("/api/session")
        answer = json.loads(body)
        self.assertIs(answer["auth"], False)
        self.assertIsNone(answer["actor"])




class TheLocalGate(ServerCase):
    """The LOCAL MODE's own portão (TASK-169, /3): the one-time token,
    and the cookie it earns.

    `asks=False` here is NOT the dev server's own loophole (`TheDevServer`) —
    it is the mode's decision that Forms is off (`at.ui.webapp.local`). What
    this class proves is the guard ABOVE that: `local_token` closes the whole
    server, page and API alike, to anybody who never showed the token.
    """

    server_args = {"asks": False, "local_token": "s3cr3t-token"}

    def test_a_request_with_neither_token_nor_cookie_is_refused(self):
        status, _, body = self.get("/")
        self.assertEqual(status, 403)
        self.assertIn(i18n.tr("webapp.local_denied"), body.decode("utf-8"))

    def test_the_api_is_refused_the_same_way(self):
        self.assertEqual(self.status("/api/state"), 403)

    def test_a_wrong_token_is_refused(self):
        self.assertEqual(self.status("/?k=not-it"), 403)

    def test_the_right_token_opens_the_door_and_hands_back_a_cookie(self):
        status, headers, _ = self.get("/?k=s3cr3t-token")
        self.assertEqual(status, 200)
        self.assertIn("at_local=s3cr3t-token", headers.get("Set-Cookie", ""))

    def test_the_cookie_alone_opens_every_following_request(self):
        self.assertEqual(
            self.status("/api/state", headers={"Cookie": "at_local=s3cr3t-token"}),
            200,
        )



class TheArtifact(unittest.TestCase):
    """The switch between the checkout and the bundle — `paths.source`.

    It is a property of the ARTIFACT and not of a flag (`paths.source` says
    why), so the test moves the artifact and not a switch.
    """

    def test_the_checkout_is_the_source_and_the_bundle_is_not(self):
        self.assertTrue(paths.source())
        with bundle():
            self.assertFalse(paths.source())


class TheExposure(unittest.TestCase):
    """`at-cli webapp` in a folder with nobody to enter it.

    "Sem ator nenhum o AT não expõe" (§3): the engine's row does not count — it
    does not enter, the person does (`actors.can_expose`) — and the refusal is
    about an ENTRANCE, so it is asked of a run that has one: the bundle, which is
    what `bundle()` makes this process for the length of a test.

    **E a regra é sobre o ENDEREÇO, e não sobre subir** (TASK-176, /3):
    a primeira subida é uma página, então o processo sobe — mas só no laço. Um
    `--host` que não o laço é a recusa, e um proxy na frente é a mesma exposição
    por outra porta. Sem proxy, o endereço é o que a pasta guarda (`chosen_host`).
    """

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.root = Path(self.scratch.name)
        self.env = mock.patch.dict(
            os.environ,
            {"AT_ROOT": str(self.root), "AT_LANG": "pt_BR"},
        )
        self.env.start()
        i18n.reset()
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()

    def tearDown(self):
        self.env.stop()
        i18n.reset()
        self.scratch.cleanup()

    def test_a_folder_with_no_person_does_not_expose_off_the_loop(self):
        output = io.StringIO()
        with bundle(), mock.patch(
            "at.ui.webapp.launch.chosen_host", return_value="0.0.0.0"
        ), redirect_stdout(output):
            code = webapp.run(0)
        self.assertEqual(code, 1)
        self.assertIn(i18n.tr("webapp.no_admin"), output.getvalue())

    def test_the_port_is_the_folders_own_and_stays_the_same(self):
        # An environment in front of AT (a proxy) needs the same port on every
        # start: `webapp_port` says it once; junk answers the default.
        self.assertEqual(webapp.chosen_port(), webapp.DEFAULT_PORT)
        for junk in (0, 70000, True, "x", -1):
            settings.put(webapp.PORT_KEY, junk)
            self.assertEqual(webapp.chosen_port(), webapp.DEFAULT_PORT)
        settings.put(webapp.PORT_KEY, 8765)
        self.assertEqual(webapp.chosen_port(), 8765)
        output = io.StringIO()
        with bundle(), mock.patch.object(
            webapp.Server, "serve_forever", side_effect=KeyboardInterrupt
        ), mock.patch("at.ui.webapp.launch.make_server", wraps=webapp.make_server) as made, \
                redirect_stdout(output):
            webapp.run()
        self.assertEqual(made.call_args.args[0], 8765)
        self.assertIn("http://127.0.0.1:8765", output.getvalue())



    def test_the_loop_is_read_as_an_address_and_not_as_a_string(self):
        # `localhost` é o laço por declaração; `127.0.0.7` e `::1` são o laço
        # pela régua dos endereços. E um NOME que não é nenhum dos dois não é o
        # laço: esta é a porta que não tem como saber quem mora atrás dele.
        for name in ("localhost", "127.0.0.1", "127.0.0.7", "::1"):
            with self.subTest(name=name):
                self.assertTrue(webapp.loopback(name))
        for name in ("0.0.0.0", "192.168.1.10", "at.local", "", "example.com"):
            with self.subTest(name=name):
                self.assertFalse(webapp.loopback(name))

    def test_a_run_from_the_source_does_not_refuse_and_says_why(self):
        # Running from the checkout there is no entrance to close, so the coin
        # of "no actor yet" — the one thing an install does not have on its
        # first minute — does not stand between the person and the page. What
        # the command owes them is the sentence saying so.
        output = io.StringIO()
        # `serve_forever` is what a run never leaves; Ctrl-C is how it ends, and
        # raising it here is the same ending without a port held for the test.
        with mock.patch.object(webapp.Server, "serve_forever", side_effect=KeyboardInterrupt):
            with redirect_stdout(output):
                code = webapp.run(0, )
        self.assertEqual(code, 0)
        self.assertIn(i18n.tr("webapp.source_open"), output.getvalue())

    def test_the_person_makes_the_folder_expose_it(self):
        actors.create_admin("Fulano Exemplo", "uma-frase-bem-longa")
        self.assertTrue(actors.can_expose())


class ThePort(unittest.TestCase):
    """`at-cli webapp` when somebody else already answers on that port.

    It is the way the command fails in practice — the PoC on 12345, or a second
    AT — and what the person used to get was a bare `OSError: Address already
    in use`, which names neither the port nor a way out.
    """

    def setUp(self):
        # The port is answered only in a folder that has somebody to enter it:
        # the exposure refusal comes BEFORE the server is built, so a folder
        # without an administrator would answer with that and never reach the
        # port this test is about.
        self.scratch = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(
            os.environ,
            {"AT_ROOT": self.scratch.name, "AT_LANG": "pt_BR"},
        )
        self.env.start()
        i18n.reset()
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()
        actors.create_admin("Fulano Exemplo", "uma-frase-bem-longa")

    def tearDown(self):
        self.env.stop()
        i18n.reset()
        self.scratch.cleanup()

    def test_a_taken_port_is_named_instead_of_dying_raw(self):
        holder = socket.socket()
        holder.bind((webapp.HOST, 0))
        holder.listen(1)
        port = holder.getsockname()[1]
        try:
            output = io.StringIO()
            with redirect_stdout(output):
                code = webapp.run(port, )
        finally:
            holder.close()
        self.assertEqual(code, 1)
        self.assertIn(i18n.tr("webapp.port_taken", port=port), output.getvalue())

    def test_a_port_answering_at_the_same_version_names_nothing_to_do(self):
        with _answering(webapp.__version__) as port:
            output = io.StringIO()
            with redirect_stdout(output):
                code = webapp.run(port, )
        self.assertEqual(code, 1)
        self.assertIn(
            i18n.tr("webapp.instance_up", url=f"http://{webapp.HOST}:{port}",
                     version=webapp.__version__),
            output.getvalue(),
        )

    def test_a_port_answering_ahead_says_to_update_this_at_cli(self):
        with _answering("9.9.9") as port:
            output = io.StringIO()
            with redirect_stdout(output):
                code = webapp.run(port, )
        self.assertEqual(code, 1)
        self.assertIn(
            i18n.tr("webapp.instance_ahead", url=f"http://{webapp.HOST}:{port}",
                     theirs="9.9.9", mine=webapp.__version__),
            output.getvalue(),
        )



    def test_a_port_answering_something_that_is_not_at_falls_back(self):
        # A body that does not carry `version` is not this AT — the door
        # `/api/session` never answers without it — so the plain refusal is
        # what a stray server on the port gets.
        class NotAT(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                body = json.dumps({"ok": True}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = HTTPServer((webapp.HOST, 0), NotAT)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            output = io.StringIO()
            with redirect_stdout(output):
                code = webapp.run(port, )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
        self.assertEqual(code, 1)
        self.assertIn(i18n.tr("webapp.port_taken", port=port), output.getvalue())


@contextmanager
def _answering(version: str):
    """A bare HTTP server standing in for another AT, answering `/api/session`
    with a version of the caller's choosing — never this process's own, so
    the three orders `_report_taken` decides between can each be driven."""

    class Answering(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            body = json.dumps({"version": version}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer((webapp.HOST, 0), Answering)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield port
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


class TheAuditRoute(ServerCase):
    """The page's half of the log (§3, ).

    The page walks the SAME door the `cli` and the interpreter walk, so a write
    made here leaves the same kind of line — with `webapp` as its VIA and the
    session's actor as its WHO — and the route reads it through the ceiling the
    catalogue declares, `audit:read`.
    """

    ADMIN = "Fulano Exemplo"
    ADMIN_CREDENTIAL = "uma-frase-bem-longa"

    def setUp(self):
        super().setUp()
        self.admin = actors.create_admin(self.ADMIN, self.ADMIN_CREDENTIAL)

    def cookie(self, name: str | None = None, credential: str | None = None) -> dict:
        status, headers, _ = self.post_full(
            "/api/session",
            {"name": name or self.ADMIN,
             "credential": credential or self.ADMIN_CREDENTIAL},
        )
        self.assertEqual(status, 200)
        return {"Cookie": headers["Set-Cookie"].split(";")[0]}

    def lines(self) -> list[dict]:
        return store.load("audit")


    def test_the_administrator_reads_the_log(self):
        # The route reads the permission from the CATALOGUE and does not compose
        # `audit:list`, which the catalogue does not name: the table narrows
        # itself to `read`, and a composed name would fail CLOSED on the very
        # person the catalogue says reads it.
        self.assertEqual(self.status("/api/table/audit", headers=self.cookie()), 200)












class ThePushRoutes(ServerCase):
    """As duas rotas do Web Push: a chave pública do VAPID e a inscrição.

    O que o navegador precisa para se inscrever é a chave PÚBLICA — o par
    privado nunca sai da pasta —, e o que ele devolve depois é a inscrição, que
    o AT guarda para cifrar cada aviso contra ela.
    """

    CREDENTIAL = "uma-frase-bem-longa"
    NAME = "Fulano Exemplo"

    def setUp(self):
        super().setUp()
        actors.create_admin(self.NAME, self.CREDENTIAL)

    def session(self) -> dict:
        status, headers, _ = self.post_full(
            "/api/session", {"name": self.NAME, "credential": self.CREDENTIAL}
        )
        self.assertEqual(status, 200)
        return {"Cookie": headers["Set-Cookie"].split(";")[0]}

    def subscription(self) -> dict:
        # A rota só GUARDA a inscrição — quem valida a curva é o envio —, então
        # as duas chaves só precisam estar lá.
        return {"endpoint": "https://push.example/xyz",
                "keys": {"p256dh": "AAAA", "auth": "BBBB"}}






class TheFirstRun(ServerCase):
    """A primeira subida: a pasta sem administrador serve a PÁGINA que o cria.

    TASK-176, /3. O estado é o da pasta que nasceu agora — o `ServerCase`
    não cria admin nenhum de propósito —, e o que a página lê para desenhar o
    formulário é `first`, que é a mesma pergunta (`actors.admins()`) que
    `at-cli admin` recusa por (`admin.exists`). As palavras são as do bloco
    `admin` do catálogo: a tela e o terminal dizem as MESMAS strings.
    """

    NAME = "Fulano Exemplo"
    CREDENTIAL = "uma frase bem longa"

    def test_the_entry_says_the_folder_has_no_administrator(self):
        _, _, body = self.get("/api/session")
        answer = json.loads(body)
        self.assertIs(answer["first"], True)
        # Sem ator nenhum `auth` é falso — é o que `_asks` já dizia —, e `first`
        # é o que a página lê para saber que a tela é a que CRIA o primeiro.
        self.assertIs(answer["auth"], False)
        self.assertIsNone(answer["actor"])

    def test_the_entry_carries_the_words_the_word_of_the_cli_uses(self):
        _, _, body = self.get("/api/session")
        labels = json.loads(body)["labels"]
        self.assertEqual(
            labels["admin.name"]["pt_BR"], "Nome do administrador"
        )
        self.assertEqual(labels["admin.credential"]["pt_BR"], "Chave Principal")
        # O piso viaja JÁ ESCRITO, e o número é o do motor — a página não decide
        # a regra nem a repete; a frase é a mesma que a recusa do `at-cli admin`.
        self.assertIn(
            str(actors.MIN_CREDENTIAL), labels["admin.error.short"]["pt_BR"]
        )

    def test_it_creates_the_first_administrator_and_opens_the_session(self):
        status, headers, answer = self.post_full(
            "/api/first",
            {"name": self.NAME, "credential": self.CREDENTIAL,
             "again": self.CREDENTIAL},
        )
        self.assertEqual(status, 200)
        self.assertEqual(answer["actor"]["name"], self.NAME)
        self.assertEqual(len(actors.admins()), 1)
        # A sessão vem na MESMA resposta: quem acabou de digitar a Chave
        # Principal já provou quem é, e pedi-la de novo seria cobrar duas vezes.
        cookie = {"Cookie": headers["Set-Cookie"].split(";")[0]}
        self.assertEqual(self.status("/api/state", headers=cookie), 200)

    def test_the_same_string_proves_the_admin_and_unlocks_the_vault(self):
        # A promessa inteira do item, medida de ponta a ponta por esta porta: a
        # linha guarda o HASH da string, e é ela que abre o Cofre.
        self.post("/api/first",
                  {"name": self.NAME, "credential": self.CREDENTIAL,
                   "again": self.CREDENTIAL})
        row = actors.admins()[0]
        self.assertNotEqual(row.get("credential"), self.CREDENTIAL)
        self.assertTrue(actors.authenticate(self.NAME, self.CREDENTIAL))
        self.assertIsNotNone(vault.vault_key(self.CREDENTIAL))

    def test_the_key_below_the_floor_is_refused_in_the_engines_words(self):
        status, answer = self.post(
            "/api/first",
            {"name": self.NAME, "credential": "curta", "again": "curta"},
        )
        self.assertEqual(status, 400)
        self.assertEqual(answer["error"],
                         i18n.tr("admin.error.short", min=actors.MIN_CREDENTIAL))
        self.assertEqual(actors.admins(), [])

    def test_the_two_reads_that_are_not_the_same_are_refused(self):
        status, answer = self.post(
            "/api/first",
            {"name": self.NAME, "credential": self.CREDENTIAL,
             "again": self.CREDENTIAL + "x"},
        )
        self.assertEqual(status, 400)
        self.assertEqual(answer["error"], i18n.tr("admin.error.mismatch"))
        self.assertEqual(actors.admins(), [])

    def test_the_folder_that_already_has_one_is_refused_by_name(self):
        actors.create_admin("Fulano Exemplo", "uma-frase-bem-longa")
        status, answer = self.post(
            "/api/first",
            {"name": self.NAME, "credential": self.CREDENTIAL,
             "again": self.CREDENTIAL},
        )
        self.assertEqual(status, 403)
        self.assertEqual(answer["error"],
                         i18n.tr("admin.exists", name="Fulano Exemplo"))
        self.assertEqual(len(actors.admins()), 1)

    def test_once_it_exists_the_entry_stops_offering_the_first_run(self):
        actors.create_admin("Fulano Exemplo", "uma-frase-bem-longa")
        _, _, body = self.get("/api/session")
        self.assertIs(json.loads(body)["first"], False)

    def test_a_request_that_did_not_come_over_the_loop_is_refused(self):
        # §3: sem ator nenhum o AT não expõe. Esta é a única rota que escreve
        # sem sessão e sem portão, então é a que mais precisa responder a quem
        # está do outro lado do fio — e a resposta é a MESMA frase que o comando
        # diz quando se recusa a sair do laço.
        with mock.patch.object(webapp, "loopback", return_value=False):
            status, answer = self.post(
                "/api/first",
                {"name": self.NAME, "credential": self.CREDENTIAL,
                 "again": self.CREDENTIAL},
            )
        self.assertEqual(status, 403)
        self.assertEqual(answer["error"], i18n.tr("webapp.no_admin"))
        self.assertEqual(actors.admins(), [])

    def test_the_run_from_the_source_tree_offers_no_first_run(self):
        # Uma subida que não pergunta NADA não tem primeira subida a desenhar
        # pela mesma razão que não tem entrada: não há porta, então não há o que
        # abrir. Nessa pasta a palavra continua sendo a da `cli`, que não depende
        # de porta nenhuma — e é o que `TheDevServer` é, com `asks=False`.
        dev = webapp.entry_payload(None, asks=False)
        self.assertIs(dev["first"], False)
        self.assertIs(dev["auth"], False)


class TheFolderConfirmation(unittest.TestCase):
    """A pasta que ainda não existe — a pergunta que o terminal faz
    (`boot.ensure_working_folder`), feita pela página porque o modo local não
    tem terminal nenhum para fazê-la (TASK-169, /3).

    Sem `boot.create_working_folder()` nenhum no `setUp`, de propósito: é
    exatamente o estado que esta classe prova.
    """

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.root = Path(self.scratch.name)
        self.env = mock.patch.dict(
            os.environ, {"AT_ROOT": str(self.root), "AT_LANG": "pt_BR"}
        )
        self.env.start()
        i18n.reset()
        self.server = webapp.make_server(0, asks=False)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": POLL}, daemon=True,
        )
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.env.stop()
        i18n.reset()
        self.scratch.cleanup()

    def url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}"

    def get(self, path: str) -> tuple[int, bytes]:
        request = urllib.request.Request(self.url(path))
        with urllib.request.urlopen(request) as answer:
            return answer.status, answer.read()

    def post(self, path: str, payload: object) -> tuple[int, dict]:
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.url(path), data=body, method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request) as answer:
                return answer.status, json.loads(answer.read())
        except urllib.error.HTTPError as error:
            raw = error.read()
            error.close()
            return error.code, json.loads(raw)

    def test_the_entry_says_there_is_no_folder_yet(self):
        _, body = self.get("/api/session")
        answer = json.loads(body)
        self.assertIs(answer["folder"], True)
        # Sem pasta não há admin a contar, e o modo local não pergunta quem
        # entra de qualquer forma — as duas ficam falsas pelo mesmo motivo
        # que já valiam antes desta fatia.
        self.assertIs(answer["auth"], False)
        self.assertIs(answer["first"], False)

    def test_the_entry_carries_the_terminals_own_sentence(self):
        _, body = self.get("/api/session")
        labels = json.loads(body)["labels"]
        self.assertIn(
            str(paths.working_folder()),
            labels["boot.first_run.notice"]["pt_BR"],
        )

    def test_confirming_creates_the_folder(self):
        status, answer = self.post("/api/folder", {"confirm": True})
        self.assertEqual(status, 200)
        self.assertTrue(answer["created"])
        self.assertTrue(settings.exists())
        _, body = self.get("/api/session")
        self.assertIs(json.loads(body)["folder"], False)

    def test_refusing_writes_nothing_and_marks_the_server_cancelled(self):
        status, answer = self.post("/api/folder", {"confirm": False})
        self.assertEqual(status, 200)
        self.assertTrue(answer["cancelled"])
        self.assertFalse(settings.exists())
        self.assertTrue(self.server.folder_cancelled.is_set())

    def test_anything_short_of_an_explicit_confirm_is_a_refusal(self):
        # Fail-closed, como §3 já é: só `True` explícito escreve algo.
        status, answer = self.post("/api/folder", {})
        self.assertEqual(status, 200)
        self.assertTrue(answer["cancelled"])
        self.assertFalse(settings.exists())

    def test_a_folder_that_already_exists_refuses_the_route(self):
        with redirect_stdout(io.StringIO()):
            boot.create_working_folder()
        status, _ = self.post("/api/folder", {"confirm": True})
        self.assertEqual(status, 400)


class TheDerivedKeys(unittest.TestCase):
    """§4, : the derived keys `at_deploy` hands the container, read once."""

    def setUp(self):
        self._held = dict(webapp_keys._keys)
        webapp_keys._keys.clear()
        self.addCleanup(webapp_keys._keys.clear)
        self.addCleanup(webapp_keys._keys.update, self._held)



    def test_a_process_with_the_main_key_derives_the_strongbox_on_its_own(self):
        # O caminho hospedado não tem `AT_STRONGBOX_KEY` pronta (só o container
        # deriva por fora, em `_webapp_env`) — então, com a Chave Principal e
        # sem a variável, `boot` deriva a chave do Cofre ela mesma.
        main_key = "uma-frase-bem-longa-o-bastante"
        with mock.patch.dict(os.environ, {webapp_keys.MAIN_KEY_ENV: main_key}):
            os.environ.pop(webapp_keys.STRONGBOX_KEY_ENV, None)
            webapp_keys.boot()
        expected = vault.derived_key(vault.vault_key(main_key), strongbox.SCOPE)
        self.assertEqual(webapp_keys.strongbox_key(), expected)

    def test_a_container_scoped_variable_is_never_overridden_by_derivation(self):
        # Um `AT_STRONGBOX_KEY` pronto é o do caminho container — a derivação só
        # preenche o que `_ENV_VARS` deixou vazio, nunca o que já chegou.
        main_key = "uma-frase-bem-longa-o-bastante"
        given = b"c" * 32
        env = {
            webapp_keys.MAIN_KEY_ENV: main_key,
            webapp_keys.STRONGBOX_KEY_ENV: base64.urlsafe_b64encode(given).decode(),
        }
        with mock.patch.dict(os.environ, env):
            webapp_keys.boot()
        self.assertEqual(webapp_keys.strongbox_key(), given)

    def test_a_main_key_too_short_to_derive_leaves_the_cofre_without_one(self):
        with mock.patch.dict(os.environ, {webapp_keys.MAIN_KEY_ENV: "curta"}):
            os.environ.pop(webapp_keys.STRONGBOX_KEY_ENV, None)
            webapp_keys.boot()
        self.assertIsNone(webapp_keys.strongbox_key())

    def test_a_value_that_does_not_decode_is_skipped_and_not_raised(self):
        webapp_keys.keep_main_key(None)
        with mock.patch.dict(os.environ, {webapp_keys.STRONGBOX_KEY_ENV: "not base64 at all!!"}), \
                mock.patch.object(webapp_keys, "_main_key_from_file", return_value=None):
            webapp_keys.boot()
        self.assertIsNone(webapp_keys.strongbox_key())


class TheJevRoute(ServerCase):
    """`POST /api/jev` — a chave do Jev, selada na pasta.

    A rota não chama o Jev nem guarda a Chave Principal: ela sela a credencial
    (o `secret` de escopo `jev`, `assist.configure`) e o estado passa a dizer
    `jev_ready` — que é o que o chat lê para parar de dizer "Jev não
    configurado".
    """

    CREDENTIAL = "uma-frase-bem-longa"
    NAME = "Fulano Exemplo"

    def setUp(self):
        super().setUp()
        actors.create_admin(self.NAME, self.CREDENTIAL)
        # A Chave Principal da SUBIDA, em memória — o mesmo que o `boot` deixaria
        # quando o host sobe com ela (`keys.MAIN_KEY_ENV`).
        webapp_keys.keep_main_key(self.CREDENTIAL)
        self.addCleanup(webapp_keys.keep_main_key, None)

    def session(self) -> dict:
        status, headers, _ = self.post_full(
            "/api/session", {"name": self.NAME, "credential": self.CREDENTIAL}
        )
        self.assertEqual(status, 200)
        return {"Cookie": headers["Set-Cookie"].split(";")[0]}

    def test_setting_the_key_stores_it_and_the_state_says_ready(self):
        status, _, raw = self.post_full(
            "/api/jev", {"key": "chave-do-jev"}, headers=self.session(),
        )
        self.assertEqual(status, 200)
        self.assertTrue(raw["ok"])
        _, _, state = self.get("/api/state", headers=self.session())
        self.assertTrue(json.loads(state)["jev_ready"])

    def test_without_a_key_it_is_a_400(self):
        status, _, _ = self.post_full("/api/jev", {}, headers=self.session())
        self.assertEqual(status, 400)

    def test_without_the_main_key_in_memory_it_is_refused(self):
        # Sem a Chave Principal da subida não há com que SELAR — e a rota diz
        # isso, em vez de gravar em claro.
        webapp_keys.keep_main_key(None)
        status, _, _ = self.post_full(
            "/api/jev", {"key": "chave-do-jev"}, headers=self.session()
        )
        self.assertEqual(status, 409)

    def test_without_a_session_it_is_refused(self):
        self.assertEqual(self.status("/api/jev", method="POST"), 401)




if __name__ == "__main__":
    unittest.main()
