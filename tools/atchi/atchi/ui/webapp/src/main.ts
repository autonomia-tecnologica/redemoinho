// main — the entry point of the Vue app: it registers the pages that are not a
// table's table, and mounts the shell.
//
// The app is served by the SAME server as the Atchi, and that is what lets it wear
// the look without defining any: `/theme.css`, `/base.css` and `/js/boot.js` are
// of the same origin. `boot.js` has already run before this line — it is classic
// and lives in the `head` —, so the theme is already applied when the app mounts.
//
// The WebApp is the administration screen: the audit, the secrets, the people
// (actors and roles), the sealed files (Cofre) and the settings. Every table
// without a page of its own is drawn by `KindView`; only the three pages below
// have a screen of their own.

import { createApp, defineAsyncComponent } from "vue";
import App from "./App.vue";
import "./styles/app.css";
import { registerView } from "./lib/views";
import { startHeartbeat } from "./lib/heartbeat";
import SettingsView from "./views/SettingsView.vue";
import ActorView from "./views/ActorView.vue";
import RoleView from "./views/RoleView.vue";

// THE SETTINGS SCREEN: a single key, the address `/settings`.
registerView("settings", SettingsView);
// THE TWO PEOPLE TABLES THAT ARE MORE THAN A TABLE: a role is a SET, and the
// closed list it is written against is drawn as checks; an actor that is a
// machine carries a credential Atchi mints. Both keep the table's own address —
// `/actor`, `/actor/3` — because the page is the SAME view with a record open.
registerView("actor", ActorView);
registerView("role", RoleView);

// THE SPECIMEN: the design system on one page, at `/design`, with NO row in the
// panel — reached by its address only, and lazy because nobody opens it by accident.
const DesignView = defineAsyncComponent(() => import("./views/DesignView.vue"));
registerView("design", DesignView);

// THE HEARTBEAT: a light GET while the tab is visible, so the local mode knows
// the page is still open (`lib/heartbeat.ts`).
startHeartbeat();

createApp(App).mount("#app");
