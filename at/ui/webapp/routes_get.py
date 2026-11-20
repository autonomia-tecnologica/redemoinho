"""The GET routes of the API: `_get_api` (the permission each read demands, and
the dispatch to what it reads), the project page, the notifications, the
reminders and the orphan tasks.

Moved out of `app.py` (B-6) without a change of behaviour. `GetRoutes` is a
mixin (no `__init__`) the `Handler` inherits: it reads `_json`, `_in`, `_gate`,
`_may`, `_table_actions`, `_project_actions`, `_declarable_payload` and the
other `_get_*` of the sibling mixins from the `Handler`. This module does not
import `app` at the top.
"""

from __future__ import annotations

from at import i18n
from at.core import (
    functions,
    jobs,
    notifier,
    permissions,
    projects,
    push,
    reminder,
    search,
    strongbox,
    tables,
)
from at.data import schema, store
from at.prose import listing as prose
from at.prose import payload as shape
from at.ui.webapp.entry import catalogue_payload, entry_payload, state_payload
from at.ui.webapp.routes_base import RouteBase
from at.ui.webapp.routes_reminders import (
    ORDER,
    reminder_days,
    reminder_item,
    reminder_kind,
)

# The overlay shows a screenful, not the folder: the engine stops at this many.
SEARCH_LIMIT = 50


class GetRoutes(RouteBase):
    def _get_api(self, rest: list[str], query: dict) -> None:
        # Who is in, and above the gate: the page asks this before it has a
        # session, and the entrance cannot be drawn without it.
        if rest == ["session"]:
            self._json(entry_payload(self._in(), asks=self.server.asks))
            return

        if not self._gate():
            return

        # Every route below DEMANDS a permission, and the object is the route's
        # own: the shell reads the settings it draws, a project route reads
        # projects, `Arquivos/` reads prose, and a table route reads the table it
        # names — the action being the one the route performs (`list` for a
        # listing). The demand is written HERE, at the route, because the route
        # is what knows it.
        if rest == ["state"]:
            if not self._may("setting:read"):
                return
            self._json(state_payload())
            return

        if rest == ["projects"]:
            if not self._may("project:list"):
                return
            self._json({
                "tree": projects.tree() if projects.available() else [],
                # The projects TREE's own context menu (TASK-135) — the same
                # engine question `_table_actions` asks, over the pair this
                # occasion offers.
                "actions": self._project_actions() if projects.available() else [],
            })
            return

        if rest == ["orphans"]:
            if not self._may("task:list"):
                return
            self._json(self._orphans_payload())
            return

        if len(rest) == 2 and rest[0] == "project":
            if not self._may("project:view"):
                return
            self._get_project(rest[1])
            return

        if rest == ["catalogue"]:
            # The closed list is the ROLE table's vocabulary: a screen that moves
            # a role reads it to draw the picker, so reading it is `role:list` —
            # the same permission that lets the person read the roles it names.
            if not self._may("role:list"):
                return
            self._json(catalogue_payload())
            return

        if rest == ["tree"]:
            if not self._may("prose:read"):
                return
            self._json({
                "root": "",
                "files": [
                    {"path": path, "bucket": prose.bucket(path)}
                    for path in prose.listed()
                ],
                # The folders that hold no file, at any depth: the tree shows
                # them, so an empty folder is visible and opens like the others.
                "dirs": prose.empty_dirs(),
            })
            return

        if rest == ["search"]:
            # B-21, : the overlay asks the SAME engine `at-cli search`
            # does. It searches files AND tables, so the demand is the engine's
            # own object (`cli:search`), not `prose:read` alone.
            if not self._may("cli:search"):
                return
            if functions.is_off("prose:read"):
                self._json({"error": i18n.tr("table.function.error.off")}, 404)
                return
            term = query.get("q", [""])[0].strip()
            hits = search.search(term, SEARCH_LIMIT) if term else []
            self._json({"hits": hits})
            return

        if rest == ["events"]:
            # A MESMA PERMISSÃO DE `tree` (TASK-128, /3): o que este
            # canal avisa é "algo mudou em `Arquivos/`", e quem já pode ler a
            # árvore é quem já pode saber que ela mudou.
            if not self._may("prose:read"):
                return
            self._get_events()
            return

        if rest == ["file"]:
            if not self._may("prose:read"):
                return
            self._get_file(query.get("path", [""])[0])
            return

        if rest == ["file", "bytes"]:
            if not self._may("prose:read"):
                return
            self._get_file_bytes(query.get("path", [""])[0])
            return

        if rest == ["strongbox"]:
            # TASK-156: a lista, e só — o que sela é o vigia (TASK-154), não
            # um gesto desta rota.
            if not self._may("strongbox:read"):
                return
            self._json({"files": [{"path": path} for path in strongbox.listed()]})
            return

        if rest == ["strongbox", "download"]:
            # The link `_post_strongbox_open` minted, walked once. The same
            # `strongbox:read` as above: a plain navigation carries the
            # session cookie like any other, and the token by itself is not
            # proof of WHO the person is — it is proof of WHICH file, once.
            if not self._may("strongbox:read"):
                return
            self._get_strongbox_download(query.get("token", [""])[0])
            return

        if rest == ["notifications"]:
            # TASK-176, /3: o WebApp entrega à página o que o AT já
            # avisou (o `INBOX` do Web Push, desde que o ntfy saiu). A demanda
            # está AQUI, na rota, como em todas as outras — e é o `read` do
            # objeto `notifier`, que é o teto de quem lê os avisos.
            if not self._may("notifier:read"):
                return
            self._get_notifications()
            return

        if rest == ["reminders"]:
            # TASK-164: a metade "o que vem" da tela de Lembretes — os lembretes
            # com a INSTÂNCIA CORRENTE calculada. A recorrência é do motor
            # (`reminder.current`), e a página não a repete: a regra mora num
            # lugar só. A demanda é a de listar a tabela, a mesma de toda
            # leitura dela.
            if not self._may(permissions.needed(reminder.REMINDER, "list")):
                return
            self._get_reminders(query)
            return

        if rest == ["push", "key"]:
            # A chave PÚBLICA do VAPID, que a página passa ao
            # `pushManager.subscribe`. Pública por construção: o par privado
            # nunca sai da pasta (`core.push`).
            if not self._may("notifier:read"):
                return
            self._json({"key": push.public_key()})
            return

        if len(rest) == 2 and rest[0] == "table":
            table = rest[1]
            if schema.of(table) is None:
                # A table the folder does not declare is a 404 and never a 403:
                # the objects that ARE a table are the DECLARED ones, so the
                # catalogue names no permission for this name and nobody could
                # carry it — refusing it as a permission would be pretending a
                # row exists to be denied.
                self._json({"error": f"unknown table: {table}"}, 404)
                return
            # The permission is the ACTION's, read from the catalogue like the
            # write route's: a table may narrow itself (`secret` answers `read`
            # for a listing, `audit` answers nothing else), and a route composing
            # `table:list` would demand a permission the catalogue does not have
            # — which fails CLOSED, and would refuse the administrator the very
            # table the catalogue says is theirs.
            if not self._may(permissions.needed(table, "list")):
                return
            payload = shape.table_payload(table, show_all="all" in query)
            payload["actions"] = self._table_actions(table)
            if table == jobs.JOB:
                # The `declare` panel's own picker (relógio, /3) — only
                # the job table has anything to offer it, and the other
                # tables answer every request without this leg existing.
                payload["declarable"] = self._declarable_payload()
            self._json(payload)
            return

        self._not_found()

    def _get_project(self, asked: str) -> None:
        number = tables.number_of("project", asked)
        payload = projects.page(number) if number is not None else None
        if payload is None:
            self._json({"error": "unknown project", "project": asked}, 404)
            return
        payload["fields"] = shape.schema_payload("task")
        payload["records"] = [shape.record("task", row) for row in payload.pop("rows")]
        payload["actions"] = self._table_actions("task")
        # The project's OWN fields, rendered like any other record's: it is what
        # carries the body of an item to the page — the `desc` the table
        # declares `markdown`, plus the status and the priority the tree orders
        # by. The two are named apart on purpose: `fields`/`records` below are
        # the TASKS the page draws, and this pair is the page itself.
        payload["project"] = {
            "fields": shape.schema_payload("project"),
            "record": shape.record("project", payload.pop("row")),
            # The project's OWN row menu (TASK-137, /7): the same door
            # `_table_actions` already asks for any table's row, over the
            # project record itself — never `_project_actions`, which is the
            # TREE's different pair (create/edit, never cancel/delete).
            "actions": self._table_actions(projects.PROJECT),
        }
        self._json(payload)

    def _orphans_payload(self) -> dict:
        rows = projects.orphans()
        return {
            "key": "task",
            "title": i18n.tr("webapp.no_project"),
            "filter": None,
            "fields": shape.schema_payload("task"),
            "records": [shape.record("task", row) for row in rows],
            "actions": self._table_actions("task"),
        }

    def _get_notifications(self) -> None:
        """O que o AT já avisou, lido da pasta (TASK-176, /3).

        **Não há mais um tópico remoto.** O ntfy guardava a mensagem do outro
        lado; agora quem guarda é o próprio AT, no `INBOX` do Web Push
        (`core.notifier.read`), e o que a página recebe são as últimas
        notificações que SAÍRAM — reduzidas aos campos que ela desenha, e
        nunca nada de credencial, que não existe mais aqui.

        **Uma leitura não pode falhar por rede.** O ntfy respondia por uma
        porta, e um notificador fora do ar era um 502; o que há agora é um
        arquivo da pasta, e uma pasta sem avisos é uma lista vazia, não um
        erro.
        """
        messages, _ = notifier.read()
        self._json({"messages": messages})

    def _get_reminders(self, query: dict) -> None:
        """Os lembretes e a instância CORRENTE de cada um — a metade "o que vem"
        (TASK-164), agora com um horizonte que se abre (`?days`).

        **A instância é UMA por lembrete** (`reminder.current`): a ocorrência
        mais recente que já passou e não foi fechada; fechada essa, a vez é da
        próxima futura ainda aberta. É o que a tela fecha.

        **O horizonte é o da tela, e o vencido nunca é escondido.** `overdue`
        entra SEMPRE, primeiro e com o mais antigo na frente — é o que precisa
        da atenção de agora, e um horizonte curto não pode calar o que já venceu.
        O de hoje vem depois; o que está por vir entra enquanto couber em
        `?days` (padrão 7, de 1 a 366), e o que não cabe é contado em `hidden` —
        a seção sabe dizer quanto deixou de fora em vez de fingir que não há.

        A ordem é a do relógio dentro de cada faixa: o que toca primeiro vem
        primeiro, e o id desempata.

        As colunas do schema e o cálculo, e nada além: o `note` é do lembrete e
        não desta tela. `freq` e `status` vão no TEXTO que a pessoa lê
        (`tables.text_of`, o mesmo que a tabela usa) e não no enum cru — a
        página inventa palavra nenhuma. `can_close` é a PERGUNTA do teto
        (`_legal`), não uma recusa: a tela esconde o círculo de fechar quando o
        ator não carrega `reminder:edit`.
        """
        days = reminder_days(query)
        today = reminder.today()
        shown: list[dict] = []
        hidden = 0
        for row in store.load(reminder.REMINDER):
            when = reminder.current(row)
            if when is None:
                continue
            day, hour, overdue = when
            kind = reminder_kind(day, today, overdue)
            if kind == "soon" and (day - today).days > days:
                hidden += 1
                continue
            shown.append(reminder_item(row, day, hour, kind))
        shown.sort(key=lambda item: (ORDER[item["kind"]], item["next"], item["id"] or 0))
        self._json({
            "reminders": shown,
            "days": days,
            "hidden": hidden,
            "can_close": self._legal(permissions.needed(reminder.REMINDER, "edit")),
        })
