# Luna: sistema de design da Redemoinho

Sistema de design da rede Redemoinho. Escopo: portal, apps Android, Sway, terminal, Firefox, Dolphin
e aplicações futuras. O Lauda fica fora: é um editor de texto, tem tipografia própria e é a única
superfície com tema claro.

Base: paleta navy/moon, tipografia do sistema, grade de 4, um acento azul e um glow para foco.

## Regras gerais

1. A superfície é navy escuro; fora o Lauda, o Redemoinho não tem variante clara de identidade.
2. Um acento por tela: azul/glow para ação e foco; navy, steel e moon no resto.
3. Sem gradiente na interface, sem sombra em cartão, sem borda acima de 1 px, sem cápsula onde
   retângulo arredondado resolve.
4. Hierarquia por peso e espaço: display 24, corpo 15, apoio 13.
5. A espiral é a marca: só navy/moon, sem rotação, deformação ou cor extra.
6. Texto ≥ 4,5:1; foco visível; alvo ≥ 48 dp; estado nunca só por cor.

## Marca

- Símbolo: dois braços de espiral de Arquimedes, um girado 180° do outro, enganchados sem se tocar.
  Fonte: `redemoinho.svg`. Regra de grade, zona segura e traço: `README.md` desta pasta.
- Cores do ícone: só `navy` e `moon`. O ícone não usa acento.
- Área de respiro: pelo menos 1/4 do lado do símbolo em volta, sem texto encostado.
- Usos: ícone de app, conta Android, favicon, marca d'água de papel de parede, cabeçalho de login.
- Proibido: girar, deformar, contornar com outra cor, pôr em gradiente, usar a espiral como botão.

## Cor

### Rampas

| rampa | 950 | 900 | 800 | 700 | 600 | 500 | 400 | 300 | 200 | 100 | 50 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| navy | `#04121f` | `#061b31` | `#0b2438` | `#10304b` | `#16405f` | `#1d5277` | nenhum | nenhum | nenhum | nenhum | nenhum |
| steel | nenhum | nenhum | nenhum | nenhum | `#36566b` | `#45677e` | `#5b7c93` | `#7f9cae` | `#a9c0cd` | `#cbdbe5` | `#e6eff5` |
| moon | nenhum | nenhum | nenhum | nenhum | nenhum | nenhum | nenhum | `#cfe6f2` | `#e6f3fa` | `#eef7fc` | `#f7fbfd` |
| blue | nenhum | nenhum | nenhum | `#164b6e` | `#1d5f8a` | `#2a7fb0` | `#4a9ac8` | nenhum | nenhum | nenhum | nenhum |
| glow | nenhum | nenhum | nenhum | nenhum | nenhum | nenhum | `#5fb6e0` | `#8fd0f0` | `#b9e4f7` | nenhum | nenhum |
| teal | nenhum | nenhum | nenhum | `#124f54` | `#18646a` | `#2a7f86` | nenhum | nenhum | nenhum | nenhum | nenhum |

`navy` é a cor da marca; `moon` é o texto; `steel` é apoio; `blue` é ação; `glow` é foco e brilho;
`teal` é a segunda família fria, só para variedade de ícone/fallback, nunca como acento de tela.

### Papéis semânticos

| papel | escuro |
|---|---|
| fundo | `#08161f` |
| superfície (cartão, barra, menu) | `#102a3a` |
| superfície elevada | `#143344` |
| texto | `#e6f3fa` |
| texto de apoio | `#94aebf` |
| linha | `#274b60` |
| trilho | `#1c3b4d` |
| realce | `#143344` |
| ativo | `#1b4156` |
| acento (texto/foco) | `#8fd0f0` |
| ação (botão) | `#1d5f8a` |
| texto da ação | `#e6f3fa` |
| ok | `#4ade80` |
| aviso | `#fbbf24` |
| ruim | `#f87171` |

### Proporção

Numa tela, ~60% navy/superfície, ~30% lua/aço (texto e linhas), ~10% azul/glow. Verde, âmbar e
vermelho só aparecem quando são dado (estado, barra, alerta), nunca como decoração.

### Contraste medido

| combinação | razão |
|---|---|
| texto no fundo escuro | 16,2:1 |
| apoio no fundo escuro | 7,9:1 |
| acento no fundo escuro | 10,9:1 |
| moon no navy da marca | 12,0:1 |
| glow no navy da marca | 8,1:1 |

## Tipografia

A suíte não embarca Google Sans: a família não é FOSS. Linux/desktop (portal, terminal, GTK, Sway)
é monoespaçado; Android é Google Sans, e sem ela cai no sans do aparelho (Roboto/SamsungOne). No
Lauda, a UI sans e os controles (rótulos, botões, campos) usam Google Sans; o serif editorial dos
itens de menu/intro e o conteúdo do editor seguem Source Serif 4/Inter/JetBrains Mono (as três OFL
embarcadas). Os tokens `type.linux` e `type.android` são a fonte da verdade.

```
Linux:   "Hack Nerd Font Mono", "Noto Sans Mono", monospace
Android: "Google Sans", Roboto, sans-serif
Lauda:   Source Serif 4 / Inter / JetBrains Mono (conteúdo do editor, OFL embarcadas)
```

| papel | tamanho/peso | entrelinha | uso |
|---|---|---|---|
| caption | 13 / 400 | 1,4 | apoio, "visto há", rodapé |
| label | 12 / 600, caixa alta, tracking 0,08 em | 1,2 | rótulo de métrica, seção |
| body | 15 / 400 | 1,5 | texto corrido, botão secundário |
| base | 16 / 400 | 1,4 | corpo do portal e da WebView |
| title | 17 / 500 | 1,3 | nome do app, nome da máquina |
| state | 13 / 500 | 1,2 | estado com ponto colorido |
| button | 15 / 500 | 1 | ação |
| heading | 20 / 600 | 1,25 | título de diálogo, login |
| metric | 22 / 500 | 1,1 | número de métrica (tabular) |
| display | 24 / 600 | 1,2 | título da tela |
| hero | 34 / 600 | 1,1 | capa/splash, uso raro |

Regras:

- Nada de 700 no texto de interface. O peso máximo é 600.
- Título de seção é caixa alta com tracking; nunca frase longa em caixa alta.
- Números de métrica usam `tnum`/`font-feature-settings: "tnum"` para não dançar.
- Aumento de fonte do sistema: layout em sp/rem, sem altura fixa que corte texto.

## Espaço e forma

- Base 4. Escala: `2, 4, 8, 12, 16, 20, 24, 32, 40, 48, 64`.
- Margem de tela: 20 em celular, 24 no desktop; WebView/portal: 16–20, largura máxima 560.
- Raio: 6 barra, 8 item pequeno, 12 controle (botão, campo, linha de lista), 16 cartão, 24 folha,
  999 só para ponto/avatar.
- Borda: 1 px. Cartão usa borda, não sombra.
- Sombra: só flutuante (menu, popover, toast): `0 1px 2px rgba(4,18,31,.24)`, no escuro some.
- Foco: anel de 2 px no acento + halo de 4 px em glow a 35%, offset 2. Nunca `outline: none` sem
  substituto.
- Alvo de toque: 48 × 48 mínimo; em lista, a linha inteira é o alvo.

## Movimento

- 120 ms para micro (hover, ripple), 180 ms para padrão, 240 ms para folha/diálogo.
- Curva `cubic-bezier(.2,.8,.2,1)`; nada de bounce.
- `prefers-reduced-motion`: corta para 0–80 ms e remove deslocamento.
- A barra de métrica anima no máximo uma vez ao abrir; não fica pulsando.

## Componentes

**Botão primário**: fundo `ação`, texto `moon`, raio 12, altura 48, padding 16, 15/500; hover
`blue-bright`; pressionado `blue` 700; desabilitado 45%. Um por tela.

**Botão secundário**: fundo `superfície`, borda 1 px `linha`, texto `acento`; hover `realce`.

**Botão fantasma**: sem fundo, texto `acento`; só em barras e diálogos.

**Cartão**: `superfície`, raio 16, borda 1 px `linha`, padding 16, sem sombra. Título 17/500,
apoio 13/400.

**Linha de lista**: altura 60, raio 12, padding 8/12, ícone 40 (raio 10), nome 17/500, apoio 13/400,
gap 12; hover `realce`, ativo `ativo`.

**Campo**: altura 48 (52 no portal), raio 12, borda 1 px `linha`, fundo `superfície`, 16/400;
placeholder `apoio`; foco borda `acento` + anel.

**Barra de métrica**: trilho 6 px `trilho`, preenchimento 6 px na cor do estado, raio 3.

**Estado**: ponto de 8 px + texto 13/500 na cor do estado. Sempre texto junto: cor não é o único
sinal.

**Diálogo/folha**: `superfície` elevada, raio 24, padding 24, scrim navy a 60%, título 20/600.

**Vazio**: título 17/500, apoio 15/400 `apoio`, centralizado, 48 de respiro no topo.

## Tela principal mínima

Vale para as superfícies principais (Herdr, desktop (Sway) e launcher Android). A tela mostra busca,
estado e o essencial; o resto vive em plugin, menu, comando ou app drawer. Não há painel, widget nem
grade de ícones fixa. Painel sob demanda abre quando é pedido e não é a tela principal. A regra dura é
a R16; esta seção diz como ela vira desenho, sem valor novo: a fonte continua `tokens.json`.

| premissa | decisão visual |
|---|---|
| **Segurança** | O estado é discreto: ponto de 8 px com texto `state`, sobre a superfície padrão, sem painel, número grande ou ruído decorativo. O que não é essencial não ocupa a tela. |
| **Autonomia** | A pessoa escolhe o que fica à mão; o sistema sugere no máximo o essencial (busca e estado). Favorito, atalho e plugin entram por escolha dela, não por padrão. |
| **Identidade** | Fundo navy escuro, texto moon, apoio steel e um acento azul/glow só para foco e ação; mono no Linux e Google Sans no Android, como em `tokens.json`. Sem gradiente, sombra, cor extra ou decoração. |
| **Automação** | A mesma composição em todas as superfícies: busca, estado e o essencial, sempre na mesma ordem. Nada de carrossel, widget animado ou conteúdo que muda sozinho; o que aparece vem do token. |

Na prática, a hierarquia é a de `tokens.json`: `display` no título, `body`/`base` no essencial, `state`
no estado e `caption` no apoio; margem de 20 no celular e 24 no desktop; alvo de 48. A busca é o
`Campo` (48, 52 no portal) com a lupa inline; o estado usa o `Estado` (ponto + palavra); o resto é uma
linha de lista ou um botão fantasma, não um cartão a mais. O painel, quando aberto, pode mostrar o que
a tela principal não mostra; ele não vira a tela principal.

## Ícones

- Interface: 24 px, viewBox 24, traço 2, pontas e juntas redondas, `currentColor`; sem preenchimento,
  cor fixa, texto, filtro, imagem nem script. Fonte em `brand/ui/`, nome em inglês; o
  `make_ui_icons.py` valida a grade e copia para `hosts/vps/host/apps/static/icons/ui/`.
- Família de interface desta fatia: `search`, `external-link` e `chevron-right`. `refresh`, `close` e
  `arrow-left` entram quando o front precisar. O portal usa a lupa inline no campo de busca e o ícone
  de destino no fim da linha (`external-link` para `https://`, `chevron-right` para `redemoinho://`),
  pintado pelo `currentColor` na cor de apoio.
- Ícone decorativo (junto de texto ou dentro de um alvo maior) leva `aria-hidden`; o alvo continua sendo
  a linha ou o campo inteiro.
- Marca/serviço: viewBox 108, traço 7, só navy/moon, zona segura de raio 33.
- Não usar emoji na interface. Não usar ícone colorido como decoração.
- Ícone de ação sempre com rótulo acessível (`contentDescription`/`aria-label`).

## Plataformas

### Sway / i3

| token | valor |
|---|---|
| fundo | `#061b31` |
| barra | `#08161f` |
| texto da barra | `#e6f3fa` |
| apoio da barra | `#94aebf` |
| separador | `#274b60` |
| workspace focado | fundo `#1d5f8a`, texto `#f7fbfd` |
| workspace ativo | fundo `#143344`, texto `#e6f3fa` |
| workspace inativo | fundo `#08161f`, texto `#94aebf` |
| urgente | fundo `#b91c1c`, texto `#ffffff` |
| borda focada | `#8fd0f0` |
| borda focada inativa | `#2a7fb0` |
| borda sem foco | `#274b60` |

Fonte Noto Sans 10, borda 1, gaps 4/2. O `include` do arquivo gerado fica no topo do config.

A barra é a Waybar (a swaybar não centraliza). Ela usa os mesmos tokens da tabela acima e o
`dist/waybar/style.css`: fundo `#08161f`, texto `#e6f3fa`, apoio `#94aebf`, workspace focado
`#1d5f8a`/`#f7fbfd`, hover `#143344`, urgente `#b91c1c`/`#ffffff`, crítico `#f87171` e os três
lançadores em `#8fd0f0`. Texto em Noto Sans Mono/Hack Nerd Font Mono 12 px e ícones em Hack Nerd
Font Propo 19 px; barra inferior de 29 px, barra superior de 24 px e paddings de 1–4 px: densidade
compacta, cara de terminal, posição embaixo. O desktop é compacto de propósito; os apps mantêm a
escala de 15/16.

### Ghostty

Fundo `#08161f`, texto `#e6f3fa`, cursor `#8fd0f0`, seleção `#1d5f8a`/`#f7fbfd`. ANSI:

| 0–7 | 8–15 |
|---|---|
| `#0b1b26` `#d96c6c` `#7fbf7f` `#e0b45c` `#6fb3d9` `#c39bd3` `#7fd1d9` `#c9dbe6` | `#3f5d72` `#f08a8a` `#9ad99a` `#f2cd7a` `#8fd0f0` `#d4b0e0` `#a6e6ec` `#f4fbfe` |

Fonte Hack Nerd Font Mono 11 (fallback Noto Sans Mono), padding 12/10, tema escuro.

### Herdr

Multiplexer de terminal sem arquivo de tema drop-in: as cores vão em `[theme]` no
`~/.config/herdr/config.toml`. O fragmento gerado usa `name = "catppuccin"` e preenche
`[theme.custom]` com o escuro da marca (`panel_bg` `#102a3a`, `sidebar_bg` `#08161f`,
`accent` `#8fd0f0`, `selection_bg` `#1d5f8a`, `text` `#e6f3fa`, `overlay0` `#274b60`). O `install_herdr.py` troca só
`[theme*]`, preserva `[keys]`/`[ui]` e faz backup; recarregue com `herdr server reload-config`.

### OpenCode

Tema V2 drop-in em `~/.config/opencode/themes/redemoinho.json`. O `base` é o escuro da marca:
fundo `#08161f`, superfícies elevadas `#102a3a`/`#143344`, texto `#e6f3fa`, apoio `#94aebf`,
linha `#274b60`, acento/foco `#8fd0f0` e ok/aviso/ruim do escuro. Cada modo leva as oito famílias de hue
(gray/red/orange/yellow/green/cyan/blue/purple, 100–900) derivadas de navy/moon/steel/blue/glow/
teal e das cores de estado; o 100 é o mais claro e o 900 o mais escuro.
`categorical` usa `accent`, cyan, green, orange, red, blue e purple. Instalado por
`redemoinho-theme`; selecione `redemoinho` em Ctrl+P → Open settings → Theme.

### Claude Code

Tema custom em `~/.claude/themes/redemoinho.json`
(`{"name":"Redemoinho","base":"dark","overrides":{...}}`): acento `#8fd0f0`, texto `#e6f3fa`,
apoio `#94aebf`, borda de entrada `#36566b`, ok/aviso/ruim do escuro, fundos de diff misturados
ao fundo e as oito cores de subagente tiradas da paleta. A status line
`brand/desktop/claude-statusline.py` (instalada em `~/.local/bin/redemoinho-claude-statusline`)
mostra modelo, repositório, branch e `ctx N%` em ANSI truecolor; campo ausente não quebra a
linha. Selecione em `/theme`; o instalador não edita `~/.claude/settings.json`.

### GTK 3/4

`theme_bg` `#08161f`, `theme_base` `#102a3a`, `theme_fg` `#e6f3fa`, `theme_selected_bg`
`#1d5f8a`, `theme_selected_fg` `#f7fbfd`, `borders` `#274b60`, `accent` `#8fd0f0`, `success`
`#4ade80`, `warning` `#fbbf24`, `error` `#8fd0f0` (o acento; erro/destrutivo não usa vermelho).
Raio 12 em botão/campo, 16 em cartão.

### KDE / Dolphin

Esquema de cores `Redemoinho`: janela `#08161f`/`#102a3a`, visão `#06141d`/`#0e2431`, seleção
`#1d5f8a`/`#f7fbfd`, tooltip `#061b31`/`#e6f3fa`, links `#6fb3d9`. O negativo/erro
(`ForegroundNegative`) é o acento `#8fd0f0`, sem vermelho, o vinho do diálogo de recuperação do
Kdenlive sai. Dolphin pega o esquema do KDE; não é GTK.

### VLC

O VLC 3 é Qt via plugin GTK3 e herda o GTK, como Ark, Okular e Kdenlive; não ganha skin `.vlt`. O
fragmento `brand/dist/vlc/redemoinho.conf` só cobre o que não herda: desliga a paleta escura própria
(`qt-dark-palette=0`) e pinta o slider de volume com a família azul/glow (`qt-slider-colours`:
`#1d5f8a`, `#2a7fb0`, `#5fb6e0`, `#8fd0f0` em RGB decimal), sem vermelho. O `brand/install_vlc.py`
mescla só essas chaves dentro de `[qt]` do `~/.config/vlc/vlcrc`, preserva comentários e as outras
seções, faz backup e é idempotente.

### Firefox

Configuração nativa, sem CSS: o `user.js` só fixa o papel de parede da nova aba
(`browser.newtabpage.activity-stream.newtabWallpapers.wallpaper`; padrão `dark-blue` = `#031A3E`, o
mais próximo do navy da marca). O tema do chrome é escolhido em `about:addons` → Temas (ex.: Blue,
que já vem instalado); o Firefox guarda o estado em `extensions.json`, não numa pref, então o
`user.js` não o ativa. O `userChrome.css` e o `userContent.css` foram descartados em 02/12/2026
porque sobrescreviam o tema e o papel de parede que a pessoa escolhia na interface. O chrome segue
a paleta do tema nativo, não a do Redemoinho: é a superfície que tem interface, mas não dá para
unificar por completo.

### Rofi / Wofi

Janela `#08161f` com 96% de opacidade, borda 1 px `#274b60`, raio 8, padding 8; texto `#e6f3fa`,
apoio `#94aebf`, seleção `#1d5f8a`/`#f7fbfd`, urgente `#f87171`. Fonte Hack Nerd Font Mono 10, janela
de 480 px, lista única e densa (linha de 6 px de padding, ícone de 24).

### nwg-menu

O menu de aplicativos do Sway é o nwg-menu (decisão do arquiteto, 30/11/2026). O tema é o
`nwg-menu/menu-start.css` gerado dos mesmos tokens: fundo `#08161f` a 96%, borda `#274b60`, raio 8,
texto `#e6f3fa`, apoio `#94aebf`, seleção `#1d5f8a`/`#f7fbfd` e foco `#8fd0f0`; fonte Hack Nerd
Font Mono 10. O arquivo é instalado em `~/.config/nwg-panel/menu-start.css`, o diretório que o nwg-menu
0.1.9 lê. O Rofi continua no repo para `drun` avulso.

### Android

- Barras do sistema: fundo `#08161f`; ícones claros (tema escuro fixo).
- Um artefato único para os dois APKs: `brand/dist/android/Luna.java` (paleta, tipografia, grade,
  forma, `dp`, `typeface` e a página offline) e `values/colors.xml` (só o escuro); os `build.py`
  copiam e nenhum app repete hex, tamanho, espaço ou raio.
- Ícone adaptativo: fundo navy, traço moon, monocromático para o sistema.
- Notificação: sino monocromático; a barra pinta.
- Papel de parede: navy com a espiral em glow a 6–10% e um halo radial suave; sem texto.
- Tema de launcher (One UI etc.): usar o papel de parede + ícones do sistema; não há como forçar
  cores de launcher de terceiros sem um launcher próprio.

### Web

`color-scheme: dark`, variáveis CSS com os papéis escuros, raio 12/16, foco glow, largura
máxima 560, `prefers-reduced-motion`. O portal e a WebView do `painel.apk` usam o mesmo `app.css`.

## Acessibilidade

- Texto ≥ 4,5:1; texto grande ≥ 3:1; componentes ≥ 3:1.
- Foco sempre visível, inclusive em teclado.
- Estado nunca só por cor: ponto + palavra.
- Alvo ≥ 48 dp; área de toque da linha inteira.
- Suporta fonte do sistema em 200% sem cortar; nada de altura fixa em texto.
- Movimento respeita `prefers-reduced-motion`.

## Regras de uso

- Uma cor de ação por tela.
- Cartão com borda de 1 px; sem sombra.
- Caixa alta só em rótulo curto.
- Espiral só em navy/moon.
- Fundo navy; não usar `#000` nem `#fff` como superfície grande.
- Estados verde/âmbar/vermelho sóbrios.
- O mesmo token no app e no desktop; sem hex "quase igual" por config.

## Arquivos e aplicação

- `tokens.json`: fonte única legível por máquina (rampas, papéis, tipo, grade, terminal, plataformas).
- `make_theme.py`: CLI fina; o pacote `theme/` tem o núcleo e um gerador por plataforma que
  produz os temas em `dist/` (Sway, Waybar, Ghostty, GTK, KDE,
  VLC, Firefox, Rofi, nwg-menu, Wofi, Herdr, OpenCode, Claude Code, CSS, Android, papéis de parede e a prévia
  HTML). `--check` falha se `dist/` estiver velho.
- `install_vlc.py`: mescla `dist/vlc/redemoinho.conf` dentro de `[qt]` do `vlcrc`, com backup e
  `--dry-run`/`--check`; o `redemoinho-theme` chama.
- `desktop/claude-statusline.py`: status line do Claude Code (modelo, repositório, branch e
  contexto) em Python stdlib e ANSI truecolor; o `redemoinho-theme` instala em `~/.local/bin/`.
- `make_icons.py`: ícones a partir de `redemoinho.svg`.
- `make_services.py`: valida a grade dos 17 ícones de serviço e gera a grade/máscaras de prévia.
- `make_ui_icons.py`: valida a família de interface (`ui/`, viewBox 24) e copia os SVG para o
  portal; `--check` compara byte a byte.
- `tests/`: paridade tokens ↔ código, contraste e geração; também cobra que as cópias adotadas no
  `dotfiles/` sejam idênticas ao `dist/`.

Gerar e conferir:

```
python3 brand/make_theme.py
python3 brand/make_theme.py --check
python3 brand/make_ui_icons.py --check
python3 -m unittest discover -s brand/tests -p 'test_*.py'
```

Aplicar tudo de uma vez (recomendado; gera, copia com backup e recarrega):

```
redemoinho-theme              # Sway, Waybar, Rofi, nwg-menu, Ghostty, GTK, KDE, VLC e Herdr
redemoinho-theme --dry-run    # só mostra
redemoinho-theme --firefox    # instala o user.js com tema e papel de parede nativos
```

Ou arquivo por arquivo (exemplos; o `dist/` tem o caminho de cada um):

```
# Sway: o include das cores já mora no redemoinho-sway.conf, que o config inclui
include ~/.config/sway/redemoinho-colors.conf

# Ghostty: copiar o tema e apontar no config
cp brand/dist/ghostty/redemoinho ~/.config/ghostty/themes/
# no config: theme = redemoinho

# GTK
cp brand/dist/gtk-3.0/gtk.css ~/.config/gtk-3.0/gtk.css
cp brand/dist/gtk-4.0/gtk.css ~/.config/gtk-4.0/gtk.css

# KDE/Dolphin
cp brand/dist/kde/Redemoinho.colors ~/.local/share/color-schemes/

# VLC: mescla só as chaves [qt] no vlcrc (backup e idempotente)
python3 brand/install_vlc.py --fragment brand/dist/vlc/redemoinho.conf \
    --target ~/.config/vlc/vlcrc

# Firefox: copiar user.js para o perfil (tema e papel de parede nativos)

# Rofi / Wofi
rofi -theme brand/dist/rofi/redemoinho.rasi -show drun
wofi --style brand/dist/wofi/style.css --show drun

# Herdr: mescla o bloco [theme] no config.toml e recarrega
python3 brand/install_herdr.py --fragment brand/dist/herdr/redemoinho.toml \
    --target ~/.config/herdr/config.toml
herdr server reload-config

# OpenCode e Claude Code: temas drop-in e status line
cp brand/dist/opencode/redemoinho.json ~/.config/opencode/themes/
cp brand/dist/claude/redemoinho.json ~/.claude/themes/
install -m 0755 brand/desktop/claude-statusline.py ~/.local/bin/redemoinho-claude-statusline
# no Claude Code: /theme -> Redemoinho; a settings aponta statusLine.command para o script
# no OpenCode: Theme -> redemoinho (ou theme.name em ~/.config/opencode/cli.json)

# Papel de parede
swaybg -i brand/dist/wallpapers/redemoinho-3840x2160.png
```

O `dist/` é regenerável e fica fora do git. O que for adotado de vez entra no `dotfiles/` pelo item
170 (Sway) ou por um item próprio, sempre a partir dos tokens.
