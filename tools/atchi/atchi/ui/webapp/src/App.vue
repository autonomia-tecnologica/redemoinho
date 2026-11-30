<script setup lang="ts">
// App — the SHELL and the BOOT.
//
// It emits exactly the DOM `base.css` already styles — the panel's `nav`, the
// content's `main` and the veil —, and the rest is the boot: fetch the state
// from the server, apply the theme, install the page listeners and decide the
// entry page.
//
// The theme and the motion have already entered BEFORE the first paint: whoever
// applies them is `js/boot.js`, a classic script in the `head` — Atchi's own,
// on the same origin. Here they are REASSERTED by their owner, and that is what
// guarantees the class and the preference do not drift after a click.

import { refresh, booted, startBoot } from "./lib/shellBoot";
import { installListeners } from "./lib/shellListeners";
import { signedIn, session } from "./lib/session";
import { store, word } from "./lib/store";
import { trail, stepLink, pageTitle, pageDescription, widensPage, frame } from "./lib/shellRoute";
import { onMounted } from "vue";
import { toggleNav, navRail } from "./lib/nav";
import { viewer } from "./lib/strongbox";
import Sidebar from "./components/Sidebar.vue";
import Popover from "./components/Popover.vue";
import Toast from "./components/Toast.vue";
import ConfirmDialog from "./components/ConfirmDialog.vue";
import StrongboxViewer from "./components/StrongboxViewer.vue";
import LoginView from "./views/LoginView.vue";
import SetupView from "./views/SetupView.vue";
import FolderView from "./views/FolderView.vue";

// THE TWO DOORS TO THE SAME DOOR. This is the SCRIM's click — the panel is closed
// by clicking outside it — and the panel's own button lives in the header. Both
// call `toggleNav`, and both read the one answer it keeps (`navRail`), so neither
// can leave the other's `aria-expanded` lying.
function toggle(): void {
  toggleNav();
}

startBoot();
onMounted(installListeners);

// Re-exported for the template: `refresh` is what a write wakes.
defineExpose({ refresh });
</script>

<template>
  <!-- NOTHING until the server has said who is in, AND NOTHING AGAIN until the
       state and the renderer it promised have both arrived. The gate is TWO
       steps: `signedIn` false is the answer on its way and the page does not
       know it yet, and `signedIn` true with `booted` false is the words of
       the entrance already in but the TABLES still an answer away (`load()`) —
       drawing the shell in either gap would flash it empty. -->
  <template v-if="signedIn && booted">
    <!-- THE FADE (0.3s, on `body` — see `revealed` in `shellBoot.ts`): `nav` and
         `main` are already MOUNTED the moment `booted` is true, but the WHOLE
         BODY stays invisible until `revealed` turns true, one step later. -->
    <nav>
      <!-- THE BRAND IS THE OFFICIAL LOGO: the Principal art already carries the
           name, so the panel shows the logo and the screen reader reads the name
           from its label. -->
      <h1 id="brand">
        <span class="brand-logo" role="img" :aria-label="word('brand_name')"></span>
      </h1>
      <Sidebar />
    </nav>
    <main>
      <header id="head">
        <!-- THE PANEL'S DOOR: the words flip with the state, so a screen reader
             hears the ACTION ("abrir"/"fechar") and not a position nobody chose
             (WCAG 2.5.3). -->
        <button id="nav-toggle" class="menu-toggle" type="button"
                :aria-label="word(navRail.railed ? 'expand_menu' : 'collapse_menu')"
                :aria-expanded="!navRail.railed"
                @click="toggleNav">
        </button>
        <span id="head-title">
          <!-- THE TRAIL: every step but the last is where the page was reached
               from, and the LAST one is the page itself — the only one that wears
               the strong ink. The separator is an ELEMENT and not a `content:` in
               the CSS, so what the band says is in the page itself. -->
          <template v-for="(step, i) in trail" :key="i">
            <span v-if="i" class="sep">›</span>
            <b v-if="i === trail.length - 1">{{ step }}</b>
            <a v-else-if="stepLink(i)" class="crumb link" href="#"
               @click.prevent="stepLink(i)!()">{{ step }}</a>
            <span v-else class="crumb">{{ step }}</span>
          </template>
        </span>
        <span id="head-right">
          <span class="loc">
            <span class="raw">{{ store.lang }}</span>
            <span class="name">{{ word("language_name") }}</span>
            <span class="flag">{{ word("language_flag") }}</span>
          </span>
        </span>
      </header>
      <div id="body">
        <!-- THE PAGE: the one wrapper that owns the gutter and the maximum width
             (`base.css`, `.page`). The page header names the screen — the last
             step of the trail. -->
        <div v-if="frame" class="page" :class="{ 'page--wide': widensPage }">
          <div class="page-header">
            <div v-if="pageTitle" class="page-heading">
              <h1 class="page-title">{{ pageTitle }}</h1>
              <p v-if="pageDescription" class="page-desc">{{ pageDescription }}</p>
            </div>
            <div id="page-header-actions" class="page-header-actions"></div>
          </div>
          <!-- THE SCREEN CHANGE: the new page fades in (`base.css`) and the old one
               fades OUT over it, taken out of the flow while it leaves. -->
          <Transition leave-active-class="view-leave-active">
            <component :is="frame.component" v-bind="frame.props" :key="frame.key" />
          </Transition>
        </div>
      </div>
    </main>
    <div id="scrim" class="scrim" @click="toggle"></div>
    <Popover />
    <!-- The toaster: a layer of its own, mounted once so every screen reaches it
         through `lib/toast.ts`. -->
    <Toast />
    <!-- A PERGUNTA DA CASA: the "sim ou não" drawn by the product instead of the
         browser's box — `lib/confirm.ts` is the door, and this is the only place
         that mounts it. -->
    <ConfirmDialog />
    <!-- O LEITOR DO COFRE: a layer over the screen that is up, mounted once. -->
    <StrongboxViewer v-if="viewer.file" />
  </template>
  <!-- A PASTA vem ANTES de tudo: sem ela não há admin, não há tabela, não há
       nada — e é por isso que `session.folder` é conferido ANTES de
       `session.first` abaixo. -->
  <FolderView v-else-if="!signedIn && session.ready && session.folder" />
  <!-- A PRIMEIRA SUBIDA vem ANTES da entrada, e as duas são o mesmo `else`: uma
       pasta sem administrador não tem credencial nenhuma para conferir. -->
  <SetupView v-else-if="!signedIn && session.ready && session.first" />
  <LoginView v-else-if="!signedIn && session.ready" />
</template>
