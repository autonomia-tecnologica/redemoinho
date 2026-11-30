# herdr: o tema do Redemoinho no Herdr

O Herdr é um multiplexer de terminal de terceiro e esta pasta é o contrato visual dele como
consumidor da marca. Ele **não** é fonte de cor, tipo ou ícone: os valores continuam em
`../tokens.json`, o símbolo em `../redemoinho.svg` e o tema é gerado por `../make_theme.py`.
O que o Herdr consome é um fragmento TOML em `brand/dist/herdr/redemoinho.toml`.

O Herdr não tem tema drop-in. As cores vivem em `[theme]` no `~/.config/herdr/config.toml`, então
`../install_herdr.py` mescla um bloco gerenciado no arquivo existente. `[keys]`, `[ui]`, atalhos,
layout e comentários fora do tema são do Herdr e da pessoa; o instalador não os toca.

## O que o Herdr consome

O fragmento gerado tem quatro tabelas:

- `[theme]` com `name = "catppuccin"` — é o nome do preset base que o Herdr espera; a identidade
  está nos papéis de `[theme.custom]`, não no nome;
- `[theme.custom]` — o escuro da marca, superfície padrão (R4);
- `[theme.custom.dark]` — o mesmo escuro, para o Herdr escolher quando o modo do sistema é escuro;
- `[theme.custom.light]` — o claro de compatibilidade, usado só com `auto_switch`.

Os 19 papéis de `HERDR_ROLES` cobrem superfície, sidebar, texto, estado e sintaxe. O Herdr não
recebe tipografia nem layout daqui: o fragmento não tem `[ui]` e o instalador preserva o que já
existe.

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
- o fragmento não define `[ui]`/`[keys]`; se o Herdr mudar um nome de papel, o gerador é ajustado
  na fonte (`../make_theme.py`), não no arquivo instalado;
- a variante mono de `brand/dist/mono/` não inclui o Herdr nesta rodada; o tema aplicado é o
  colorido.

## Prova

```sh
python3 -m unittest brand.tests.test_herdr_identity brand.tests.test_manifest
```

`../tests/test_herdr_identity.py` confere que todo hex do fragmento existe em `tokens.json`, que
os papéis de sidebar e estado vêm dos tokens de tema, que a geração é repetível e que duas
instalações com o mesmo config de partida dão o mesmo byte. `../tests/test_herdr.py` cobre o merge
e a CLI do instalador.
