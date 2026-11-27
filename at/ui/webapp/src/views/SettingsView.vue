<script setup lang="ts">
// SettingsView — the Settings page of the administration: the minimum that
// configures it. The language the interface is drawn in, the look (the `at`
// theme, in its light and dark sides) and the people who may act.
//
// It writes no store for the PAGE half — the side is kept in localStorage, never
// the data. The people half (`PeopleView`) is the folder's: who may act, with
// which ceiling, is an adjustment of the folder.

import { ref, watchEffect } from "vue";
import { store, word } from "../lib/store";
import { setTrail } from "../lib/views";
import PeopleView from "../components/PeopleView.vue";
import DarkSideSection from "../components/settings/DarkSideSection.vue";

// AS ABAS, na ordem em que a tela se apresenta: o que a pasta é (o idioma), o
// que se vê (o tema e o lado) e quem age nela.
const TABS = ["general", "appearance", "people"] as const;

const tab = ref<(typeof TABS)[number]>("general");

watchEffect(() => setTrail(word("settings")));
</script>

<template>
  <div class="settings-page">
    <div class="tabs" role="tablist">
      <button v-for="name in TABS" :key="name" type="button" role="tab"
              class="tab" :class="{ on: tab === name }"
              :aria-selected="tab === name" @click="tab = name">{{ word(name) }}</button>
    </div>

    <div class="panel">
      <section v-if="tab === 'general'" class="block">
        <h2>{{ word("language") }}</h2>
        <div class="block-body">
          {{ store.lang }}<template v-if="store.origin"> ({{ store.origin }})</template>
        </div>
      </section>

      <!-- Aparência: o lado do tema `at` (claro, escuro ou o do sistema). -->
      <template v-if="tab === 'appearance'">
        <DarkSideSection />
      </template>

      <!-- PESSOAS: quem pode agir, com qual teto. O componente traz as duas seções
           (atores e papéis). -->
      <PeopleView v-if="tab === 'people'" />
    </div>
  </div>
</template>
