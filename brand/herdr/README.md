# herdr: o tema do Redemoinho no Herdr

O Herdr é um multiplexer de terminal de terceiro e esta pasta é o contrato visual dele como
consumidor da marca. Ele **não** é fonte de cor, tipo ou ícone: os valores continuam em
`../tokens.json`, o símbolo em `../redemoinho.svg` e o tema é gerado por `../make_theme.py`.
O que o Herdr consome é um fragmento TOML em `brand/dist/herdr/redemoinho.toml`.

O Herdr não tem tema drop-in. As cores vivem em `[theme]` no `~/.config/herdr/config.toml`, então
`../install_herdr.py` mescla um bloco gerenciado no arquivo existente. `[keys]`, `[ui]`, atalhos,
layout e comentários fora do tema são do Herdr e da pessoa; o instalador não os toca. O layout da
tela principal é uma sugestão separada, em `ui.toml` (opt-in), e não entra no fragmento de cor.

## O que o Herdr consome

O fragmento gerado tem quatro tabelas:

- `[theme]` com `name = "catppuccin"` — é o nome do preset base que o Herdr espera; a identidade
  está nos papéis de `[theme.custom]`, não no nome;
- `[theme.custom]` — o escuro da marca, superfície padrão (R4);
- `[theme.custom.dark]` — o mesmo escuro, para o Herdr escolher quando o modo do sistema é escuro;
- `[theme.custom.light]` — o claro de compatibilidade, usado só com `auto_switch`.

Os 19 papéis de `HERDR_ROLES` cobrem superfície, sidebar, texto, estado e sintaxe. O fragmento não
tem `[ui]`: tipografia e layout não entram por ele. O perfil de tela principal é um arquivo à
parte, `ui.toml`, e o instalador preserva o `[ui]` que já existe.

### Sidebar e superfície

| papel do Herdr | fonte no `tokens.json` | escuro | claro |
|---|---|---|---|
| `panel_bg` | `theme.<modo>.surface` | `#102a3a` | `#ffffff` |
| `sidebar_bg` | `theme.<modo>.bg` | `#08161f` | `#f3f8fb` |
| `active_row_bg` | `theme.<modo>.active` | `#1b4156` | `#dcebf4` |
| `selection_bg` | `theme.<modo>.primary` | `#1d5f8a` | `#1d5f8a` |
| `surface0` | `theme.<modo>.surface` | `#102a3a` | `#ffffff` |
| `surface1` | `theme.<modo>.track` | `#1c3b4d` | `#dbe6ee` |
| `surface_dim` | `theme.<modo>.hover` | `#143344` | `#e9f1f6` |
| `overlay0` | `theme.<modo>.line` | `#274b60` | `#cfdde6` |
| `overlay1` | `theme.<modo>.muted` | `#94aebf` | `#546874` |
| `text` | `theme.<modo>.text` | `#e6f3fa` | `#0f2230` |
| `subtext0` | `theme.<modo>.muted` | `#94aebf` | `#546874` |

### Acento, estado e sintaxe

| papel do Herdr | fonte no `tokens.json` | escuro | claro |
|---|---|---|---|
| `accent` | `theme.<modo>.accent` | `#8fd0f0` | `#1d5f8a` |
| `green` | `theme.<modo>.ok` | `#4ade80` | `#15803d` |
| `yellow` | `theme.<modo>.warn` | `#fbbf24` | `#b45309` |
| `red` | `theme.<modo>.bad` | `#f87171` | `#b91c1c` |
| `blue` | escuro: `terminal.ansi[4]`; claro: `theme.primary` | `#6fb3d9` | `#1d5f8a` |
| `teal` | escuro: `terminal.ansi[6]`; claro: `palette.teal` | `#7fd1d9` | `#18646a` |
| `mauve` | escuro: `terminal.ansi[13]`; claro: `terminal.ansi[5]` | `#d4b0e0` | `#c39bd3` |
| `peach` | escuro: `terminal.ansi[11]`; claro: `theme.warn` | `#f2cd7a` | `#b45309` |

Os valores acima são os atuais de `tokens.json`; se a fonte mudar, o gerador muda o fragmento e a
tabela é atualizada junto. Não se escolhe hex aqui.

## Filosofia → decisão visual

O Herdr é de customização (a visão deles é "no two Herdr look alike"); o tema do Redemoinho não é
um preset de estoque. As premissas valem nesta ordem e cada uma vira uma decisão concreta:

| premissa | decisão visual | onde |
|---|---|---|
| 1. Segurança | estado discreto, sem ruído decorativo; sem som, sem scrollbar decorativa e estado por glifo, não só por cor | `pane_scrollbars = false`, `status_indicators = "symbols"`, `[ui.sound] enabled = false` |
| 2. Autonomia | o perfil é sugestão; a pessoa escolhe o que mescla e mantém o que já tem | `ui.toml` opt-in; `[ui]` continua dela e o instalador não o toca |
| 3. Identidade visual | navy/mono/escuro, silencioso; a cor vem de `tokens.json`, não de hex local | `[theme.custom]` gerado; `name` base é do Herdr |
| 4. Automação | determinístico: arquivo estático, TOML válido, teste de chaves e `--check` | `../tests/test_herdr_identity.py`; `../install_herdr.py --check` |

O perfil não muda a cor: `ui.toml` só tem layout. O `[theme]` continua vindo de `../tokens.json` e
os 19 papéis seguem sendo os mesmos.

## Perfil de tela principal (opt-in)

`ui.toml` é um fragmento TOML de `[ui]`: sidebar à esquerda com spaces e tarefas, linhas mínimas,
sem barra de abas quando só há uma aba, estado por glifo e sem som. A sidebar abre expandida para
spaces e tarefas aparecerem à esquerda e continua colapsável: `sidebar_collapsed_mode = "compact"`
transforma o painel num rail estreito quando a pessoa quiser. É a sugestão de tela principal do
Redemoinho, não uma imposição: o Herdr é da pessoa e `[ui]` é dela.

### Sidebar: spaces e tarefas

A linha de cada space é desenhada pelo Herdr em `[ui.sidebar.spaces]` e usa campos que ele já
conhece:

| linha | campos | o que mostra |
|---|---|---|
| 1 | `state_icon`, `workspace` | estado por glifo e nome do space |
| 2 | `branch`, `git_status` | branch e estado do git |
| 3 | `$next`, `$tasks` | próximo item e itens abertos do `a lista de pendencias` |

`$next` e `$tasks` não são campos do Herdr: são tokens publicados pelo workspace
(`workspace report-metadata`, `--source redemoinho.tasks`). Sem publicação, ficam vazios e não
quebram a sidebar. Quando o workspace passar a publicar `$task` e `$desc` (tarefa em foco e
descrição), a linha `["$task", "$desc"]` pode ser acrescentada; até lá, os dois tokens ficam
vazios.

### Centro e direita

O layout de panes é do Herdr, não do tema: `ui.toml` não cria painel, não divide terminal e não sobe
agente. A convenção de uso do Redemoinho é o agente principal (`claude`, `opencode` ou `codex`) no
centro do space e os subagentes em splits à direita, abertos pela pessoa quando precisar. A sidebar
continua à esquerda, mostrando spaces e tarefas; ela não é uma UI do workspace nem um segundo painel
de agentes.

### Como adotar

Não há merge automático de `[ui]` nesta fatia. Para adotar:

1. leia `ui.toml` e escolha as chaves que fazem sentido;
2. mescle só essas chaves no `[ui]` do seu `~/.config/herdr/config.toml`, preservando o que já
   existe (o arquivo do tema é a fonte; o seu config continua sendo seu);
3. valide com `herdr config check`;
4. recarregue com `herdr server reload-config`.

As três linhas de `[ui.sidebar.spaces]` ficam assim no seu config:

```toml
[ui.sidebar.spaces]
row_gap = 0
rows = [["state_icon", "workspace"], ["branch", "git_status"], ["$next", "$tasks"]]
```

O `../install_herdr.py` continua aplicando só `[theme*]`; ele não escreve `[ui]` e não sobrescreve
escolha da pessoa. Um `--ui` futuro, se existir, só pode acrescentar o que falta, nunca trocar um
valor que já está lá.

## Como aplicar

Da raiz do repo:

```sh
# 1. gera o fragmento (e o resto de brand/dist/)
python3 brand/make_theme.py
# ou: make -C brand generate

# 2. revisa o config final sem escrever nada
python3 brand/install_herdr.py \
    --fragment brand/dist/herdr/redemoinho.toml \
    --target ~/.config/herdr/config.toml --dry-run

# 3. aplica; se o arquivo já existir, deixa backup .bak-redemoinho
python3 brand/install_herdr.py \
    --fragment brand/dist/herdr/redemoinho.toml \
    --target ~/.config/herdr/config.toml

# 4. recarrega o Herdr
herdr server reload-config

# 5. contrato determinístico: 0 = aplicado; 1 = falta ou difere
python3 brand/install_herdr.py \
    --fragment brand/dist/herdr/redemoinho.toml \
    --target ~/.config/herdr/config.toml --check
```

O `redemoinho-theme` dos dotfiles faz a sequência acima. Rodar `install_herdr.py` direto serve para
revisar ou para conferir uma máquina sem aplicar o resto do desktop.

O bloco acima aplica só `[theme*]`. O perfil de `ui.toml` é opt-in e não passa por esse comando:
mescle à mão no seu config (seção anterior) e rode `herdr config check` antes de recarregar.

O merge troca o bloco entre `# >>> redemoinho herdr >>>` e `# <<< redemoinho herdr <<<`, remove as
tabelas `[theme*]` e as chaves `theme.*` antigas e mantém o resto do arquivo. Se o resultado já for
igual ao atual, não escreve nem cria backup. `--dry-run` imprime o arquivo final e nunca escreve;
`--check` não cria o destino e falha com `falta` ou `difere`.

## O que é do Herdr e o que é do Redemoinho

| item | dono | regra |
|---|---|---|
| paleta, papéis de sidebar, acento e estado | Redemoinho | vêm de `../tokens.json`; não se inventa hex |
| `brand/dist/herdr/redemoinho.toml` | Redemoinho (gerado) | saída de `../make_theme.py`; não editar à mão (R11) |
| `../install_herdr.py`, `--dry-run`, `--check` e backup | Redemoinho | userland, destino em `$HOME` |
| `ui.toml` | Redemoinho (sugestão) | perfil de tela com spaces e tarefas à esquerda; a pessoa mescla e mantém o que quiser |
| `name = "catppuccin"` | Herdr | seletor do preset base do app; não é cor nem marca |
| `config.toml`, `[keys]`, `[ui]`, atalhos e layout | Herdr e a pessoa | o merge preserva; a marca não define |
| `herdr server reload-config` | Herdr | recarrega depois de aplicar |
| logo e ícone do app Herdr | Herdr | logo oficial de terceiro; não redesenhar nem recoloriar |
| símbolo Redemoinho (`../redemoinho.svg`) | Redemoinho | identidade própria; não é tema do Herdr |
| ícone do Herdr na Waybar | consumidor (`dotfiles/home/.config/waybar/herdr.svg`) | usa o `glow` da paleta; não é ativo da marca |

O ícone da barra é um artefato do consumidor, não um logo novo da marca. O `redemoinho.svg` e o
tema de ícones XDG (`brand/dist/icon-theme/Redemoinho/scalable/apps/redemoinho.svg`) continuam
sendo os ativos próprios; o tema do Herdr só pinta a interface que o app desenha.

## Determinismo e limites

- o mesmo fragmento e o mesmo `config.toml` de partida produzem os mesmos bytes; aplicar duas
  vezes não muda o segundo resultado;
- `merge` é idempotente e o fragmento não carrega data, hostname, caminho absoluto, `~` nem valor
  aleatório;
- `--check` é o contrato: mesma entrada, mesmo byte; `dist` velho ou destino ausente falha;
- nada aqui pede root, escreve em `/etc` ou `/usr`, ou copia para fora de `$HOME` (R8);
- o fragmento não define `[ui]`/`[keys]`; o perfil de `ui.toml` é um arquivo estático separado,
  sem merge automático. Se o Herdr mudar um nome de papel, o gerador é ajustado na fonte
  (`../make_theme.py`), não no arquivo instalado;
- `ui.toml` é estático: não carrega data, hostname, caminho absoluto, `~` nem valor aleatório, e o
  teste confere TOML válido com chaves conhecidas do Herdr; as linhas de space usam só campos do
  Herdr (`state_icon`, `workspace`, `branch`, `git_status`) e tokens `$...` publicados pelo
  workspace;
- a variante mono de `brand/dist/mono/` não inclui o Herdr nesta rodada; o tema aplicado é o
  colorido.

## Prova

```sh
python3 -m unittest brand.tests.test_herdr_identity brand.tests.test_herdr brand.tests.test_manifest
```

`../tests/test_herdr_identity.py` confere que todo hex do fragmento existe em `tokens.json`, que
os papéis de sidebar e estado vêm dos tokens de tema, que a geração é repetível, que `ui.toml` é
TOML válido, só usa chaves conhecidas do Herdr (sem hex) e mostra spaces e tarefas nas linhas de
`[ui.sidebar.spaces]`, e que duas instalações com o mesmo config de partida dão o mesmo byte.
`../tests/test_herdr.py` cobre o merge e a CLI do instalador.
