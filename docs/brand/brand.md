# brand

Os ícones da rede Redemoinho e a identidade visual das duas marcas próprias: o símbolo (espiral), a
assinatura da Autonomia Tecnológica e do Redemoinho, os ícones dos serviços e a família de
interface da web/Android. Esta pasta guarda só dado (config, imagem e markdown): quem desenha uma peça nova segue o que está aqui, e
a marca própria começa em `identity/`. O código que gera tema, ícones e prévias mora em `apps/brand-generator/`.

Contrato da camada (responsabilidade, proibições, donos de efeito e caminhos-chave): [`architecture.md`](../architecture.md).

## Regra

- A identidade das duas marcas próprias (Autonomia Tecnológica e Redemoinho) mora em `brand/identity/`. Marca de terceiro não entra como identidade: logo de app ou serviço fica em `brand/services/upstream/` ou `brand/desktop/upstream/`, com licença e origem.
- Todo ícone nasce vetorial (SVG), quadrado, com o desenho dentro da zona segura do ícone adaptativo do Android.
- PNG e mipmap saem sempre do SVG, pelo `apps/brand-generator/apps/make_icons.py`; nunca desenhados à parte.

## Grade

Viewbox 108 × 108 (o ícone adaptativo de 108 dp). Feito à mão, só `path` e um `rect` de fundo: sem texto, filtro,
imagem nem script (o script recusa).

| item | valor |
|---|---|
| zona segura | círculo de 66/108 (diâmetro) no centro (54, 54), raio 33. O traço inteiro, com a espessura, fica dentro dele. É limite máximo, não tamanho alvo |
| tamanho óptico | no ícone adaptativo (APK), o desenho é reduzido por `72/108` em torno de (54, 54) para ocupar a mesma fração da janela visível (72 de 108) que ocupa no tile de 108 do portal |
| espessura do traço | 7 (em 108): em 16 px dá ~1 px, legível |
| desenho | símbolo: dois braços em espiral de Arquimedes (raio cai em ritmo constante de 27 a 7 em 7/8 de volta), um girado 180° do outro, enganchados no centro sem se tocar (folga mínima 3,8 entre os traços). Escolhido pelo <usuario> depois de comparar espiral única, espirais abertas, braços encostados, inclinação e ponta entortada: fica o reto. Gerado por amostragem (polilinha), não à mão. Em ícone de serviço, folga mínima de 3 entre traços e raio de curva de pelo menos 4 |
| fundo | quadrado cheio, sem cantos arredondados (o Android e o iOS arredondam). Cor `#10304b` (navy) |
| traço | `#e6f3fa` (moon), `stroke-linecap` e `stroke-linejoin` redondos |
| cores por ícone | só navy e moon. Steel, blue e glow não entram no ícone: ficam na interface (ver Dúvidas) |
| monocromático | só o traço, com fundo transparente; o sistema pinta pelo alfa |

Os ícones de serviço próprios e os de app (`apps/brand-generator/apps/`) usam a mesma grade, o mesmo traço e as mesmas duas cores. O logo de serviço de terceiro mantém a cor oficial e usa a placa navy.

## Ícones de interface

A família de interface mora em `brand/ui/` e é outra grade: viewBox 24, traço 2, `stroke="currentColor"`,
`fill="none"`, pontas e juntas redondas. Sem cor fixa, texto, filtro, imagem nem script; o CSS pinta pelo
`currentColor`. Nome em inglês. Entram só os ícones que a interface usa hoje: `search`, `external-link` e
`chevron-right`; `refresh`, `close` e `arrow-left` só quando o front precisar.

A fonte é `brand/ui/`; `apps/brand-generator/ui/make_ui_icons.py` valida a família e copia os SVG para
`ansible/files/vps/host/apps/static/icons/ui/` (portal web e app Android). A Waybar e o Rofi seguem com o tema
do sistema.

## Identidade das duas marcas

`identity/` é a fonte única da marca própria: a Autonomia Tecnológica (teoria) e o Redemoinho
(prática). As duas usam a mesma construção, disco cheio com fita branca contínua e palavra
geométrica arredondada, e mudam só o matiz: roxo `#7C3AED` na AT, azul `#2563EB` no Redemoinho.
A assinatura principal é chapada, com a palavra na mesma cor do disco; o degradê da apresentação
antiga da AT fica só no vetor de referência.

A fórmula do símbolo do Redemoinho, as curvas, os ângulos, a tipografia e as variantes estão em
`identity/readme.md`, `identity/redemoinho/readme.md`, `identity/autonomia/readme.md` e
`identity/typography/readme.md`. Os SVG de `identity/<marca>/svg/` são fonte versionada; o
`make_logo.py` de cada marca prova que a fórmula ou o vetor oficial ainda os reproduz.

saiu do projeto e da barra; um cliente de mídia saiu do catálogo de ícones e de serviços.

## Identidade (Luna)

A identidade visual completa (princípios, rampas, papéis (a identidade é o escuro), tipografia, grade,
componentes e o mapa de cada plataforma (Sway, Ghostty, GTK, KDE/Dolphin, Firefox, Rofi/Wofi,
nwg-menu, Android, Web, Claude Code)) está em `design.md`. A marca das duas organizações próprias
está em `identity/` e o sistema de interface continua em `design.md`.

`tokens.json` é a fonte única legível por máquina. O artefato Android gerado
(`brand/dist/android/Luna.java` e `values/colors.xml`, copiado pelos `build.py` dos dois
APKs) e `ansible/files/vps/host/apps/static/app.css` repetem os valores, e `tests/brand/theme/test_tokens.py` cobra
a paridade: mudou cor, escala, grade ou fonte, muda o JSON primeiro e roda os testes. A UI do Linux
usa Noto Sans (`type.family`/`type.linux`) em Sway, Waybar, Rofi, Wofi, Dunst, GTK, KDE e portal; o
mono (`type.mono`) fica no terminal, no código e na CLI. Google Sans fica em `type.android` (UI dos
APKs e o mesmo portal no WebView).

Resumo: fundo navy `#061b31`/`#08161f`, superfície `#102a3a`, texto moon `#e6f3fa`, apoio steel
`#94aebf`, ação blue `#1d5f8a`, foco glow `#8fd0f0`; display 24/600, título 17/500, corpo 15/400,
rótulo 12/600 caixa alta; grade 4–32, raios 12/16, barra 6.

## Arquivos

| arquivo | o que é |
|---|---|
| `redemoinho.svg` | o símbolo: fonte de tudo. Editar só aqui |
| `brand/services/own/*.svg` | os ícones de serviço nossos e os placeholders pendentes (grade navy/moon), validados por `apps/brand-generator/services/make_services.py` |
| `brand/services/upstream/*.svg` | os logos oficiais de terceiro, verbatim, com sha256/licença/origem em `manifest.json` |
| `docs/brand/services.md` | classificação, procedência e receita para adicionar ou trocar um logo |
| `brand/ui/*.svg` | ícones de interface (viewBox 24, traço 2, `currentColor`): `search`, `external-link`, `chevron-right` |
| `AGENTS.md` | protocolo para uma LLM orquestrar a identidade: decide o passo e lê o resultado |
| `ICONS.md` | estrutura unificada de ícones: quatro classes e o contrato por plataforma |
| `RULES.md` | regras duras da identidade: o que é obrigatório, o que está cumprido e o que falta |
| `manifest.json` | manifesto de extração: o que é identidade, o que é consumidor e o que bloqueia |
| `DESIGN.md` | o sistema de design: regras, cor, tipografia, grade, componentes e plataformas |
| `tokens.json` | fonte única legível por máquina: paleta, rampas, papéis (escuro é a identidade), tipografia, grade, movimento, terminal, plataformas e papel de parede |
| `apps/brand-generator/apps/make_icons.py` | gera os PNG, o favicon, as camadas do adaptativo e a prévia; recusa SVG fora da grade |
| `apps/brand-generator/services/make_services.py` | classifica os 8, valida a grade própria, compõe o logo oficial na placa, gera a grade de prévia, as máscaras e os PNG, e sincroniza o portal |
| `apps/brand-generator/lib/svg_raster.py` | único ponto do raster: SVG para PNG e leitura/escrita de PNG |
| `apps/brand-generator/services/service_preview.py` | folha da grade e das máscaras com as miniaturas de 16, 32 e 48 px |
| `apps/brand-generator/ui/make_ui_icons.py` | valida os ícones de interface e copia os SVG para `ansible/files/vps/host/apps/static/icons/ui/`; `--check` compara byte a byte |
| `apps/brand-generator/theme/make_theme.py` | CLI fina: gera os temas de plataforma em `dist/` a partir de `tokens.json` |
| `apps/brand-generator/theme/` | pacote do gerador: `core.py` (tokens, cor/contraste e escrita), `generate.py` (montagem e `--check`) e um módulo por plataforma que só devolve texto/bytes |
| `apps/brand-generator/desktop/make_icon_theme.py` | gera o tema de ícones XDG e a variante chapada (`symbolic`) a partir de `brand/desktop/icons.json`; `--check` |
| `apps/brand-generator/Makefile` | sequência determinística da identidade: `generate`, `check`, `test` e `install-icons` |
| `docs/brand/desktop/desktop.md` | a fatia Linux desktop (Sway sobre Arch base): o que consome do tema e o contrato do tema XDG |
| `brand/desktop/icons.json` | manifesto do tema de ícones XDG: cada app, o ícone próprio ou o SVG oficial, a licença e a origem |
| `apps/brand-generator/desktop/install.sh` | instala o tema em `~/.local/share/icons/Redemoinho` como usuário; `--dry-run`, `--no-generate` e `--uninstall` |
| `desktop/app-menu.md` | menu de apps do Sway (nwg-menu; Rofi/Fuzzel/Wofi como alternativa); não é o launcher Android |
| `desktop/NOTICE.md` | marcas e licenças dos logos de terceiros |
| `desktop/symbolic/` | símbolos chapados desenhados por nós para apps sem `-symbolic` oficial |
| `brand/desktop/upstream/` | logos oficiais versionados quando o pacote não instala o SVG |
| `apps/brand-generator/desktop/claude-statusline.py` | status line do Claude Code (Python stdlib): modelo, repositório, branch e contexto, em ANSI truecolor da paleta |
| `apps/brand-generator/desktop/make_wallpaper.py` | gera o papel de parede de desktop (3840×2160 e 1920×1080) com o símbolo e os tokens |
| `tests/brand/apps/test_make_icons.py` | testes do script de ícones (formato, tamanhos, zona segura, recusa de SVG ruim) |
| `tests/brand/services/test_make_services.py` | testes dos serviços: 8 classificados, próprio na grade, oficial composto na caixa, sha256/licença, portal em dia |
| `tests/brand/ui/test_ui_icons.py` | testes da interface: viewBox 24, traço 2, `currentColor`, sem hex/texto/filtro, cópia byte a byte e `--check` |
| `tests/brand/desktop/test_make_wallpaper.py` | testes do papel de parede (tamanho, canto navy, halo e opacidade do traço) |
| `tests/brand/theme/test_tokens.py` | paridade de `tokens.json` com o artefato Android (`Luna.java`/`colors.xml`) e `app.css`, contraste e cores do HTML/manifest |
| `tests/brand/theme/test_theme.py` | testes da geração: arquivos esperados, cores, fontes, prefs e `--check` |
| `tests/brand/theme/test_theme_architecture.py` | freio da quebra: entrada fina, um módulo por plataforma, gerador não importa gerador e não escreve arquivo |
| `tests/brand/desktop/test_icon_theme.py` | testes do tema de ícones XDG e do `apps/brand-generator/desktop/make_icon_theme.py` |
| `tests/brand/lib/test_manifest.py` | testes do manifesto de extração |
| `tests/brand/desktop/test_security.py` | cobra a política de segurança e o endurecimento do gerador de ícones |
| `tests/brand/lib/test_userland.py` | cobra que a identidade é userland: nada de sudo ou escrita fora de `$HOME` |

## Como rodar

- Selecionar os temas dos agentes: no Claude Code, `/theme` e escolha `Redemoinho` (slug `custom:redemoinho`). A status line do Claude usa `redemoinho claude-statusline` em `statusLine.command`.
- Gerar os temas de plataforma (saída padrão `brand/dist/`, fora do git): `python3 apps/brand-generator/theme/make_theme.py`
- Outra pasta: `python3 apps/brand-generator/theme/make_theme.py --out <pasta>`
- Conferir se `brand/dist/` está atualizado: `python3 apps/brand-generator/theme/make_theme.py --check`
- Gerar o tema de ícones XDG e a variante chapada: `python3 apps/brand-generator/desktop/make_icon_theme.py` (e `--out <pasta>`)
- Conferir o tema de ícones XDG: `python3 apps/brand-generator/desktop/make_icon_theme.py --check`
- Instalar o tema de ícones no usuário: `bash apps/brand-generator/desktop/install.sh` (ou `make -C apps/brand-generator install-icons`)
- Sequência determinística da identidade: `make -C apps/brand-generator generate`, `make -C apps/brand-generator check`, `make -C apps/brand-generator test` e `make -C apps/brand-generator install-icons`
- Regerar ou conferir as assinaturas das duas marcas: `make -C apps/brand-generator identity` e `make -C apps/brand-generator identity-check`
- Regerar a palavra contornada do Redemoinho (precisa de `python-fonttools`): `make -C apps/brand-generator wordmark`; conferir: `make -C apps/brand-generator wordmark-check`
- Gerar os ícones: `python3 apps/brand-generator/apps/make_icons.py` (e `--out <pasta>`)
- Gerar as prévias dos serviços: `python3 apps/brand-generator/services/make_services.py` (e `--out <pasta>`)
- Conferir os 8 ícones de serviço, a grade e a cópia do portal: `python3 apps/brand-generator/services/make_services.py --check`
- Copiar os ícones de interface para o portal: `python3 apps/brand-generator/ui/make_ui_icons.py` (e `--out <pasta>`)
- Conferir a cópia dos ícones de interface byte a byte: `python3 apps/brand-generator/ui/make_ui_icons.py --check`
- Gerar o papel de parede de desktop: `python3 apps/brand-generator/desktop/make_wallpaper.py` (e `--out <pasta>`)
- Conferir se o papel de parede está atualizado: `python3 apps/brand-generator/desktop/make_wallpaper.py --check`
- Opacidade do traço (6–10%, padrão dos tokens): `--opacity 0.08`
- Aplicar no Sway: `dotfiles/home/.local/bin/sway-wallpaper` (ou `swaybg -i brand/dist/wallpapers/redemoinho-3840x2160.png -m fill`)
- Testes: `make -C apps/brand-generator test` (uma suíte por pasta: `python3 -m unittest discover -s tests/brand/<pasta> -p 'test_*.py'`)

Os scripts usam só a biblioteca padrão do Python; o `apps/brand-generator/theme/make_theme.py`, o `apps/brand-generator/desktop/make_wallpaper.py`,
o `apps/brand-generator/apps/make_icons.py` e o `apps/brand-generator/services/make_services.py` precisam do `rsvg-convert` (pacote librsvg) para os PNG;
o `apps/brand-generator/desktop/make_wallpaper.py` também precisa do ImageMagick (`magick` ou `convert`) para compor o traço
sobre o halo.

Saída de `brand/dist/`:

- `sway/redemoinho-colors.conf` e `sway/redemoinho-bar-colors.snippet`
- `waybar/style.css`
- `ghostty/redemoinho`
- `gtk-3.0/gtk.css` e `gtk-4.0/gtk.css`
- `kde/Redemoinho.colors`
- `kde/fonts.ini` (fontes do `kdeglobals`)
- `firefox/user.js` e `firefox/chrome/userChrome.css`
- `rofi/redemoinho.rasi` e `wofi/style.css`
- `yazi/theme.toml`
- `claude/redemoinho.json` (tema custom para `~/.claude/themes/`)
- `web/tokens.css`
- `android/values/colors.xml` e `android/Luna.java` (o artefato escuro do APK do painel)
- `wallpapers/redemoinho-1080x2400.{svg,png}` (genérica) e `redemoinho-1080x2340.{svg,png}` (A17)
- `wallpapers/redemoinho-3840x2160.png` e `redemoinho-1920x1080.png` (desktop 16:9, por `apps/brand-generator/desktop/make_wallpaper.py`)
- `preview.html`

O `user.js` e o `userChrome.css` do Firefox são cobertos por geração e pelas variáveis de cor
cobradas em `tests/brand/theme/test_theme_surfaces.py`; a aparência final depende do Firefox.

Saída de `apps/brand-generator/apps/make_icons.py`: `redemoinho-{16,32,48,180,192,512}.png`, `favicon.ico` (16, 32, 48),
`favicon-32.png`, `adaptive-{background,foreground}.png` (432 px),
`waybar/redemoinho.png` (96 px, só o traço em fundo transparente para a Waybar) e
`preview-masks.png` (círculo, squircle e quadrado arredondado, mais as miniaturas reais de 16, 32 e 48).

Saída de `apps/brand-generator/services/make_services.py` (em `brand/dist/services/`): `grid.png` (os 9 ícones (8 serviços
e o símbolo) em 96 px, com nome e miniaturas reais de 16, 32 e 48 px, mais a de 16 ampliada 4×
em vizinho mais próximo), `masks-<nome>.png` de cada serviço (círculo, squircle e quadrado
arredondado, com as miniaturas de 16, 32 e 48), `svg/<nome>.svg` composto e `<nome>-512.png` de
cada ícone. A mesma composição é gravada em `ansible/files/vps/host/apps/static/icons/`.

Saída de `apps/brand-generator/ui/make_ui_icons.py`: cópia byte a byte de `brand/ui/*.svg` em
`ansible/files/vps/host/apps/static/icons/ui/`, servida pelo portal (não passa por `dist/`).

O `DESIGN.md` tem os comandos de aplicação de cada arquivo. O `dist/` é regenerável e fica fora do
git; o que for adotado de vez entra no `dotfiles/` ou por um item próprio, sempre a
partir dos tokens. Hoje o `dotfiles/` já adotou `sway/redemoinho-colors.conf`, `waybar/style.css`,
`rofi/redemoinho.rasi`, `ghostty/redemoinho` e `gtk-{3,4}.0/gtk.css`; o `tests/brand/theme/test_tokens.py`
cobra que essas cópias sejam idênticas ao gerado.
