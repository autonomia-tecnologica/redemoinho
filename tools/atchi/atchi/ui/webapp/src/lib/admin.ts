// admin — which tables the WebApp is for. The WebApp is the administration screen
// of Atchi: the audit, the secrets, and the people (actors and roles) who may act.
// Every other table of the folder is the product's, and it has no door here.
//
// The panel lists `ADMIN_TABLES` (Tabelas); the people live in the settings
// (`PEOPLE_TABLES`, `SettingsView.vue`). A table outside both is not offered, by
// the panel or by an address.

export const ADMIN_TABLES = ["audit", "secret"];
export const PEOPLE_TABLES = ["actor", "role"];

export function isAdminTable(key: string): boolean {
  return ADMIN_TABLES.includes(key) || PEOPLE_TABLES.includes(key);
}
