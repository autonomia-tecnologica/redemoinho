<script setup lang="ts">
// Sidebar — the panel of the administration: the tables it is for (the audit and
// the secrets), the sealed files (Cofre), and Settings at the foot.
//
// The panel's folds ARE its sections, and a fold only opens and closes its
// tree. What the rows open is `open()` (`views.ts`): one page at a time.
//
// The mark on the open line is of what the VIEW IS (`isCurrent`), so a new page
// does not need to know a mark exists.

import { computed, onMounted, onUnmounted, ref } from "vue";
import { store, word } from "../lib/store";
import { SETTINGS_KEY, isCurrent, open, countOf } from "../lib/views";
import { byName } from "../lib/order";
import { toggleNav } from "../lib/nav";
import { ADMIN_TABLES } from "../lib/admin";
import Foldable from "./Foldable.vue";
import StrongboxTree from "./StrongboxTree.vue";

const foot = ref<HTMLElement | null>(null);
let footWatcher: ResizeObserver | null = null;

// THE TABLES OF THE PANEL: the admin's two (`admin.ts`), in the order the store
// names them, alphabetical by the name the panel prints (order.ts).
const kinds = computed(() =>
  store.tables
    .filter(kind => ADMIN_TABLES.includes(kind.key))
    .sort((a, b) => byName(a.label, b.label)),
);

function openKind(key: string): void {
  open(key, null);
}

function openSettings(): void {
  open(SETTINGS_KEY, null);
}

// `--foot-space` is the foot's real height, read off the box and written where the
// list's padding reads it (`base.css`) — on mount, and on every resize the foot's
// own box reports. A row added or taken away changes it; a guess would go stale.
function syncFootSpace(): void {
  if (foot.value) {
    document.documentElement.style.setProperty("--foot-space", `${foot.value.offsetHeight}px`);
  }
}

onMounted(() => {
  syncFootSpace();
  if (foot.value) {
    footWatcher = new ResizeObserver(syncFootSpace);
    footWatcher.observe(foot.value);
  }
});

onUnmounted(() => {
  footWatcher?.disconnect();
});
</script>

<template>
  <!-- THE LIST — what scrolls. `#kinds` is the scroller's own box (`base.css`),
       and the foot below is NOT part of it. -->
  <div id="kinds">
    <Foldable id="tables" group="side" :label="word('tables')" box-class="kinds">
      <button v-for="kind in kinds" :key="kind.key" type="button"
              :data-view="kind.key" :class="{ on: isCurrent(kind.key) }"
              @click="openKind(kind.key)">
        <span>{{ kind.label }}</span>
        <!-- The number of the view on screen is what its FILTER leaves; the
             others carry the store's total. -->
        <span class="n">{{ countOf(kind.key, kind.count) }}</span>
      </button>
    </Foldable>
    <!-- O COFRE: the list of what was sealed. A file opens over WHATEVER screen is
         up (`StrongboxViewer`). -->
    <Foldable id="strongbox" group="side" :label="word('strongbox')" box-class="branch">
      <StrongboxTree />
    </Foldable>
  </div>
  <!-- THE FOOT — the buttons that are ALWAYS on screen, with the list scrolling
       BEHIND them. It floats over the list (the box is out of the flow in
       `base.css`), so a long list passes under it instead of pushing it away. -->
  <div class="side-foot" ref="foot">
    <hr class="sep">
    <button type="button" class="file" :data-view="SETTINGS_KEY"
            :class="{ on: isCurrent(SETTINGS_KEY) }" @click="openSettings">
      <span>{{ word("settings") }}</span>
    </button>
    <!-- THE PANEL'S OWN CLOSE, from the INSIDE — reached without a hand leaving
         the panel that is already open. -->
    <hr class="sep">
    <button class="file nav-toggle" type="button" @click="toggleNav">
      <span>{{ word("collapse_menu") }}</span>
    </button>
  </div>
</template>
