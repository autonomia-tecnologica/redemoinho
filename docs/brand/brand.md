# brand

Os ícones da rede Redemoinho: o símbolo (espiral), os ícones dos serviços e a família de
interface da web/Android. Esta pasta é a regra: quem desenha um ícone novo segue o que está
aqui.

Contrato da camada (responsabilidade, proibições, donos de efeito e caminhos-chave): [`ARCH.md`](ARCH.md).

## Regra (<usuario>)

- A identidade do Redemoinho é separada da de qualquer organização: nada de site ou marca de terceiros entra aqui.
- Todo ícone nasce vetorial (SVG), quadrado, com o desenho dentro da zona segura do ícone adaptativo do Android.
- PNG e mipmap saem sempre do SVG, pelo `apps/make_icons.py`; nunca desenhados à parte.

## Grade

Viewbox 108 × 108 (o ícone adaptativo de 108 dp). Feito à mão, só `path` e um `rect` de fundo: sem texto, filtro,
imagem nem script (o script recusa).

| item | valor |
|---|---|
| zona segura | círculo de 66/108 (diâmetro) no centro (54, 54), raio 33. O traço inteiro, com a espessura, fica dentro dele. É limite máximo, não tamanho alvo |
| tamanho óptico | no ícone adaptativo (APK e pacote do Kvaesitso), o desenho é reduzido por `72/108` em torno de (54, 54) para ocupar a mesma fração da janela visível (72 de 108) que ocupa no tile de 108 do portal |
| espessura do traço | 7 (em 108): em 16 px dá ~1 px, legível |
| desenho | símbolo: dois braços em espiral de Arquimedes (raio cai em ritmo constante de 27 a 7 em 7/8 de volta), um girado 180° do outro, enganchados no centro sem se tocar (folga mínima 3,8 entre os traços). Escolhido pelo <usuario> (30/11/2026) depois de comparar espiral única, espirais abertas, braços encostados, inclinação e ponta entortada: fica o reto. Gerado por amostragem (polilinha), não à mão. Em ícone de serviço, folga mínima de 3 entre traços e raio de curva de pelo menos 4 |
| fundo | quadrado cheio, sem cantos arredondados (o Android e o iOS arredondam). Cor `#10304b` (navy) |
| traço | `#e6f3fa` (moon), `stroke-linecap` e `stroke-linejoin` redondos |
| cores por ícone | só navy e moon. Steel, blue e glow não entram no ícone: ficam na interface (ver Dúvidas) |
| monocromático | só o traço, com fundo transparente; o sistema pinta pelo alfa |

Os ícones de serviço próprios e os de app (`apps/`) usam a mesma grade, o mesmo traço e as mesmas duas cores. O logo de serviço de terceiro mantém a cor oficial e usa a placa navy.

## Ícones de interface

A família de interface mora em `ui/` e é outra grade: viewBox 24, traço 2, `stroke="currentColor"`,
`fill="none"`, pontas e juntas redondas. Sem cor fixa, texto, filtro, imagem nem script; o CSS pinta pelo
`currentColor`. Nome em inglês. Entram só os ícones que a interface usa hoje: `search`, `external-link` e
`chevron-right`; `refresh`, `close` e `arrow-left` só quando o front precisar.

A fonte é `ui/`; `ui/make_ui_icons.py` valida a família e copia os SVG para
`hosts/vps/host/apps/static/icons/ui/` (portal web e app Android). A Waybar e o Rofi seguem com o tema
do sistema.

## Identidade (Luna)

A identidade visual completa (princípios, rampas, papéis (a identidade é o escuro), tipografia, grade,
componentes e o mapa de cada plataforma (Sway, Ghostty, GTK, KDE/Dolphin, Firefox, Rofi/Wofi,
nwg-menu, Android, Web, Herdr, OpenCode, Claude Code)) está em `DESIGN.md`.

`tokens.json` é a fonte única legível por máquina. O artefato Android gerado
(`brand/dist/android/Luna.java` e `values/colors.xml`, copiado pelos `build.py` dos dois
APKs) e `hosts/vps/host/apps/static/app.css` repetem os valores, e `theme/tests/test_tokens.py` cobra
a paridade: mudou cor, escala, grade ou fonte, muda o JSON primeiro e roda os testes. A fonte é mono em
`type.linux` (Sway, Waybar, Rofi, Wofi, Dunst, terminal, GTK e portal no desktop) e Google Sans em
`type.android` (UI dos APKs e o mesmo portal no WebView).

Resumo: fundo navy `#061b31`/`#08161f`, superfície `#102a3a`, texto moon `#e6f3fa`, apoio steel
`#94aebf`, ação blue `#1d5f8a`, foco glow `#8fd0f0`; display 24/600, título 17/500, corpo 15/400,
rótulo 12/600 caixa alta; grade 4–32, raios 12/16, barra 6.

## Arquivos

| arquivo | o que é |
|---|---|
| `redemoinho.svg` | o símbolo: fonte de tudo. Editar só aqui |
| `apps/alertas.svg` | ícone do app Alertas (o sino), na mesma grade dos ícones de serviço |
| `services/own/*.svg` | os ícones de serviço nossos e os placeholders pendentes (grade navy/moon), validados por `services/make_services.py` |
| `services/upstream/*.svg` | os logos oficiais de terceiro, verbatim, com sha256/licença/origem em `manifest.json` |
| `docs/brand/services.md` | classificação, procedência e receita para adicionar ou trocar um logo |
| `ui/*.svg` | ícones de interface (viewBox 24, traço 2, `currentColor`): `search`, `external-link`, `chevron-right` |
| `AGENTS.md` | protocolo para uma LLM orquestrar a identidade: decide o passo e lê o resultado |
| `ICONS.md` | estrutura unificada de ícones: quatro classes e o contrato por plataforma |
| `RULES.md` | regras duras da identidade: o que é obrigatório, o que está cumprido e o que falta |
| `manifest.json` | manifesto de extração: o que é identidade, o que é consumidor e o que bloqueia |
| `DESIGN.md` | o sistema de design: regras, cor, tipografia, grade, componentes e plataformas |
| `tokens.json` | fonte única legível por máquina: paleta, rampas, papéis (escuro é a identidade), tipografia, grade, movimento, terminal, plataformas e papel de parede |
| `apps/make_icons.py` | gera os PNG, o favicon, as camadas do adaptativo e a prévia; recusa SVG fora da grade |
| `services/make_services.py` | classifica os 16, valida a grade própria, compõe o logo oficial na placa, gera a grade de prévia, as máscaras e os PNG, e sincroniza o portal |
| `lib/svg_raster.py` | único ponto do raster: SVG para PNG e leitura/escrita de PNG |
| `services/service_preview.py` | folha da grade e das máscaras com as miniaturas de 16, 32 e 48 px |
| `ui/make_ui_icons.py` | valida os ícones de interface e copia os SVG para `hosts/vps/host/apps/static/icons/ui/`; `--check` compara byte a byte |
| `theme/make_theme.py` | CLI fina: gera os temas de plataforma em `dist/` a partir de `tokens.json` |
| `theme/` | pacote do gerador: `core.py` (tokens, cor/contraste e escrita), `generate.py` (montagem e `--check`) e um módulo por plataforma que só devolve texto/bytes |
| `desktop/make_icon_theme.py` | gera o tema de ícones XDG e a variante chapada (`symbolic`) a partir de `desktop/icons.json`; `--check` |
| `Makefile` | sequência determinística da identidade: `generate`, `check`, `test` e `install-icons` |
| `herdr/install_herdr.py` | mescla só o bloco `[theme]` no `config.toml` do Herdr, com backup e `--check` |
| `docs/brand/herdr.md` | contrato visual do Herdr como consumidor da marca: o que consome, o perfil opt-in e como aplicar |
| `herdr/ui.toml` | perfil de tela principal do Herdr, opt-in: sidebar compacta, linhas mínimas, sem barra com uma aba só e sem som |
| `docs/brand/desktop/desktop.md` | a fatia Linux desktop (Sway sobre Arch base): o que consome do tema e o contrato do tema XDG |
| `desktop/icons.json` | manifesto do tema de ícones XDG: cada app, o ícone próprio ou o SVG oficial, a licença e a origem |
| `desktop/install.sh` | instala o tema em `~/.local/share/icons/Redemoinho` como usuário; `--dry-run`, `--no-generate` e `--uninstall` |
| `desktop/app-menu.md` | menu de apps do Sway (nwg-menu; Rofi/Fuzzel/Wofi como alternativa); não é o launcher Android |
| `desktop/NOTICE.md` | marcas e licenças dos logos de terceiros |
| `desktop/symbolic/` | símbolos chapados desenhados por nós para apps sem `-symbolic` oficial |
| `desktop/upstream/` | logos oficiais versionados quando o pacote não instala o SVG |
| `desktop/claude-statusline.py` | status line do Claude Code (Python stdlib): modelo, repositório, branch e contexto, em ANSI truecolor da paleta |
| `desktop/make_wallpaper.py` | gera o papel de parede de desktop (3840×2160 e 1920×1080) com o símbolo e os tokens |
| `android/make_android_iconpack.py` | gera o pacote ADW do Kvaesitso e o APK separado; `--check` compara sem escrever |
| `docs/brand/android/android.md` | a porta Android: o launcher Kvaesitso, o contrato da tela principal, o pacote de ícones e a aplicação no aparelho |
| `android/launchers.md` | a escolha do launcher Android (Kvaesitso) e o que ele lê do pacote ADW |
| `android/iconpack/` | pacote ADW gerado: `appfilter.xml`, `drawable.xml`, `iconpack.xml`, `AndroidManifest.xml` e os drawables adaptativos |
| `apps/tests/test_make_icons.py` | testes do script de ícones (formato, tamanhos, zona segura, recusa de SVG ruim) |
| `services/tests/test_make_services.py` | testes dos serviços: 16 classificados, próprio na grade, oficial composto na caixa, sha256/licença, portal em dia |
| `ui/tests/test_ui_icons.py` | testes da interface: viewBox 24, traço 2, `currentColor`, sem hex/texto/filtro, cópia byte a byte e `--check` |
| `desktop/tests/test_make_wallpaper.py` | testes do papel de parede (tamanho, canto navy, halo e opacidade do traço) |
| `theme/tests/test_tokens.py` | paridade de `tokens.json` com o artefato Android (`Luna.java`/`colors.xml`) e `app.css`, contraste e cores do HTML/manifest |
| `theme/tests/test_theme.py` | testes da geração: arquivos esperados, cores, fontes, prefs e `--check` |
| `theme/tests/test_theme_architecture.py` | freio da quebra: entrada fina, um módulo por plataforma, gerador não importa gerador e não escreve arquivo |
| `herdr/tests/test_herdr.py` | testes do merge do Herdr: preserva `[keys]`/`[ui]`, troca `[theme*]`, idempotência e `--check` |
| `herdr/tests/test_herdr_identity.py` | testes do contrato do Herdr: fragmento só com tokens da marca, `ui.toml` válido e instalação determinística |
| `android/tests/test_android_iconpack.py` | testes do pacote Android e do `android/make_android_iconpack.py` (ADW, camadas, APK e `--check`) |
| `desktop/tests/test_icon_theme.py` | testes do tema de ícones XDG e do `desktop/make_icon_theme.py` |
| `lib/tests/test_manifest.py` | testes do manifesto de extração |
| `desktop/tests/test_security.py` | cobra a política de segurança e o endurecimento do gerador de ícones |
| `lib/tests/test_userland.py` | cobra que a identidade é userland: nada de sudo ou escrita fora de `$HOME` |

## Como rodar

- Aplicar tudo no desktop (gera, copia com backup e recarrega, inclusive o Herdr): `~/.local/bin/redemoinho theme` (ou `tools/redemoinho-cli/src/theme_cmd.py`); `--dry-run`, `--no-reload`, `--firefox` (tema e papel de parede nativos)
- Selecionar os temas dos agentes: no Claude Code, `/theme` e escolha `Redemoinho` (slug `custom:redemoinho`); no OpenCode, `Ctrl+P` → Open settings → Theme → `redemoinho` (ou `theme.name` em `~/.config/opencode/cli.json`). A status line do Claude usa `redemoinho claude-statusline` em `statusLine.command`.
- Gerar os temas de plataforma (saída padrão `brand/dist/`, fora do git): `python3 brand/theme/make_theme.py`
- Outra pasta: `python3 brand/theme/make_theme.py --out <pasta>`
- Conferir se `brand/dist/` está atualizado: `python3 brand/theme/make_theme.py --check`
- Gerar o tema de ícones XDG e a variante chapada: `python3 brand/desktop/make_icon_theme.py` (e `--out <pasta>`)
- Conferir o tema de ícones XDG: `python3 brand/desktop/make_icon_theme.py --check`
- Instalar o tema de ícones no usuário: `bash brand/desktop/install.sh` (ou `make -C brand install-icons`)
- Sequência determinística da identidade: `make -C brand generate`, `make -C brand check`, `make -C brand test` e `make -C brand install-icons`
- Aplicar o tema no Herdr (preserva `[keys]`/`[ui]`, com backup): `python3 brand/herdr/install_herdr.py --fragment brand/dist/herdr/redemoinho.toml --target ~/.config/herdr/config.toml`; `--check` e `--dry-run`
- Perfil de tela do Herdr (opt-in): mesclar as chaves de `brand/herdr/ui.toml` no `[ui]` do `~/.config/herdr/config.toml`, mantendo o que já existe, e validar com `herdr config check`; o `herdr/install_herdr.py` não toca em `[ui]` e não há merge automático
- Gerar o pacote Android (ADW do Kvaesitso): `python3 brand/android/make_android_iconpack.py` (e `--apk --sdk "$ANDROID_SDK_ROOT"` para o APK separado)
- Conferir o pacote Android sem escrever: `python3 brand/android/make_android_iconpack.py --check`
- Gerar os ícones: `python3 brand/apps/make_icons.py` (e `--out <pasta>`)
- Gerar as prévias dos serviços: `python3 brand/services/make_services.py` (e `--out <pasta>`)
- Conferir os 16 ícones de serviço, a grade e a cópia do portal: `python3 brand/services/make_services.py --check`
- Copiar os ícones de interface para o portal: `python3 brand/ui/make_ui_icons.py` (e `--out <pasta>`)
- Conferir a cópia dos ícones de interface byte a byte: `python3 brand/ui/make_ui_icons.py --check`
- Gerar o papel de parede de desktop: `python3 brand/desktop/make_wallpaper.py` (e `--out <pasta>`)
- Conferir se o papel de parede está atualizado: `python3 brand/desktop/make_wallpaper.py --check`
- Opacidade do traço (6–10%, padrão dos tokens): `--opacity 0.08`
- Aplicar no Sway: `dotfiles/home/.local/bin/sway-wallpaper` (ou `swaybg -i brand/dist/wallpapers/redemoinho-3840x2160.png -m fill`)
- Testes: `make -C brand test` (uma suíte por pasta: `python3 -m unittest discover -s brand/<pasta>/tests -p 'test_*.py'`)

Os scripts usam só a biblioteca padrão do Python; o `theme/make_theme.py`, o `desktop/make_wallpaper.py`,
o `apps/make_icons.py` e o `services/make_services.py` precisam do `rsvg-convert` (pacote librsvg) para os PNG;
o `desktop/make_wallpaper.py` também precisa do ImageMagick (`magick` ou `convert`) para compor o traço
sobre o halo.

Saída de `brand/dist/`:

- `sway/redemoinho-colors.conf` e `sway/redemoinho-bar-colors.snippet`
- `waybar/style.css`
- `ghostty/redemoinho`
- `gtk-3.0/gtk.css` e `gtk-4.0/gtk.css`
- `kde/Redemoinho.colors`
- `firefox/user.js` (tema e papel de parede nativos)
- `rofi/redemoinho.rasi` e `wofi/style.css`
- `yazi/theme.toml`
- `herdr/redemoinho.toml` (fragmento `[theme]` mesclado pelo `herdr/install_herdr.py`)
- `opencode/redemoinho.json` (tema V2 para `~/.config/opencode/themes/`)
- `claude/redemoinho.json` (tema custom para `~/.claude/themes/`)
- `web/tokens.css`
- `android/values/colors.xml` e `android/Luna.java` (o artefato escuro dos dois APKs)
- `wallpapers/redemoinho-1080x2400.{svg,png}` (genérica) e `redemoinho-1080x2340.{svg,png}` (A17)
- `wallpapers/redemoinho-3840x2160.png` e `redemoinho-1920x1080.png` (desktop 16:9, por `desktop/make_wallpaper.py`)
- `preview.html`

O `user.js` do Firefox não tem teste automatizado de aparência, só a geração e as duas preferências
cobradas em `theme/tests/test_theme_surfaces.py`.

Saída de `apps/make_icons.py`: `redemoinho-{16,32,48,180,192,512}.png`, `favicon.ico` (16, 32, 48),
`favicon-32.png`, `adaptive-{background,foreground,monochrome}.png` (432 px),
`waybar/redemoinho.png` (96 px, só o traço em fundo transparente para a Waybar) e
`preview-masks.png` (círculo, squircle e quadrado arredondado, mais as miniaturas reais de 16, 32 e 48).

Saída de `services/make_services.py` (em `brand/dist/services/`): `grid.png` (os 17 ícones (16 serviços
e o símbolo) em 96 px, com nome e miniaturas reais de 16, 32 e 48 px, mais a de 16 ampliada 4×
em vizinho mais próximo), `masks-<nome>.png` de cada serviço (círculo, squircle e quadrado
arredondado, com as miniaturas de 16, 32 e 48), `svg/<nome>.svg` composto e `<nome>-512.png` de
cada ícone. A mesma composição é gravada em `hosts/vps/host/apps/static/icons/`.

Saída de `ui/make_ui_icons.py`: cópia byte a byte de `brand/ui/*.svg` em
`hosts/vps/host/apps/static/icons/ui/`, servida pelo portal (não passa por `dist/`).

O `DESIGN.md` tem os comandos de aplicação de cada arquivo. O `dist/` é regenerável e fica fora do
git; o que for adotado de vez entra no `dotfiles/` ou por um item próprio, sempre a
partir dos tokens. Hoje o `dotfiles/` já adotou `sway/redemoinho-colors.conf`, `waybar/style.css`,
`rofi/redemoinho.rasi`, `ghostty/redemoinho` e `gtk-{3,4}.0/gtk.css`; o `theme/tests/test_tokens.py`
cobra que essas cópias sejam idênticas ao gerado.
