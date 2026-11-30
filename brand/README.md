# brand

Os ícones da rede Redemoinho: o símbolo (espiral), os ícones dos serviços () e a família de
interface da web/Android (). Esta pasta é a regra: quem desenha um ícone novo segue o que está
aqui.

## Regra (Fulano Exemplo)

- A identidade do Redemoinho é separada da do organizacao-anterior: nada do site ou da marca do AT entra aqui.
- Todo ícone nasce vetorial (SVG), quadrado, com o desenho dentro da zona segura do ícone adaptativo do Android.
- PNG e mipmap saem sempre do SVG, pelo `make_icons.py`; nunca desenhados à parte.

## Grade

Viewbox 108 × 108 (o ícone adaptativo de 108 dp). Feito à mão, só `path` e um `rect` de fundo: sem texto, filtro,
imagem nem script (o script recusa).

| item | valor |
|---|---|
| zona segura | círculo de 66/108 (diâmetro) no centro (54, 54), raio 33. O traço inteiro, com a espessura, fica dentro dele |
| espessura do traço | 7 (em 108): em 16 px dá ~1 px, legível |
| desenho | símbolo: dois braços em espiral de Arquimedes (raio cai em ritmo constante de 27 a 7 em 7/8 de volta), um girado 180° do outro, enganchados no centro sem se tocar (folga mínima 3,8 entre os traços). Escolhido pelo Fulano Exemplo (30/11/2026) depois de comparar espiral única, espirais abertas, braços encostados, inclinação e ponta entortada: fica o reto. Gerado por amostragem (polilinha), não à mão. Em ícone de serviço, folga mínima de 3 entre traços e raio de curva de pelo menos 4 |
| fundo | quadrado cheio, sem cantos arredondados (o Android e o iOS arredondam). Cor `#10304b` (navy) |
| traço | `#e6f3fa` (moon), `stroke-linecap` e `stroke-linejoin` redondos |
| cores por ícone | só navy e moon. Steel, blue e glow não entram no ícone: ficam na interface (ver Dúvidas) |
| monocromático | só o traço, com fundo transparente; o sistema pinta pelo alfa |

Os ícones de serviço () e os de app (`apps/`, ) usam a mesma grade, o mesmo traço e as mesmas duas cores.

## Ícones de interface

A família de interface mora em `ui/` () e é outra grade: viewBox 24, traço 2, `stroke="currentColor"`,
`fill="none"`, pontas e juntas redondas. Sem cor fixa, texto, filtro, imagem nem script; o CSS pinta pelo
`currentColor`. Nome em inglês. Entram só os ícones que a interface usa hoje: `search`, `external-link` e
`chevron-right`; `refresh`, `close` e `arrow-left` só quando o front precisar.

A fonte é `ui/`; `make_ui_icons.py` valida a família e copia os SVG para
`hosts/vps/host/apps/static/icons/ui/` (portal web e app Android). A Waybar e o Rofi seguem com o tema
do sistema até o .

## Identidade (Luna)

A identidade visual completa — princípios, rampas, papéis claro/escuro, tipografia, grade,
componentes e o mapa de cada plataforma (Sway, Ghostty, GTK, KDE/Dolphin, Firefox, Rofi/Wofi,
Android, Web, Herdr, OpenCode, Claude Code) — está em `DESIGN.md`.

`tokens.json` é a fonte única legível por máquina. `apps/alertas/.../Theme.java` e
`hosts/vps/host/apps/static/app.css` repetem os valores, e `tests/test_tokens.py` cobra a paridade:
mudou cor, escala ou grade, muda o JSON primeiro e roda os testes.

Resumo: fundo navy `#061b31`/`#08161f`, superfície `#102a3a`, texto moon `#e6f3fa`, apoio steel
`#94aebf`, ação blue `#1d5f8a`, foco glow `#8fd0f0`; display 24/600, título 17/500, corpo 15/400,
rótulo 12/600 caixa alta; grade 4–32, raios 12/16, barra 6. O Lauda fica fora da suíte.

## Arquivos

| arquivo | o que é |
|---|---|
| `redemoinho.svg` | o símbolo: fonte de tudo. Editar só aqui |
| `apps/alertas.svg` | ícone do app Alertas (o sino), na mesma grade dos ícones de serviço |
| `ui/*.svg` | ícones de interface (viewBox 24, traço 2, `currentColor`): `search`, `external-link`, `chevron-right` |
| `DESIGN.md` | o sistema de design: regras, cor, tipografia, grade, componentes e plataformas |
| `tokens.json` | fonte única legível por máquina: paleta, rampas, papéis claro/escuro, tipografia, grade, movimento, terminal, plataformas e papel de parede |
| `make_icons.py` | gera os PNG, o favicon, as camadas do adaptativo e a prévia; recusa SVG fora da grade |
| `make_services.py` | valida os 17 ícones de serviço contra a grade e gera a grade de prévia, as máscaras e os PNG 512 de inspeção |
| `make_ui_icons.py` | valida os ícones de interface e copia os SVG para `hosts/vps/host/apps/static/icons/ui/`; `--check` compara byte a byte |
| `make_theme.py` | gera os temas de plataforma em `dist/` e a variante preto e branco em `dist/mono/` a partir de `tokens.json` |
| `install_herdr.py` | mescla só o bloco `[theme]` no `config.toml` do Herdr, com backup e `--check` |
| `desktop/claude-statusline.py` | status line do Claude Code (Python stdlib): modelo, repositório, branch e contexto, em ANSI truecolor da paleta |
| `make_wallpaper.py` | gera o papel de parede de desktop (3840×2160 e 1920×1080) com o símbolo e os tokens |
| `tests/test_make_icons.py` | testes do script de ícones (formato, tamanhos, zona segura, recusa de SVG ruim) |
| `tests/test_make_services.py` | testes da grade dos serviços: os 17 passam, tamanho das prévias e recusa de SVG fora da zona segura ou com cor errada |
| `tests/test_ui_icons.py` | testes da interface: viewBox 24, traço 2, `currentColor`, sem hex/texto/filtro, cópia byte a byte e `--check` |
| `tests/test_make_wallpaper.py` | testes do papel de parede (tamanho, canto navy, halo e opacidade do traço) |
| `tests/test_tokens.py` | paridade de `tokens.json` com `Theme.java` e `app.css`, contraste e cores do HTML/manifest |
| `tests/test_theme.py` | testes da geração: arquivos esperados, cores, fontes, prefs e `--check` |
| `tests/test_herdr.py` | testes do merge do Herdr: preserva `[keys]`/`[ui]`, troca `[theme*]`, idempotência e `--check` |

## Como rodar

- Aplicar tudo no desktop (gera, copia com backup e recarrega, inclusive o Herdr): `~/.local/bin/redemoinho-theme` (ou `dotfiles/home/.local/bin/redemoinho-theme`); `--dry-run`, `--no-reload`, `--firefox`
- Selecionar os temas dos agentes: no Claude Code, `/theme` e escolha `Redemoinho` (slug `custom:redemoinho`); no OpenCode, `Ctrl+P` → Open settings → Theme → `redemoinho` (ou `theme.name` em `~/.config/opencode/cli.json`). A status line do Claude usa `~/.local/bin/redemoinho-claude-statusline` em `statusLine.command`.
- Gerar os temas coloridos e a variante mono (saída padrão `brand/dist/`, fora do git): `python3 brand/make_theme.py`
- Outra pasta: `python3 brand/make_theme.py --out <pasta>`
- Conferir se `brand/dist/` e `brand/dist/mono/` estão atualizados: `python3 brand/make_theme.py --check`
- Aplicar o tema no Herdr (preserva `[keys]`/`[ui]`, com backup): `python3 brand/install_herdr.py --fragment brand/dist/herdr/redemoinho.toml --target ~/.config/herdr/config.toml`; `--check` e `--dry-run`
- Gerar os ícones: `python3 brand/make_icons.py` (e `--out <pasta>`)
- Gerar as prévias dos serviços: `python3 brand/make_services.py` (e `--out <pasta>`)
- Conferir os 17 ícones de serviço contra a grade: `python3 brand/make_services.py --check`
- Copiar os ícones de interface para o portal: `python3 brand/make_ui_icons.py` (e `--out <pasta>`)
- Conferir a cópia dos ícones de interface byte a byte: `python3 brand/make_ui_icons.py --check`
- Gerar o papel de parede de desktop: `python3 brand/make_wallpaper.py` (e `--out <pasta>`)
- Conferir se o papel de parede está atualizado: `python3 brand/make_wallpaper.py --check`
- Opacidade do traço (6–10%, padrão dos tokens): `--opacity 0.08`
- Aplicar no Sway: `dotfiles/home/.local/bin/sway-wallpaper` (ou `swaybg -i brand/dist/wallpapers/redemoinho-3840x2160.png -m fill`)
- Testes: `python3 -m unittest discover -s brand/tests -p 'test_*.py'`

Os scripts usam só a biblioteca padrão do Python; o `make_theme.py`, o `make_wallpaper.py`,
o `make_icons.py` e o `make_services.py` precisam do `rsvg-convert` (pacote librsvg) para os PNG;
o `make_wallpaper.py` também precisa do ImageMagick (`magick` ou `convert`) para compor o traço
sobre o halo.

Saída de `brand/dist/`:

- `sway/redemoinho-colors.conf` e `sway/redemoinho-bar-colors.snippet`
- `waybar/style.css`
- `ghostty/redemoinho`
- `gtk-3.0/{gtk,gtk-light}.css` e `gtk-4.0/{gtk,gtk-light}.css`
- `kde/Redemoinho.colors` e `kde/RedemoinhoLight.colors`
- `firefox/{userChrome.css,userContent.css,user.js}`
- `rofi/redemoinho.rasi` e `wofi/style.css`
- `yazi/theme.toml`
- `herdr/redemoinho.toml` (fragmento `[theme]` mesclado pelo `install_herdr.py`)
- `opencode/redemoinho.json` (tema V2 para `~/.config/opencode/themes/`)
- `claude/redemoinho.json` (tema custom para `~/.claude/themes/`)
- `web/tokens.css`
- `android/values/colors.xml` e `android/values-night/colors.xml`
- `wallpapers/redemoinho-1080x2400.{svg,png}`
- `wallpapers/redemoinho-3840x2160.png` e `redemoinho-1920x1080.png` (desktop 16:9, por `make_wallpaper.py`)
- `preview.html`

A variante preto e branco sai em `brand/dist/mono/` na mesma rodada, com os mesmos caminhos
relativos de Sway, Waybar, Rofi, Ghostty, GTK 3/4, KDE, Firefox e yazi. Ela não é uma segunda
paleta: `mono_tokens()` converte cada cor hexadecimal de `tokens.json` no cinza de mesma
luminância relativa (WCAG), então os pares de `tests/test_tokens.py` mantêm o contraste. O papel
de parede fica fora da variante nesta fatia. A chrome do Firefox não tem teste automatizado de
aparência, só a geração e os seletores cobrados em `tests/test_theme.py`.

Saída de `make_icons.py`: `redemoinho-{16,32,48,180,192,512}.png`, `favicon.ico` (16, 32, 48),
`favicon-32.png`, `adaptive-{background,foreground,monochrome}.png` (432 px),
`waybar/redemoinho.png` (96 px, só o traço em fundo transparente para a Waybar) e
`preview-masks.png` (círculo, squircle e quadrado arredondado, mais as miniaturas reais de 16, 32 e 48).

Saída de `make_services.py` (em `brand/dist/services/`): `grid.png` (os 18 ícones — 17 serviços
e o símbolo — em 96 px, com nome e miniaturas reais de 16, 32 e 48 px, mais a de 16 ampliada 4×
em vizinho mais próximo), `masks-{photos,streaming,subtitles}.png` (círculo, squircle e quadrado
arredondado, com as miniaturas de 16, 32 e 48) e `<nome>-512.png` de cada ícone.

Saída de `make_ui_icons.py`: cópia byte a byte de `brand/ui/*.svg` em
`hosts/vps/host/apps/static/icons/ui/`, servida pelo portal (não passa por `dist/`).

O `DESIGN.md` tem os comandos de aplicação de cada arquivo. O `dist/` é regenerável e fica fora do
git; o que for adotado de vez entra no `dotfiles/` pelo  ou por um item próprio, sempre a
partir dos tokens. Hoje o `dotfiles/` já adotou `sway/redemoinho-colors.conf`, `waybar/style.css`,
`rofi/redemoinho.rasi`, `ghostty/redemoinho` e `gtk-{3,4}.0/gtk.css`; o `tests/test_tokens.py`
cobra que essas cópias sejam idênticas ao gerado.
