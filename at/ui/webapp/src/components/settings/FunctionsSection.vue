<script setup lang="ts">
// AS FUNÇÕES DO AT (): um interruptor por função, na seção "Funções do
// AT" de Configurações. A escrita passa pela porta de tabela que qualquer edição
// já passa (`/api/table/function`, ação `edit`): a permissão é `function:edit`,
// a linha vai ao histórico e a versão da pasta anda — nenhuma rota nova.
//
// O que a tela mostra depois é o que o SERVIDOR devolve (`/api/state`), nunca o
// que foi clicado: a barra só some ou volta quando a pasta disser que mudou.
import { ref } from "vue";
import { api, post } from "../../lib/api";
import { store, word, type FunctionRow } from "../../lib/store";
import { showError } from "../../lib/views";

// As quatro funções na ordem em que a tabela as semeia; cada uma leva a sua
// palavra (`function_*`), e o nome da chave é o da função.
const NAMES = ["library", "strongbox", "code", "harness"] as const;

const busy = ref<number | null>(null);

function rowOf(name: string): FunctionRow | undefined {
  return store.functions.find(item => item.function === name);
}

async function reload(): Promise<void> {
  const state = await api<{ functions?: FunctionRow[] }>("/api/state");
  if (Array.isArray(state.functions)) store.functions = state.functions;
}

async function toggle(row: FunctionRow): Promise<void> {
  if (busy.value !== null) return;
  busy.value = row.id;
  try {
    await post("/api/table/function", {
      action: "edit",
      id: row.id,
      set: { enabled: row.enabled ? "disabled" : "enabled" },
    });
    await reload();
  } catch (err) {
    showError(err as Error);
  } finally {
    busy.value = null;
  }
}
</script>

<template>
  <section class="block">
    <h2>{{ word("functions") }}</h2>
    <div class="block-body">
      <p class="pop-note">{{ word("functions_hint") }}</p>
      <div v-for="name in NAMES" :key="name" class="function-row">
        <span>{{ word(`function_${name}`) }}</span>
        <button v-if="rowOf(name)" type="button" class="switch" role="switch"
                :aria-label="word(`function_${name}`)"
                :class="{ on: rowOf(name)!.enabled }"
                :aria-checked="rowOf(name)!.enabled"
                :disabled="busy !== null"
                @click="toggle(rowOf(name)!)"></button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.function-row {
  display: flex; align-items: center; justify-content: space-between;
  gap: var(--space-3); padding: var(--space-2) 0;
}
</style>
