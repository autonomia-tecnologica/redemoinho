// The panels and the context menus of a table: what the header, the empty table
// and a row offer — exactly what the engine said was legal (`props.actions`),
// and nothing TableView invents. Used by TableView.

import { computed, type ComputedRef } from "vue";
import { openPop } from "./pop";
import { openContextMenu, type MenuItem } from "./menu";
import { leave, markPage, poke } from "./views";
import { word } from "./store";
import { ask } from "./confirm";
import { post } from "./api";
import { toast } from "./toast";
import ColumnsPop from "../components/pops/ColumnsPop.vue";
import CreatePop from "../components/pops/CreatePop.vue";
import ClosePop from "../components/pops/ClosePop.vue";
import RecordPop from "../components/pops/RecordPop.vue";
import type { FieldSpec, RecordRow } from "./record";

type At = { anchor?: HTMLElement | null; point?: { x: number; y: number } };

export function useMenus(
  props: {
    entity: string;
    records: RecordRow[];
    page: string | null;
    rule: boolean;
    actions: string[];
    section: "tables" | null;
  },
  fields: ComputedRef<FieldSpec[]>,
  columnKey: ComputedRef<string>,
  order: { value: string[] },
  hiddenNow: ComputedRef<Set<string>>,
  setHidden: (name: string, hide: boolean) => void,
) {
  const page = computed(() => props.page || props.entity);

  function openColumns(anchor: HTMLElement | null): void {
    // No panel where there is nothing to choose: the columns are the rule, and a
    // panel of checkboxes that undo themselves would be a door painted on a wall.
    if (props.rule) return;
    openPop("columns:" + columnKey.value, ColumnsPop,
            { order: order.value, hidden: hiddenNow.value, fields: fields.value,
              onToggle: setHidden },
            { anchor });
  }

  // `create`, like `columns`, stays off a rule view: the rule's implicit field is
  // one the form cannot know, so creating there would write it silently.
  function openCreate(at: At): void {
    openPop("create:" + props.entity, CreatePop, { entity: props.entity, schema: fields.value }, at);
  }

  // THE HEADER'S RIGHT CLICK, THROUGH THE ONE DOOR: a menu opens at the pointer,
  // with "columns" and — when the engine says this actor may — "create" beside it.
  // The anchor is captured HERE, at open time.
  function openHeaderMenu(ev: MouseEvent): void {
    if (props.rule) return;
    const anchor = ev.currentTarget as HTMLElement;
    const items: MenuItem[] = [{ label: word("columns"), action: () => openColumns(anchor) }];
    if (props.actions.includes("create")) {
      items.push({ label: word("create"), action: () => openCreate({ anchor }) });
    }
    openContextMenu(ev, items);
  }

  // THE EMPTY TABLE'S RIGHT CLICK: there is no header and no row to anchor on, so
  // `create` opens Atchi THE POINTER.
  function openEmptyMenu(ev: MouseEvent): void {
    if (props.rule) return;
    const point = { x: ev.clientX, y: ev.clientY };
    const items: MenuItem[] = [];
    if (props.actions.includes("create")) {
      items.push({ label: word("create"), action: () => openCreate({ point }) });
    }
    if (items.length) openContextMenu(ev, items);
  }

  // A ROW'S RIGHT CLICK (and the context-menu key, and a touch long-press): what
  // it offers is exactly what the engine said was legal (`props.actions`).
  //
  // `cancel` (a closing) asks for the reason in its own panel (`ClosePop`), a
  // `delete` asks the plain yes/no (`lib/confirm`), and a refusal either one meets
  // is shown as the server worded it, in a toast.
  //
  // In the tables section "abrir registro" is READ and always offered; elsewhere
  // "editar" keeps its gate.
  function openRowMenu(ev: MouseEvent, rec: RecordRow): void {
    const point = { x: ev.clientX, y: ev.clientY };
    const items: MenuItem[] = [];
    if (props.section === "tables") {
      items.push({ label: word("open_record"), action: () => openRecord(rec) });
    } else if (props.actions.includes("edit")) {
      items.push({ label: word("edit"), action: () => openRecord(rec) });
    }
    if (props.actions.includes("cancel")) {
      items.push({ label: word("close"), action: () => openClose(rec, point) });
    }
    if (props.actions.includes("delete")) {
      items.push({ label: word("delete"), action: () => deleteRow(rec) });
    }
    openContextMenu(ev, items);
  }

  function openClose(rec: RecordRow, point: { x: number; y: number }): void {
    openPop("close:" + props.entity + ":" + rec.id, ClosePop,
            { entity: props.entity, id: rec.id, title: rec.title || String(rec.id) },
            { point });
  }

  async function deleteRow(rec: RecordRow): Promise<void> {
    const name = rec.title || String(rec.id);
    if (!(await ask(word("delete_confirm").replace("{name}", name)))) return;
    try {
      await post("/api/table/" + encodeURIComponent(props.entity), { action: "delete", id: rec.id });
      poke();
    } catch (err) {
      toast((err as Error).message);
    }
  }

  // A closure PER ROW, made in script and not in the template: the directive's
  // handler type takes only an event, and `rec` is what tells rows apart.
  function rowMenuHandler(rec: RecordRow): (ev: MouseEvent) => void {
    return ev => openRowMenu(ev, rec);
  }

  // THE RECORD, IN THE TABLES SECTION: a floating panel over the table, so the
  // grid stays where it is. Anywhere else the record opens as a page of its own.
  function openRecord(rec: RecordRow): void {
    if (props.section === "tables") {
      openPop("record:" + props.entity + ":" + rec.id, RecordPop,
              { entity: props.entity, page: page.value, id: rec.id,
                records: () => props.records, actions: props.actions },
              { attrs: { class: "record-pop" } });
      return;
    }
    leave(); // the table is where this record is being read from
    markPage(page.value, rec.id);
  }

  // A LINHA, QUANDO AINDA ABRE ALGO: fora da seção Tabelas, um clique na linha
  // abre o registro. O clique BORBULHA até o listener global de `App.vue`, que
  // fecharia o painel no mesmo tique em que ele abriu — por isso o `.stopPropagation`.
  function onRowClick(ev: MouseEvent, rec: RecordRow): void {
    if (props.section === "tables") return;
    ev.stopPropagation();
    openRecord(rec);
  }

  return { openColumns, openHeaderMenu, openEmptyMenu, rowMenuHandler, onRowClick };
}
