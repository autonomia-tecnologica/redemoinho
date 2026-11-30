# DESIGN — o visual do Atchi

O WebApp é a tela de administração do Atchi: auditoria, segredos (tabela `secret`),
atores e papéis, Cofre (leitura dos arquivos selados) e configurações mínimas
(idioma e o lado claro/escuro do tema `at`). Este documento registra o design
visual que o código já tem. A fonte da verdade é o código; cada valor citado
aponta o arquivo de onde vem. Caminhos relativos a `atchi/ui/webapp/`.

## Princípios

1. **Um sistema só, temas só de cor.** `assets/base.css` é a única folha de
   regras; um tema declara apenas `:root` (tokens). Tipo, espaço, movimento e
   medidas de controle são estrutura e moram em `base.css`; o tema decide luz,
   cor, fonte da família e raios.
2. **Claro e quieto.** Canvas gelo, cartão um degrau mais claro que o chão,
   borda fina carregando a superfície e sombra neutra quase nula.
3. **O violeta é detalhe.** A cor da marca aparece em marca, título, item
   aberto, botão primário e anel de foco, nunca numa superfície de leitura.
4. **Texto em três papéis, com contraste medido.** Todo texto é
   `--text-primary`, `--text-secondary` ou `--text-tertiary`; cor de estado
   tem um token próprio para texto (`--*-text`), separado do preenchimento.
5. **Peso máximo 600.** A escala de pesos é 400/500/600 (`--weight-*`).
6. **Componente sem valor visual.** `src/styles/app.css` só tem
   `#app { display: contents; }`; os `.vue` usam classes de `base.css`.

## Temas

Registro: `assets/themes.jsonl`, com um único tema, `at` (lado claro e
escuro). A troca é feita por `src/lib/theme.ts`: preferência do navegador
(`at.theme`, `at.dark`, estados `system`/`light`/`dark`), servida por
`/theme.css?theme=<id>&dark`; a barra do sistema recebe `--surface-canvas`.
Os temas `console`, `paper` e `tipography` saíram com o escopo de administração.

### Cor (`at.css` → `at-dark.css`)

| Token | `at` | `at-dark` |
|---|---|---|
| `--surface-canvas` | `#f6f1ff` | `#1f1233` |
| `--surface-card` | `#ffffff` | `#2b1a4a` |
| `--surface-raised` | `#f1ebfc` | `#2f1656` |
| `--surface-sunken` | `#ebe3f8` | `#170c2a` |
| `--text-primary` | `--neutral-900` `#1a1a1a` | `--neutral-50` `#ffffff` |
| `--text-secondary` | `--neutral-700` `#3d3650` | `--neutral-300` `#9ca3af` |
| `--text-tertiary` | `--neutral-600` `#5f6672` | `--neutral-400` `#a59bc6` |
| `--border-subtle` | `#efeaf8` | `#241a3c` |
| `--border-default` | `#d9cdf0` | `#3b2960` |
| `--border-control` | `#6f7685` | `#9ca3af` |
| `--row-hover` | `#f3eefc` | `#261c40` |
| `--accent` (= `--accent-600`) | `#7b39ec` | `#a476ff` |
| `--accent-hover` / `--accent-active` | `#5f25c0` / `#4c1d95` | `#bda6fa` / `#d6c6fc` |
| `--accent-ink` | `#ffffff` | `#180f2b` |
| `--accent-ring` | `rgb(123 57 236 / 35%)` | `rgb(164 118 255 / 35%)` |
| `--accent-graphic` (barra/anel, nunca texto) | `#7b39ec` | `#7b39ec` |
| `--success` / `-soft` / `-text` | `#16a34a` / `#ecfdf3` / `#15803d` | `#34d399` / `#0f2a20` / = fill |
| `--warning` / `-soft` / `-text` | `#d97706` / `#fffaeb` / `#b45309` | `#fbbf24` / `#2e2410` / = fill |
| `--danger` / `-soft` / `-text` | `#dc2626` / `#fef2f2` / `#b91c1c` | `#f87171` / `#2e1414` / = fill |
| `--info` / `-soft` / `-text` | `#2563eb` / `#eff4ff` / `#1d4ed8` | `#60a5fa` / `#10233e` / = fill |
| `--nav-bg` | `#faf8ff` | `#08050f` |
| `--nav-item-on-bg` / `-on-ink` | `--accent-50` / `--accent-700` | `rgb(164 118 255 / 18%)` / `#ffffff` |

Os dois lados também declaram as escalas completas `--neutral-50…950` e
`--accent-50…800` (sem 400), `--scrollbar-thumb(-hover)`, `--danger-ink`,
`--danger-hover` (`color-mix` de `--danger` com preto) e `--shadow-rgb`. A logo
vem de `--brand-logo`: `AT_LogoPrincipal_2.svg` (tinta escura) no claro,
`AT_LogoPrincipal_1.svg` (tinta branca) no escuro.

### Tipografia

- Família: `--font-sans: "Nunito Sans", system-ui, …` (`at.css`, `at-dark.css`);
  `--font-mono: ui-monospace, SFMono-Regular, …` (`base.css`); `--font-display`
  não é declarado por nenhum tema e cai em `--font-sans` (`base.css`, título de
  página).
- Faces hospedadas (`vendor/manifest.json`, `@font-face` em `base.css`): Nunito
  Sans 400 e 600, ambas `font-display: block` e esperadas no boot por
  `src/lib/fonts.ts`. Não há face 500, 700 nem 800: o navegador responde 500
  com a face 400, e 700/800 com a 600.
- Escala (`base.css`): `--type-caption` 12px, `--type-body-sm` 13px,
  `--type-body` 14px, `--type-body-lg` 16px, `--type-title` 16px,
  `--type-page` 20px, `--type-display` 28px. Entrelinha `--leading-normal` 1.55
  e `--leading-tight` 1.25; `--weight-medium` 500, `--weight-semibold` 600;
  `--letter-tight` -0.01em.

### Espaço, raio, sombra, movimento

- Espaço (`base.css`): `--space-0_5` 2px, `-1` 4, `-2` 8, `-3` 12, `-4` 16,
  `-5` 20, `-6` 24, `-8` 32, `-10` 40, `-12` 48, `-16` 64 (px).
- Raio: `--r-sm` 8px, `--r-md` 14px, `--r-lg` 20px (iguais nos dois lados do
  `at`); `--r-full` 999px em `base.css`.
- Sombra: uma tríade por tema, `--shadow-rgb` (`26 16 46` no claro, `0 0 0` no
  escuro); `--shadow-e1` `0 2px 8px` a 8%/40%, `--shadow-e2` `0 12px 32px` a
  16%/60%; `--nav-edge` para o painel.
- Movimento: `--dur-1…4` (80/120/180/240ms), `--ease-enter`, `--ease-exit`,
  `--ease-move`; `prefers-reduced-motion` zera animações e transições (`base.css`,
  no fim). Não há mais preferência de movimento no WebApp.
- Controles e layout: `--control-h` 36px (`-sm` 28, `-lg` 44), `--focus-ring`
  (folga em `--surface-card` mais anel `--accent-ring`), `--nav-w` 272px,
  `--header-h` 56px, `--page-max` 1200px, `--measure` 70ch, `--pop-min-w` 190px e
  `--pop-max-h` 320px (o menu de um controle). Toque (`pointer: coarse`) sobe
  `--control-h` para 44px.
- Densidade: os `--density-*` (padding de célula e de cartão) são tokens de
  estrutura em `:root`. Não há mais seletor de modo compacto.

## Ícones

- Conjunto: traços do **Iconoir** 7.12.1 (MIT), estilo *regular*: 24×24,
  `stroke-width="1.5"`, `stroke="currentColor"`, sem preenchimento. A licença
  está registrada em `atchi/vendor/licenses/manifest.json` (`iconoir`).
- Moram em `assets/icons/at2-*.svg`: navegação (`at2-nav-menu`, `-close`,
  `-back`, `-filter`, `-settings`, `-strongbox`, `-tables`), `at2-caret`.
- Desenho: `base.css` (seção "icons") pinta um `::before` com
  `background-color: currentColor` e `mask-image: var(--i)`. O ícone herda a
  cor do texto e mede `1.15em`; `--icon-sm/md/lg` (12/14/30px) cobrem as
  exceções. Marca: `--brand-mark` (`symbol.svg`) e `--brand-logo`.

## Componentes base do admin

Todos são classes de `base.css` usadas pelos `.vue` de `src/components`.

- **Tabela** (`TableView.vue`, `table.grid`): fundo `--surface-card`, borda
  `--border-subtle`, raio `--r-lg`; célula `--cell-pad-y`/`--density-cell-pad`;
  hover `--row-hover`; coluna de id em `--text-tertiary` com números tabulares.
  Serve às telas de Auditoria, Segredos, Atores e Papéis (`KindView.vue`,
  `PeopleView.vue`).
- **Botões** (`.btn`): primário `--accent` sobre `--accent-ink`, raio `--r-sm`,
  altura `--control-h`, peso semibold, `--shadow-e1`, com hover/active pela
  rampa do accent. Há `.btn.danger` (`--danger`/`--danger-ink`), `.btn-quiet`
  (`--surface-card` com borda `--border-control`), `.btn-ghost`, `.btn-sm` e
  `.btn-lg`.
- **Formulário** (`.input`, `.form`, `FieldEditor.vue`): altura `--control-h`,
  fundo `--surface-canvas`, borda `--border-control`, placeholder
  `--text-tertiary`. O foco é um só para todo elemento interativo
  (`:focus-visible` → `--focus-ring`).
- **Sidebar** (`Sidebar.vue`, `nav`): painel sobreposto e fixo, `--nav-w`,
  `--nav-bg`, sombra `--nav-edge` quando aberto; texto `--nav-ink-1…3`; item
  aberto em `--nav-item-on-bg`/`-on-ink` com barra `--nav-item-on-edge`. Tem
  duas dobras (Tabelas, com Auditoria e Segredos; Cofre) e Configurações no rodapé.
- **Pops** (`Popover.vue`, `src/components/pops/*`, `.pop`): `--surface-card`,
  `--border-subtle`, `--r-md`, `--pop-pad`, `--shadow-e1`, largura mínima
  `--pop-min-w` e altura máxima `--pop-max-h`; opção em hover `--surface-raised`,
  selecionada em `--accent`.
- **Diálogo** (`ConfirmDialog.vue`, `.dialog`): `--surface-card`, `--r-lg`,
  `--shadow-e2`, `--dialog-pad`, largura `min(640px, 100vw − 2 × --space-8)`
  (um literal, sem token); erro em `--danger-text`.
- **Toast** (`Toast.vue`, `.toast`): `--surface-card`, `--r-lg`, `--shadow-e2`,
  `--toast-pad`, vida `--toast-life` (5000ms).
- **Configurações** (`SettingsView.vue`): três abas (idioma, aparência com o
  lado do tema, atores e papéis), no padrão `.tabs`/`.tab`.

## Regras

- Cor, raio, sombra e fonte entram **só por token** (`var(--…)`). Componente
  não declara cor: não há hex nem `rgb()` em `src/**/*.vue|ts`. Os dois
  `<style scoped>` que restam (`FolderView.vue`, `DesignView.vue`) usam só
  `--space-*` ou nenhum valor visual.
- Texto visível vem do i18n: os templates usam `word(key)`
  (`src/lib/store.ts`), `label()` e afins, sem frase literal.
- Texto nunca usa cor de borda nem `--accent-graphic`; sobre `-soft` usa `-text`.
- Tema novo só redefine `:root`; uma regra nova vai para `base.css`.
- Especimes: `/design` (`DesignView.vue`) mostra tokens e componentes no tema
  e lado em uso. É interna: tem endereço e nenhuma linha no painel.

## Dívidas

Resolvidas nesta passada:

- Silkscreen e UnifrakturMaguntia saíram: `@font-face`, `vendor/` (fontes e
  licenças) e a espera do boot.
- `src/lib/fonts.ts` pedia Nunito Sans 700 e 800, sem face: removidos.
- `assets/icons/at-*.svg` (sem o prefixo `at2-`) eram órfãos: removidos, junto
  com os `at2-*` das telas que saíram.
- `--control-track`, `--switch-knob` e `--accent-soft` saíram dos dois temas:
  nada os lia depois que `.switch` saiu.
- `.switch` (36×20px) saiu com as configurações que o usavam; os px de
  `base.css` com token exato (4px, 2px, 24px) passaram a usar `--space-*`, e o
  `.pop` (190px, 320px) ganhou os tokens `--pop-min-w` e `--pop-max-h`.
- A descrição do `at` em `assets/themes.jsonl` dizia "barra lateral violeta
  sólido", e `at.css` define o painel `--nav-bg: #faf8ff`. Corrigida.

Ficaram:

- **Peso 500 sem face própria.** `--weight-medium` cai na face 400.
  Precisa de um arquivo `vendor/` (Nunito Sans 500) ou de deixar de usar 500.
- **Resíduo de CSS.** A poda de `base.css` remove só o que não aparece como
  palavra no código; seletores com nomes comuns de telas antigas (`.card`,
  `.cards`, `.section`) ainda podem sobrar. Revisão à mão.
- **Px sem token.** Bordas de 1–2px, raios de 4–6px, a altura de 44px do toque e
  o `min(640px, …)` do diálogo não têm token equivalente. Ficam como estão até
  que um token seja decidido.
- **`--density-*`** continua em `:root` sem um seletor que o mude.
- **Licenças de backend.** `atchi/vendor/licenses/manifest.json` (fora deste
  escopo, não editado) não lista Silkscreen nem UnifrakturMaguntia, então nada
  sobra nele por causa desta limpeza. Lista `iconoir`, `font-nunito-sans`,
  `marked` e `vue`, todos ainda usados.
