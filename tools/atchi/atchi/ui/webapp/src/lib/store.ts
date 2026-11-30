// store — what the SERVER said, and the words the page draws with.
//
// The rule that matters: the state belongs to the SERVER. This is a MIRROR of
// what came from `/api/state`, never a second source of truth. Whoever writes
// to it is `applyState`; nobody else.

import { reactive } from "vue";

// A word of the catalog, already written out in every language the server
// supports — the page picks by the language on screen and never invents one.
export type Labels = Record<string, string>;

export interface Kind {
  key: string;
  label: string;
  type: string | null; // the type the table DECLARES, which is what a page asks for
  count: number;
}

export interface ThemeRow {
  id: string;
  label: string;
  // WHICH FILES THE THEME ACTUALLY HAS, read off disk server-side — one
  // entry means no choice to offer (only `at` ever answers both, today).
  sides: ("light" | "dark")[];
  // The theme describes ITSELF, one description per side.
  desc: { light?: string; dark?: string } | null;
  // Almost always null: the shared `base.css`. A theme walking its own design
  // system names the file here (`theme.ts` swaps the second link on it).
  base: string | null;
}

export interface FieldSpec {
  name: string;
  labels: Labels | null;
  enum: Record<string, Labels | null>;
  type: string | null;
  primary: boolean;
  filterable: boolean;
  searchable: boolean;
  narrow: boolean;
  editable: boolean;
  // O QUE O MOTOR ESCREVE (`append`/`tracks`/`touch`): a tela trata como leitura,
  // sem conhecer o nome da chave que o declara.
  managed: boolean;
  // OS VALORES TERMINAIS DE UMA LISTA FECHADA (o `status` de um
  // `lifecycle.cancel`): o picker os omite; o ato de fechar é a porta deles.
  locked: string[];
  required: boolean;
  max_length: number | null;
  hide: string[];
  refs: { key: string; labels: Labels | null }[];
}

export const store = reactive({
  lang: "en_US",      // the language the page draws in
  origin: "",         // where it came from (env|folder|locale|default)
  labels: {} as Record<string, Labels>, // the page's own words, per language
  theme: null as string | null, // the theme the server wears with no choice saved
  themes: [] as ThemeRow[],
  tables: [] as Kind[], // the tables the panel shows, in the server's order
  fields: [] as FieldSpec[], // the schema of the table ON SCREEN
});

export function applyState(state: Partial<typeof store>): void {
  if (state.lang) store.lang = state.lang;
  store.origin = state.origin || "";
  store.labels = (state.labels as Record<string, Labels>) || {};
  store.theme = (state.theme as string | null) ?? null;
  store.themes = state.themes || [];
  store.tables = (state.tables as Kind[]) || [];
}

// The display name of a thing in the active language.
export function label(labels: Labels | null | undefined): string {
  return (labels && (labels[store.lang] || labels.en_US)) || "";
}

// One of the page's own words. The page invents none: they come from the
// catalog, and the server hands over every language at once.
export function word(key: string): string {
  return label(store.labels[key]);
}

// The display name of a TABLE — the server names every table, and the page
// invents none.
export function kindLabel(key: string): string {
  const table = store.tables.find(kind => kind.key === key);
  return (table && table.label) || key;
}

// The table a view names, or null. A view is a table's key, so this is the
// lookup every page that has to know "does this table exist" asks.
export function tableOf(key: string): Kind | null {
  return store.tables.find(kind => kind.key === key) || null;
}

export function setFields(schema: FieldSpec[]): void {
  store.fields = schema || [];
}

export function field(name: string): FieldSpec | null {
  return store.fields.find(spec => spec.name === name) || null;
}
