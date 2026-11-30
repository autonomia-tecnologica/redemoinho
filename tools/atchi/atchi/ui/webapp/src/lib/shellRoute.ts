// The shell's ROUTE: which page the address / the saved place / the trail say.

import { computed } from "vue";
import { word, tableOf } from "./store";
import { nav, ui, isKind, viewFor, open, markPage, resumePath } from "./views";
import { loadPrefs, SELECT_KEY } from "./prefs";
import KindView from "../views/KindView.vue";
import { ADMIN_TABLES, isAdminTable } from "./admin";

// The two pages that are not a table's table: the people, reached from the
// settings and by the rows that name an actor or a role.
const ACTOR_KEY = "actor";
const ROLE_KEY = "role";

// THE FIRST STEP OF THE TRAIL: WHICH SECTION THIS PAGE BELONGS TO. A table is met
// in the tables; the people (actors, roles) are met in the settings, where they
// are configured. The settings page itself has no section above it.
export const section = computed(() => {
  const view = nav.current?.view || "";
  // The people are tables too (`actor`, `role`), but they are met in the settings:
  // that check comes first.
  if (view === ACTOR_KEY || view === ROLE_KEY) return word("settings");
  if (tableOf(view)) return word("tables");
  return "";
});

// The band: the section, and then what the page wrote for itself.
export const trail = computed(() => (section.value ? [section.value, ...ui.trail] : ui.trail));

// A DOOR PER STEP: the page's own links (`ui.trailLinks`, aligned with ITS steps).
// The section step has no door of its own: it is the panel's job to open it.
export function stepLink(i: number): (() => void) | null {
  if (section.value) return i === 0 ? null : ui.trailLinks[i - 1] || null;
  return ui.trailLinks[i] || null;
}

// The title the page header says: the last step of the trail — the page's own
// name.
export const pageTitle = computed(() => trail.value[trail.value.length - 1] || "");

// THE DESCRIPTION under the title: one short sentence per kind of screen, from
// the catalog (`page_desc_<screen>`). A screen with no sentence says nothing.
export const pageDescription = computed(() => {
  const view = nav.current?.view || "";
  const name = isKind(view) ? "kind" : view;
  return name ? word("page_desc_" + name) : "";
});

// The pages that hold a wide thing — a table's grid — read up to
// `--page-wide-max` (`base.css`, `.page--wide`) instead of `--page-max`.
export const widensPage = computed(() => {
  const view = nav.current?.view;
  return Boolean(view && isKind(view));
});

// The page the panel shows: whoever draws it is the module that registered itself
// for it, and a table's own table is what is left over when nobody claims the
// view. The shell knows no page by heart.
export const frame = computed(() => {
  const current = nav.current;
  if (!current || !offered(current.view)) return null;
  const claimed = viewFor(current.view);
  if (claimed) {
    const [prefix, component, prop] = claimed;
    const props = prop ? { [prop]: current.view.slice(prefix.length) } : {};
    return { component, props, key: current.view };
  }
  if (isKind(current.view)) {
    return { component: KindView, props: { view: current.view }, key: current.view };
  }
  return null;
});

// The page has ONE address, and it is a PATH: `/audit`, `/secret`, `/actor/3`,
// `/settings`. An explicit link BEATS what the browser remembered, and a name the
// page does not know is ignored, like a saved one: no address opens an error page.
export function offered(view: string): boolean {
  return Boolean(viewFor(view) || (isKind(view) && isAdminTable(view)));
}

function askedFromUrl(): { view: string; id: number | null } | null {
  const asked = new URLSearchParams(location.search).get("view");
  if (asked) {
    return offered(asked) ? { view: asked, id: null } : null;
  }

  const parts = pathParts();
  if (!parts.length) return null;
  const [head, ...rest] = parts;
  const key = rest.length ? `${head}:${rest.join("/")}` : head;
  if (offered(key)) return { view: key, id: null };
  // A table with no page of its own takes the second piece as the RECORD, which
  // is what clicking the row does.
  if (rest.length === 1 && isKind(head) && isAdminTable(head)) {
    return { view: head, id: /^\d+$/.test(rest[0]) ? Number(rest[0]) : null };
  }
  return null;
}

function pathParts(): string[] {
  try {
    return decodeURIComponent(location.pathname).split("/").filter(Boolean);
  } catch {
    // A path the browser could not have written is a path with nothing to open.
    return [];
  }
}

// The page the boot opens: the address if it names one, else the last page this
// browser saw, else the first table.
export function showSaved(): void {
  const asked = askedFromUrl();
  if (asked) {
    open(asked.view, asked.id);
    return;
  }
  const saved = loadPrefs(SELECT_KEY);
  const view = String(saved.view || "");
  if (view && offered(view)) {
    markPage(view, saved.id);
    resumePath(saved.back); // the saved path comes back: the step back lands where it did
    return;
  }
  const first = ADMIN_TABLES.find(key => tableOf(key));
  if (first) open(first, null);
}
