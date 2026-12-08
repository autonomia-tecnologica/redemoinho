# Luna: sistema de design da Redemoinho

Sistema de design da rede Redemoinho. Escopo: portal, apps Android, Sway, terminal, Firefox, Dolphin
e aplicações futuras.

Base: paleta navy/moon, tipografia do sistema, grade de 4, um acento azul e um glow para foco.
Em uma frase: azul escuro no fundo, azul claro no texto e no acento; verde, âmbar e vermelho
suaves só quando são estado. O [guia de aplicação por superfície](#guia-de-aplicação-por-superfície)
diz o que usar em cada lugar, sem precisar decidir.

## Regras gerais

1. A superfície é navy escuro; o Redemoinho não tem variante clara de identidade na tela. Papel
   e tecido claro usam o bloco `print` dos tokens (ver o guia por superfície).
2. Um acento por tela: azul/glow para ação e foco; navy, steel e moon no resto.
3. Sem gradiente na interface, sem sombra em cartão, sem borda acima de 1 px, sem cápsula onde
   retângulo arredondado resolve.
4. Hierarquia por peso e espaço: display 24, corpo 15, apoio 13 no portal; 10/9 na UI do desktop.
5. A espiral é a marca: só navy/moon, sem rotação, deformação ou cor extra.
6. Texto ≥ 4,5:1; foco visível; alvo ≥ 48 dp; estado nunca só por cor.
7. Verde, âmbar e vermelho são suaves (dessaturados), só para estado e sempre com ícone ou palavra;
   sem cor no brilho máximo e sem branco puro.

## Marca

- Marca própria: `brand/identity/` guarda a Autonomia Tecnológica (roxo `#7C3AED`) e o Redemoinho
  (azul `#2563EB`), com a mesma construção de disco, fita branca e palavra geométrica. A assinatura
  horizontal e a fórmula do símbolo estão nos readmes de cada marca. A palavra da AT é a Bilmond
  oficial contornada; a do Redemoinho é Quicksand 600 contornada (OFL).
- Símbolo: dois braços de espiral de Arquimedes, um girado 180° do outro, enganchados sem se tocar.
  Fonte: `redemoinho.svg`. Regra de grade, zona segura e traço: `docs/brand/brand.md`.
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
| ok | `#7fbf7f` |
| aviso | `#d9b26a` |
| ruim (erro, destrutivo, crítico, urgente) | `#d98080` |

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
| ok / aviso / ruim no fundo (`#08161f`) | 8,4 / 9,2 / 6,4:1 |
| ok / aviso / ruim na superfície (`#102a3a`) | 6,8 / 7,4 / 5,2:1 |
| ok / aviso / ruim no realce (`#143344`) | 6,1 / 6,6 / 4,6:1 |
| texto `#061b31` sobre ok / aviso / ruim (botão, selo) | 8,0 / 8,7 / 6,1:1 |

### Cores de estado

As três cores de estado são da mesma família do terminal (ANSI 2 e 3, e um vermelho entre ANSI 1
e 9): saturação de no máximo 60% e luz média, para não gritar na tela escura. O mesmo valor vale em
toda superfície (GTK, KDE, Waybar, Sway, Rofi, Android, web, Claude Code); não existe
"vermelho do GTK" e "vermelho da barra".

| estado | na tela (escuro) | no papel/tecido claro (`print`) | quando |
|---|---|---|---|
| ok | `#7fbf7f` | `#3a6e4a` | deu certo, está no ar, conectado |
| aviso | `#d9b26a` | `#7a5c26` | precisa de atenção, mas nada quebrou |
| ruim | `#d98080` | `#9e4a4a` | erro, ação destrutiva, crítico, urgente |

No papel claro (`#f7fbfd` e `#e6f3fa`), os três dão de 5,3 a 6,0:1. Regras:

- Estado nunca é decoração: não pinta título, borda de cartão, fundo de seção nem ícone de app.
- Estado nunca é a única pista: vem com ícone ou palavra ("Erro", "Offline", "Apagar").
- O azul continua sendo a cor de ação e foco. Um botão "Apagar" é botão comum com texto e ícone
  em `ruim`, ou fundo `ruim` com texto `#061b31`; nunca vermelho como acento da tela.
- Fundo em cor de estado só em área pequena (selo, ponto, workspace urgente); texto em cima dele é
  `#061b31`, nunca branco.

## Tipografia

A interface do Linux é de leitura, não de terminal: a família é **Noto Sans** (FOSS, a mesma base do
Breeze). O mono fica no terminal, no código, na CLI e nos editores; não é fonte de menu, barra,
diálogo, lista de apps ou configuração. Android é Google Sans, e sem ela cai no sans do aparelho
(Roboto/SamsungOne). Os tokens `type.family`, `type.mono`, `type.linux` e `type.android` são a fonte
da verdade.

```
Linux (UI):    "Noto Sans", "DejaVu Sans", sans-serif
Linux (mono):  "Hack Nerd Font Mono", "Noto Sans Mono", monospace
Android:       "Google Sans", Roboto, sans-serif
```

### Escala do desktop

O desktop tem uma escala fixa, em pontos; o CSS converte 9 pt para 12 px e 10 pt para 13 px na
densidade padrão. Não existe "um pouco maior" por app.

| papel | tamanho | mono? | uso |
|---|---|---|---|
| body | 10 pt | não | apps, diálogos, menus, listas, launcher |
| small | 9 pt | não | barra, apoio, estado, rodapé |
| title | 11 pt | não | título de diálogo e cabeçalho de janela |
| terminal | 11 pt | sim | Ghostty, código, CLI |
| notification | 10 pt | não | dunst |

A Waybar usa 12 px (9 pt) e o glifo de ícone continua Hack Nerd Font Propo 19 px. A tabela abaixo é a
escala do portal, da WebView e do Android, em px; ela não vale para a UI do desktop.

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
- Mono só onde o texto é código, caminho, terminal ou saída de comando; rótulo de interface nunca é
  mono.
- Tamanho de UI vem de `type.desktop`; não há 9,5, 10,5 nem tamanho improvisado por app.
- Título de seção é caixa alta com tracking; nunca frase longa em caixa alta.
- Números de métrica usam `tnum`/`font-feature-settings: "tnum"` para não dançar.
- Aumento de fonte do sistema: layout em sp/rem, sem altura fixa que corte texto.

## Espaço e forma

- Base 4. Escala: `2, 4, 8, 12, 16, 20, 24, 32, 40, 48, 64`.
- Margem de tela: 20 em celular, 24 no desktop; WebView/portal: 16–20, largura máxima 560.
- Raio: 6 barra, 8 item pequeno, 12 controle (botão, campo, linha de lista), 16 cartão, 24 folha,
  999 só para ponto/avatar.
- Borda: 1 px. Cartão usa borda, não sombra.
- Sombra: nenhuma. Menu, popover e cartão se separam por borda de 1 px e pela cor da superfície; no
  escuro a sombra não separa nada e vira 3D.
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

estado e o essencial; o resto vive em plugin, menu, comando ou app drawer. Não há painel, widget nem
grade de ícones fixa. Painel sob demanda abre quando é pedido e não é a tela principal. A regra dura é
a R16; esta seção diz como ela vira desenho, sem valor novo: a fonte continua `tokens.json`.

| premissa | decisão visual |
|---|---|
| **Segurança** | O estado é discreto: ponto de 8 px com texto `state`, sobre a superfície padrão, sem painel, número grande ou ruído decorativo. O que não é essencial não ocupa a tela. |
| **Autonomia** | A pessoa escolhe o que fica à mão; o sistema sugere no máximo o essencial (busca e estado). Favorito, atalho e plugin entram por escolha dela, não por padrão. |
| **Identidade** | Fundo navy escuro, texto moon, apoio steel e um acento azul/glow só para foco e ação; Noto Sans no Linux e Google Sans no Android, como em `tokens.json`. Sem gradiente, sombra, cor extra ou decoração. |
| **Automação** | A mesma composição em todas as superfícies: busca, estado e o essencial, sempre na mesma ordem. Nada de carrossel, widget animado ou conteúdo que muda sozinho; o que aparece vem do token. |

Na prática, a hierarquia é a de `tokens.json`: `display` no título, `body`/`base` no essencial, `state`
no estado e `caption` no apoio; margem de 20 no celular e 24 no desktop; alvo de 48. A busca é o
`Campo` (48, 52 no portal) com a lupa inline; o estado usa o `Estado` (ponto + palavra); o resto é uma
linha de lista ou um botão fantasma, não um cartão a mais. O painel, quando aberto, pode mostrar o que
a tela principal não mostra; ele não vira a tela principal.

## Ícones

- Interface: 24 px, viewBox 24, traço 2, pontas e juntas redondas, `currentColor`; sem preenchimento,
  cor fixa, texto, filtro, imagem nem script. Fonte em `brand/ui/`, nome em inglês; o
  `apps/brand-generator/ui/make_ui_icons.py` valida a grade e copia para `ansible/files/vps/host/apps/static/icons/ui/`.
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
| urgente | fundo `#d98080`, texto `#061b31` |
| borda focada | `#8fd0f0` |
| borda focada inativa | `#2a7fb0` |
| borda sem foco | `#274b60` |

Fonte Noto Sans 10, borda 1, gaps 4/2. O `include` do arquivo gerado fica no topo do config.

A barra é a Waybar (a swaybar não centraliza). Ela usa os mesmos tokens da tabela acima e o
`dist/waybar/style.css`: fundo `#08161f`, texto `#e6f3fa`, apoio `#94aebf`, workspace focado
`#1d5f8a`/`#f7fbfd`, hover `#143344`, urgente `#d98080`/`#061b31`, crítico `#d98080` e os três
lançadores em `#8fd0f0`. Texto em Noto Sans 12 px e ícones em Hack Nerd Font Propo 19 px; barra
inferior de 29 px, barra superior de 24 px e paddings de 1–4 px: densidade compacta, posição embaixo.
O desktop é compacto de propósito; os apps mantêm a escala de 10 pt.

Notificações (dunst): Noto Sans 10 e o texto em foreground `#e6f3fa` nas três urgências. A urgência
muda a moldura e o ícone, não apaga o texto; o toast precisa chamar atenção.

### Ghostty

Fundo `#08161f`, texto `#e6f3fa`, cursor `#8fd0f0`, seleção `#1d5f8a`/`#f7fbfd`. ANSI:

| 0–7 | 8–15 |
|---|---|
| `#0b1b26` `#d96c6c` `#7fbf7f` `#e0b45c` `#6fb3d9` `#c39bd3` `#7fd1d9` `#c9dbe6` | `#3f5d72` `#f08a8a` `#9ad99a` `#f2cd7a` `#8fd0f0` `#d4b0e0` `#a6e6ec` `#f4fbfe` |

Fonte Hack Nerd Font Mono 11 (fallback Noto Sans Mono), padding 12/10, tema escuro.

### Claude Code

Tema custom em `~/.claude/themes/redemoinho.json`
(`{"name":"Redemoinho","base":"dark","overrides":{...}}`): acento `#8fd0f0`, texto `#e6f3fa`,
apoio `#94aebf`, borda de entrada `#36566b`, ok/aviso/ruim do escuro, fundos de diff misturados
ao fundo e as oito cores de subagente tiradas da paleta. A status line
`apps/brand-generator/desktop/claude-statusline.py` (chamada por `redemoinho claude-statusline`)
mostra modelo, repositório, branch e `ctx N%` em ANSI truecolor; campo ausente não quebra a
linha. Selecione em `/theme`; o instalador não edita `~/.claude/settings.json`.

### GTK 3/4

`theme_bg` `#08161f`, `theme_base` `#102a3a`, `theme_fg` `#e6f3fa`, `theme_selected_bg`
`#1d5f8a`, `theme_selected_fg` `#f7fbfd`, `borders` `#274b60`, `accent` `#8fd0f0`, `success`
`#7fbf7f`, `warning` `#d9b26a`, `error` `#d98080` (erro e destrutivo usam o vermelho suave, com
texto `#061b31` quando ele é fundo).
Raio 12 em botão/campo, 16 em cartão. Fonte Noto Sans 10.

As barras (`toolbar`, `actionbar`) e o rodapé de ação do editor de conexões usam o fundo da janela,
não o cinza do Adwaita. As abas são pílulas chapadas: a selecionada tem fundo `#1d5f8a` e texto
`#f7fbfd`; hover `#143344`; sem sublinhado, gradiente ou sombra. O conteúdo das abas
(`notebook > stack`) também usa o fundo da janela; sem isso a tela de edição do NetworkManager fica
no cinza `#2d2d2d` do Adwaita, mesmo com a janela e o cabeçalho escuros.

Listas, treeviews e `.view` usam o mesmo fundo `#08161f` da janela. O `#102a3a` fica para cartão,
campo e cabeçalho de coluna; a lista de conexões não é uma superfície elevada.

### KDE / Dolphin

Esquema de cores `Redemoinho`: janela `#08161f`/`#102a3a`, visão `#06141d`/`#0e2431`, seleção
`#1d5f8a`/`#f7fbfd`, tooltip `#061b31`/`#e6f3fa`, links `#6fb3d9`. Negativo/erro
(`ForegroundNegative`) `#d98080`, neutro `#d9b26a` e positivo `#7fbf7f`, os mesmos do GTK; o vinho
saturado do diálogo de recuperação do Kdenlive sai. O esquema cobre também `Colors:Header` e
`Colors:Header][Inactive`; sem eles o diálogo cai no cabeçalho nativo e fica cinza.

O `redemoinho theme` escreve a fonte no `kdeglobals`: geral 10 pt Noto Sans, fixa Hack Nerd Font Mono
10, menu e toolbar 10, small 9 e título de janela 11. Dolphin pega o esquema e a fonte do KDE; não é
GTK. Sem a fonte, o Dolphin fica no tamanho padrão do sistema, maior que os apps GTK.

O `qt6ct` recebe `[Fonts]` no formato completo do `QFont`, com o valor entre aspas. A forma curta
sem aspas era ignorada e o Qt caía em DejaVu 12, o que deixava o Dolphin grande mesmo com o
`kdeglobals` certo.

### VLC

O VLC 3 é Qt via plugin GTK3 e herda o GTK, como Ark, Okular e Kdenlive; não ganha skin `.vlt`. O
fragmento `brand/dist/vlc/redemoinho.conf` só cobre o que não herda: desliga a paleta escura própria
(`qt-dark-palette=0`) e pinta o slider de volume com a família azul/glow (`qt-slider-colours`:
`#1d5f8a`, `#2a7fb0`, `#5fb6e0`, `#8fd0f0` em RGB decimal): volume não é estado, então não usa
vermelho. O `apps/brand-generator/desktop/install_vlc.py`
mescla só essas chaves dentro de `[qt]` do `~/.config/vlc/vlcrc`, preserva comentários e as outras
seções, faz backup e é idempotente.

### Firefox

Configuração nativa, sem extensão: o `user.js` fixa o papel de parede da nova aba
(`browser.newtabpage.activity-stream.newtabWallpapers.wallpaper`), liga o `userChrome.css` e força o
tema escuro. O `userChrome.css` tem só as variáveis de cor do chrome (frame, toolbar, aba, campo,
popup, sidebar e nova aba), inclusive os tokens novos do Firefox 161/Nova, sobre o tema escuro
nativo. É isso que impede o acento roxo do sistema de vazar para aba, foco e botão; não reescreve o
chrome nem tem um token por widget.

O Firefox 161 com o Nova ligado usa violeta como acento padrão. O `userChrome.css` fixa
`--color-accent-primary` e os tokens de aba/foco no azul/glow da marca, então o roxo não aparece
mesmo quando o sistema tem acento roxo. Nada aqui usa o roxo `#7C3AED` da Autonomia Tecnológica:
aquele roxo é só da marca AT e não entra em tema de sistema.

O tema do picker é uma extensão assinada: copiar um "Blue" e trocar as cores exigiria publicar e
assinar uma extensão. O caminho simples e permanente é o CSS, que o próprio Firefox carrega do
perfil.

### Rofi / Wofi

Janela `#08161f` com 96% de opacidade, borda 1 px `#274b60`, raio 8, padding 8; texto `#e6f3fa`,
apoio `#94aebf`, seleção `#1d5f8a`/`#f7fbfd`, urgente `#d98080`. Fonte Noto Sans 10, janela
de 480 px, lista única e densa (linha de 6 px de padding, ícone de 24).

### nwg-menu

O menu de aplicativos do Sway é o nwg-menu (decisão do arquiteto). O tema é o
`nwg-menu/menu-start.css` gerado dos mesmos tokens: fundo `#08161f` a 96%, borda `#274b60`, raio 8,
texto `#e6f3fa`, apoio `#94aebf`, seleção `#1d5f8a`/`#f7fbfd` e foco `#8fd0f0`; fonte Noto Sans
10. O arquivo é instalado em `~/.config/nwg-panel/menu-start.css`, o diretório que o nwg-menu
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
- Estados verde/âmbar/vermelho suaves (`#7fbf7f`, `#d9b26a`, `#d98080`), sempre com ícone ou
  palavra; nunca como decoração.
- Sem branco puro (`#ffffff`) em texto nem em fundo: o mais claro é `#f7fbfd`.
- O mesmo token no app e no desktop; sem hex "quase igual" por config.

## Guia de aplicação por superfície

Esta seção existe para ninguém precisar decidir de novo. Achou a superfície na tabela, use o que
está escrito; não achou, use a regra de decisão do fim. Todo valor vem de `tokens.json`; onde há
gerador, o tema sai dele e ninguém digita hex.

### Claro ou escuro

- **Escuro é o padrão e é a única opção em tela**: desktop, terminal, barra, portal, apps, slides
  projetados, tela de bloqueio. Não existe tema claro de interface (decisão do `ARCH.md`; o Lauda
  é a única exceção).
- **Claro só fora da tela**, quando o material já é claro: papel impresso, PDF para imprimir,
  camiseta ou adesivo de cor clara. Aí vale o bloco `print` dos tokens: papel `#f7fbfd`, texto
  `#10304b` (13,0:1), apoio `#45677e` (5,8:1), acento `#1d5f8a` (6,6:1) e estados `#3a6e4a`,
  `#7a5c26`, `#9e4a4a`.
- Nunca branco puro nem preto puro: o mais claro é `#f7fbfd`, o mais escuro é `#04121f`.

### Cores por superfície

| superfície | fundo | texto | acento (ação e foco) | estados |
|---|---|---|---|---|
| janela de desktop (GTK, Qt, KDE) | `#08161f`; cartão/campo `#102a3a` | `#e6f3fa`; apoio `#94aebf` | seleção `#1d5f8a` com texto `#f7fbfd`; foco `#8fd0f0` | `#7fbf7f` / `#d9b26a` / `#d98080`, já no tema gerado |
| terminal (Ghostty, Claude Code) | `#08161f` | `#e6f3fa` | cursor `#8fd0f0`; seleção `#1d5f8a` | ANSI do terminal (verde 2, âmbar 3, vermelho 1/9) |
| barra (Waybar, Sway) | `#08161f` | `#e6f3fa`; apoio `#94aebf` | lançadores `#8fd0f0`; workspace focado `#1d5f8a`/`#f7fbfd`; borda de janela focada `#8fd0f0` | urgente e crítico `#d98080` com texto `#061b31` |
| navegador (Firefox) | tema escuro nativo com o `userChrome.css` da marca e o papel de parede da nova aba | `#e6f3fa` | aba `#1d5f8a`/`#f7fbfd`; foco `#8fd0f0` | `#7fbf7f` / `#d9b26a` / `#d98080` |
| site/web (portal, WebView) | `#08161f`; cartão `#102a3a` | `#e6f3fa`; apoio `#94aebf` | botão `#1d5f8a`; link e foco `#8fd0f0` | ponto + palavra em `#7fbf7f` / `#d9b26a` / `#d98080` |
| app Android | `#08161f`; barras do sistema `#08161f` | `#e6f3fa`; apoio `#94aebf` | botão `#1d5f8a`; foco `#8fd0f0` | iguais à web, pelo `Luna.java` |
| ícone de app e widget | placa `#10304b` | traço `#e6f3fa` | nenhum (ícone não usa acento) | nenhum |
| impresso, camiseta, adesivo | tecido/papel escuro: navy; claro: `#f7fbfd` ou a cor do tecido | escuro: `#e6f3fa`; claro: `#10304b` | escuro: `#8fd0f0`; claro: `#1d5f8a` | só em dado impresso, com o bloco `print` |
| apresentação (slides) | `#08161f`; caixa `#102a3a` | `#e6f3fa`; apoio `#94aebf` | `#8fd0f0` numa palavra ou linha por slide | só em gráfico ou tabela de dado |
| documento (relatório, PDF, carta) | na tela: `#08161f`; para imprimir: `#f7fbfd` | tela: `#e6f3fa`; papel: `#10304b` | tela: `#8fd0f0`; papel: `#1d5f8a` (links e títulos de seção) | tela: os do escuro; papel: os do `print` |
| tela de boot, login e bloqueio | papel de parede da marca (`#061b31` com a espiral a 8%) | `#e6f3fa` | anel de digitação `#8fd0f0` | senha errada `#d98080` com a palavra |

### Forma por superfície

| superfície | tipografia | raio e espaço | ícone | nunca fazer |
|---|---|---|---|---|
| janela de desktop | Noto Sans 10 (`type.desktop.body`) | controle 12, cartão 16, borda 1 px, sem sombra | tema XDG Redemoinho; `-symbolic` onde o GTK pinta | tema claro; CSS à mão; cor fora do gerador |
| terminal | Hack Nerd Font Mono 11 | padding 12/10 | nenhum | mudar ANSI à mão; fundo `#000` |
| barra | Noto Sans 12 px; ícones Hack Nerd Font Propo 19 | 24 px em cima, 29 embaixo; padding 1–4; raio 6 | glifo da Nerd Font | painel ou widget fixo (R16); piscar; cor de estado sem motivo |
| navegador | a do Firefox, com as cores do `userChrome.css` | a do Firefox | o oficial | reescrever o chrome; extensão assinada própria |
| site/web | Noto Sans no desktop, Google Sans no Android (classe `android`) | raio 12/16; largura máxima 560; margem 16–20 | família `brand/ui/` (24, traço 2, `currentColor`); favicon do `dist/` | hex solto no CSS; modo claro; emoji |
| app Android | Google Sans → Roboto | margem 20; alvo 48; raio 12/16; folha 24 | adaptativo navy/moon, `monochrome` para o sistema | cor nova no app; tema claro; tamanho fixo de texto |
| ícone de app e widget | sem texto | grade 108, traço 7, zona segura de raio 33 | o próprio símbolo ou ícone de serviço | acento, estado, gradiente, sombra, contorno; widget fixo na tela principal |
| impresso, camiseta, adesivo | Noto Sans (FOSS da pilha); título 600, corpo 400 | respiro de 1/4 do lado em volta do símbolo | símbolo em 1 ou 2 cores (abaixo) | girar, esticar, recolorir, pôr sobre foto sem placa |
| apresentação | Noto Sans; título `display`/`hero`, corpo `body` | margem 64 (maior passo da escala); raio 16 nas caixas | símbolo só na capa e no fim, num canto | mais de um acento; foto atrás de texto; sombra; clipart |
| documento | Noto Sans; hierarquia `heading` > `title` > `body` > `caption` | margem 24; espaço entre blocos 16–24 | símbolo pequeno no cabeçalho da primeira página | caixa alta em frase longa; peso 700; cor de estado em título |
| tela de boot, login e bloqueio | Noto Sans | conteúdo centralizado; nada além do campo e do estado | a espiral só no papel de parede | logo animado; texto de boas-vindas; branco |

### Símbolo em uma e duas cores

- **Duas cores (o padrão)**: o ícone como ele é, placa `#10304b` e traço `#e6f3fa`. Serve em
  qualquer fundo, inclusive foto e tecido colorido, porque leva a própria placa.
- **Uma cor**: só o traço, sem placa (a camada `monochrome`). Em fundo escuro, traço `#e6f3fa`; em
  fundo claro, traço `#10304b`. Bordado de uma linha: linha clara em tecido navy, ou linha navy em
  tecido claro.
- No ícone de app e na interface, a espiral fica em navy/moon; a marca usa o disco azul `#2563EB` e
  a fita branca de `identity/redemoinho/`. Fora isso, a espiral não vai em cor de estado, dourado,
  metálico ou degradê.
- A assinatura horizontal existe em `identity/redemoinho/svg/logo-horizontal.svg` (fundo claro) e
  `logo-horizontal-dark.svg` (fundo escuro). O nome é a palavra contornada, não texto vivo.
- A versão de uma cor é `identity/redemoinho/svg/symbol-mono.svg`; a de duas cores é
  `identity/redemoinho/svg/symbol.svg` (disco azul e fita branca) ou `redemoinho.svg` no ícone de app.
- Os arquivos prontos para gráfica (1 e 2 cores em vetor) saem de `make_logo.py`; o SVG é a fonte,
  e o PNG de release vai para `brand/dist/` ou para o destino que a pessoa escolher.

### Respiro e tamanho mínimo

- Respiro: pelo menos 1/4 do lado do símbolo livre em volta, sem texto ou borda encostando.
- Tamanho mínimo em tela: 16 px (o favicon); abaixo disso o traço some.
- Impresso: o traço tem 7/108 do lado. Lado mínimo de 15 mm em impressão e serigrafia (traço de
  ~1 mm) e de 25 mm em bordado (traço de ~1,6 mm, a espessura que a linha aguenta).

### Símbolo sobre foto

- Use a versão de duas cores: a placa navy separa o símbolo da foto.
- A versão de uma cor só vai em área lisa da foto que contraste com o traço (pelo menos 3:1, como
  componente de interface).
- Nunca sombra, contorno, brilho ou degradê para "salvar" a leitura: troque para a placa.

### Regra de decisão

Na dúvida:

1. Fundo escuro (`#08161f`), texto claro suave (`#e6f3fa`), apoio `#94aebf`.
2. Acento azul claro (`#8fd0f0`) só no que se clica ou tem foco; um por tela.
3. Sem sombra, sem gradiente, borda de 1 px, raio 12 (controle) ou 16 (caixa).
4. Verde, âmbar e vermelho suaves só para estado, sempre com palavra ou ícone.
5. Símbolo em navy e moon, com respiro de 1/4; se não couber, não use.

## Customização (futuro)

Hoje tudo sai de `brand/tokens.json`. Quando a customização entrar, a pessoa vai trocar o visual
mexendo num único arquivo de tokens, sem tocar em gerador:

- **Acento**: o azul claro de foco (`accent`/`glow`) e o azul do botão (`primary`).
- **Fonte**: a pilha de UI (`type.family`), a mono (`type.mono`) e a do Android (`type.android`).

O resto se ajusta sozinho: os geradores refazem os temas e os testes de contraste recusam um valor
que fique ilegível. Ficam fora da customização o símbolo, o fundo escuro e as regras desta página.
Nada disso está implementado ainda.

## Arquivos e aplicação

- `tokens.json`: fonte única legível por máquina (rampas, papéis, tipo, grade, terminal, plataformas e o bloco `print` para papel e tecido claro).
- `apps/brand-generator/theme/make_theme.py`: CLI fina; o pacote `apps/brand-generator/theme/` tem o núcleo e um gerador por plataforma que
  produz os temas em `dist/` (Sway, Waybar, Ghostty, GTK, KDE com cores e fontes, Qt6ct,
  VLC, Firefox, Rofi, nwg-menu, Wofi, Claude Code, CSS, Android, papéis de parede e a prévia
  HTML). `--check` falha se `dist/` estiver velho.
- `apps/brand-generator/desktop/install_vlc.py`: mescla `dist/vlc/redemoinho.conf` dentro de `[qt]` do `vlcrc`, com backup e
  `--dry-run`/`--check`; o `redemoinho theme` chama.
- `apps/brand-generator/desktop/claude-statusline.py`: status line do Claude Code (modelo, repositório, branch e
  contexto) em Python stdlib e ANSI truecolor; o `redemoinho theme` instala em `~/.local/bin/`.
- `apps/brand-generator/apps/make_icons.py`: ícones a partir de `redemoinho.svg`.
- `apps/brand-generator/services/make_services.py`: valida a grade dos 8 ícones de serviço e gera a grade/máscaras de prévia.
- `apps/brand-generator/ui/make_ui_icons.py`: valida a família de interface (`brand/ui/`, viewBox 24) e copia os SVG para o
  portal; `--check` compara byte a byte.
- `tests/brand/<pasta>/`: cada pasta tem a própria suíte; `tests/brand/theme/` cobre paridade tokens ↔ código, contraste e geração, e também cobra que as cópias adotadas no
  `dotfiles/` sejam idênticas ao `dist/`.

Gerar e conferir:

```
python3 apps/brand-generator/theme/make_theme.py
python3 apps/brand-generator/theme/make_theme.py --check
python3 apps/brand-generator/ui/make_ui_icons.py --check
make -C apps/brand-generator test
```

Aplicar tudo de uma vez (recomendado; gera, copia com backup e recarrega):

```
redemoinho theme              # Sway, Waybar, Rofi, nwg-menu, Ghostty, GTK, KDE e VLC
redemoinho theme --dry-run    # só mostra
redemoinho theme --firefox    # instala o user.js e o userChrome.css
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
# e as fontes: KDE -> Configurações -> Aparência -> Fontes
# (o `redemoinho theme` escreve direto no kdeglobals)

# VLC: mescla só as chaves [qt] no vlcrc (backup e idempotente)
python3 apps/brand-generator/desktop/install_vlc.py --fragment brand/dist/vlc/redemoinho.conf \
    --target ~/.config/vlc/vlcrc

# Firefox: copiar user.js e chrome/userChrome.css para o perfil
# (o `redemoinho theme --firefox` faz isso)

# Rofi / Wofi
rofi -theme brand/dist/rofi/redemoinho.rasi -show drun
wofi --style brand/dist/wofi/style.css --show drun

# Claude Code: tema drop-in e status line
cp brand/dist/claude/redemoinho.json ~/.claude/themes/
# no Claude Code: /theme -> Redemoinho; a settings aponta statusLine.command para `redemoinho claude-statusline`

# Papel de parede
swaybg -i brand/dist/wallpapers/redemoinho-3840x2160.png
```

O `dist/` é regenerável e fica fora do git. O que for adotado de vez entra no `dotfiles/` pelo item
170 (Sway) ou por um item próprio, sempre a partir dos tokens.
