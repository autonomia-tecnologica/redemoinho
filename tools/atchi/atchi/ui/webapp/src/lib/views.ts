// views — which page the panel shows, and how one walks between them.
//
// The rule the rest stands on: a page is a FRAME — the VIEW it belongs to (a
// table's key, or `actor`/`role`/`settings`) and the record open in it. It is the
// pair `remember` stores, so the path is DATA and outlives the reload along with
// the page it leads to.
//
// The WebApp is the administration screen of Atchi: the audit, the secrets, the
// actors and roles, the sealed files (Cofre) and the settings. Those are the
// only pages there are.

import { reactive } from "vue";
import type { Component } from "vue";
import { tableOf, word } from "./store";
import { remember } from "./prefs";

const DEPTH = 20; // a path deeper than this is no longer a path

// THE SETTINGS SCREEN'S OWN KEY: the panel (`Sidebar.vue`) opens it, and the
// page is registered under it (`main.ts`).
export const SETTINGS_KEY = "settings";

export interface Frame {
  view: string;
  id: number | null;
}

// The panel shows ONE page at a time: `current` is the one on screen, `path` are
// the ones behind it. `tick` changes when the SAME page is redrawn.
export const nav = reactive({
  current: null as Frame | null,
  path: [] as Frame[],
  tick: 0,
});

// THE BAND SAYS WHERE THE PAGE IS, as a TRAIL: the section, and then the way in —
// `Tabelas › Audit`. A count is not a place, and the band is the one line a
// person reads to know where they are.
//
// THE PAGE WRITES ITS OWN STEPS. It is the only side that knows the name of the
// thing it is showing, and the shell writes nothing else (`App.vue`).
export const ui = reactive({
  trail: [] as string[],
  // A DOOR PER STEP of `trail`, same positions (`null` = a step that is only
  // text). Set by `setTrailLinks` AFTER `setTrail`, which clears it.
  trailLinks: [] as ((() => void) | null)[],
});

export function setTrail(...steps: (string | null | undefined)[]): void {
  ui.trail = steps.filter((step): step is string => Boolean(step && step.trim()));
  ui.trailLinks = [];
}

export function setTrailLinks(links: ((() => void) | null)[]): void {
  ui.trailLinks = links;
}

// THE PANEL'S NUMBER for the view ON SCREEN. The count the server sends is the
// STORE'S total, and the filter that hides rows is the person's — the server
// cannot know it, so the filtered count comes from whoever holds the rows: the
// view drawing them.
export const liveCounts = reactive<Record<string, number>>({});

export function setLiveCount(view: string, n: number): void {
  if (view) liveCounts[view] = n;
}

export function countOf(view: string, total: number): number {
  const live = liveCounts[view];
  return live === undefined ? total : live;
}

// A PAGE'S OWN FIRST READ. The boot (`App.vue`) waits for the STATE, but a page
// that also reads for itself — a table's rows (`KindView`) — is still filling
// when the shell would reveal, and revealing there shows the page EMPTY for a
// beat before its content lands. A page that reads on its own says so the moment
// it is set up (`pageReadsOnItsOwn`, called synchronously, before the boot
// decides whether it has anything to wait for) and calls `pageLoaded` when that
// read settles — win or lose.
//
// The boot RACES the wait against a short timeout, so a read that never lands
// (a slow disk, a hung request) cannot hold the page shut forever: the shell
// shows the error it fell back to instead of nothing at all.
let selfReading = false;
let settlePageLoad: (() => void) | null = null;
let loadingPage: Promise<void> = Promise.resolve();

export function armPageLoad(): void {
  selfReading = false;
  loadingPage = new Promise<void>(resolve => { settlePageLoad = resolve; });
}

export function pageReadsOnItsOwn(): void {
  selfReading = true;
}

export function pageReading(): boolean {
  return selfReading;
}

export function pageLoaded(): void {
  settlePageLoad?.();
  settlePageLoad = null;
}

export function pageLoad(): Promise<void> {
  return loadingPage;
}

// A page that could not be drawn says so where the page's own words go — the
// panel keeps whatever it was showing.
export function showError(err: Error): void {
  setTrail(`${word("error")} ${err.message}`);
}

// --- the page registry ---------------------------------------------------------
// A view that is MORE than a table's table draws its own page, and only its own
// module knows how: it registers itself here (`actor`, `role`, `settings`).
// A table with no page of its own is drawn by `KindView` — what is left over.
const views = new Map<string, { component: Component; prop: string | null }>();

// `prop` is the name of the prop that receives the REST of the key (`actor:3` →
// `id="3"`); a page that is a single key (`settings`) has no rest and passes
// `null`.
export function registerView(prefix: string, component: Component, prop: string | null = null): void {
  views.set(prefix, { component, prop });
}

// The entry that claims a view, or null when NO module claims it: a table's own
// table claims nothing — it is what is left over.
//
// `startsWith` ONLY APPLIES WHEN THE ENTRY HAS A `prop`: that is the mark of a
// REAL prefix, one with a REST after it. A single-key registration (`settings`,
// `actor`) has no rest, and treating it as a prefix too would let a longer key
// match it by accident.
export function viewFor(view: string): [string, Component, string | null] | null {
  for (const [prefix, entry] of views) {
    if (view === prefix || (entry.prop && view.startsWith(prefix))) return [prefix, entry.component, entry.prop];
  }
  return null;
}

// A table's own table is what is left over when nobody claims the view.
export function isKind(view: string): boolean {
  return Boolean(tableOf(view));
}

// --- the path -----------------------------------------------------------------
export function markPage(view: string, id: unknown): void {
  nav.current = { view, id: typeof id === "number" ? id : null };
  note();
}

// The page about to be left goes on the path.
export function leave(): void {
  if (nav.current) nav.path.push({ ...nav.current });
  if (nav.path.length > DEPTH) nav.path.shift();
}

export function freshPath(): void {
  nav.current = null;
  nav.path.length = 0;
}

// Opens a page from the panel: a new path, and the page is the one that enters.
export function open(view: string, id: unknown): void {
  freshPath();
  markPage(view, id);
}

// One step back. With nothing behind it — a record opened straight from a reload,
// with no saved path —, the step is the list the record belongs to.
export function back(fallback?: () => void): void {
  const frame = nav.path.pop();
  if (frame) {
    nav.current = frame;
    note();
    return;
  }
  if (fallback) fallback();
}

// The path the saved page came with, put back where it was.
export function resumePath(frames: unknown): void {
  nav.path.length = 0;
  for (const frame of Array.isArray(frames) ? frames : []) {
    if (frame && typeof frame.view === "string") nav.path.push(frame as Frame);
  }
  note();
}

// THE ADDRESS FOLLOWS THE PAGE. Every view the person can reach has one, and it
// is the view's own key with `/` where the key has `:` — `/audit`, `/actor/3`.
// A link copied from the browser opens what was being read. It is `replace` and
// not `push`, because the step back the page already has is its own path
// (`nav.path`), and two histories would disagree.
function note(): void {
  if (!nav.current) return;
  const { view, id } = nav.current;
  remember(view, id, nav.path);
  const path = addressOf(view, id);
  if (location.pathname !== path) history.replaceState(null, "", path);
}

// The address of a view, built the same way a reload reads it back.
export function addressOf(view: string, id: number | null): string {
  const pieces = view.split(":").join("/").split("/").map(encodeURIComponent);
  if (id !== null) pieces.push(String(id));
  return "/" + pieces.join("/");
}

// The signal that the data changed: the same page stays on screen, but its data
// is old. Whoever listens is whoever knows what it showed.
export function poke(): void {
  nav.tick++;
}

// The page on screen, so the panel lights the right line.
export function isCurrent(view: string): boolean {
  return !!(nav.current && nav.current.view === view);
}

// A reference to another record (an actor's role, a role's table). The page
// opens the referenced table's own record.
export function openRef(ref: { key: string; id: number }): void {
  leave();
  markPage(ref.key, ref.id);
}
