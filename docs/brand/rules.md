# Regras duras da identidade Redemoinho

Estas são as regras que não se negociam ao desenhar, gerar ou aplicar a identidade. O
`DESIGN.md` explica o sistema; este arquivo diz o que é obrigatório, o que está cumprido hoje e o
que ainda falta. Regra que não dá para cobrar não é regra: cada uma tem um teste ou um comando.
A estrutura de ícones por classe e plataforma está em `ICONS.md`.

## R1. Vetor antes de raster

- **Regra:** todo ícone, logo e símbolo nasce em SVG editável. PNG, favicon, ICO e mipmap são
  derivados do SVG pelo gerador; nunca são fonte.
- **Hoje:** cumprido em `brand/redemoinho.svg`, `apps/brand-generator/apps/`, `brand/services/` e `brand/ui/`;
  os PNG de `brand/dist/` são saída.
- **Cobrança:** `apps/brand-generator/apps/make_icons.py`, `apps/brand-generator/services/make_services.py` e `apps/brand-generator/ui/make_ui_icons.py` recusam `<image>`, filtro,
  texto e raster na fonte.

## R2. Logo oficial para app de terceiro

- **Regra:** app que não é nosso usa o logo oficial vetorial do próprio app, como ele publica.
  Não redesenhar, não traçar por cima, não recolorir, não trocar a forma.
- **Hoje:** os 8 serviços do núcleo estão classificados: 7 usam o logo oficial em
  `brand/services/upstream/` (origem e licença no `manifest.json`) e LanguageTool segue `pendente`,
  com placeholder nosso, por não publicar logo vetorial.
- **Cobrança:** `brand/desktop/icons.json` exige `upstream` e `license` em toda entrada de
  terceiro; `manifest.json` (`services.items`) faz o mesmo para os serviços e cobra o `sha256`;
  `apps/brand-generator/desktop/make_icon_theme.py` e `apps/brand-generator/services/make_services.py` só aceitam SVG e preservam as cores do arquivo de origem.

## R3. Cores: marca no nosso, original no de terceiro

- **Regra:** o que é nosso usa a paleta da marca: ícones e interface em navy, moon, steel, blue,
  glow e teal; a marca própria em `identity/` usa o roxo e o azul de `palette.json`. O logo de
  terceiro mantém as cores oficiais; a unificação é a placa navy e a grade, não a recoloração.
- **Hoje:** cumprido nos ícones próprios (só navy/moon), nos logos oficiais de
  `brand/services/upstream/` (cor original na placa navy) e no tema de ícones XDG (placa
  `#10304b`, logo intacto).
- **Cobrança:** `apps/brand-generator/services/make_services.py` recusa cor fora de navy/moon nos ícones próprios;
  `apps/brand-generator/desktop/make_icon_theme.py` não altera `fill`/`stroke` do SVG de origem.

## R3a. Chapado só onde a plataforma pinta

- **Regra:** onde a plataforma permite mudar só a cor (ícone `-symbolic` do GTK, `mask-image` com
  `currentColor` na web) usar o mecanismo nativo. O ícone colorido oficial continua sendo o
  principal. App de terceiro usa o `-symbolic` oficial quando existe; o desenho nosso
  (`symbolic_path`) cobre o que falta; derivar silhueta do logo cheio é opt-in (`"derive"`) e
  nunca o padrão. Onde o menu do Sway não pinta SVG (Rofi), fica o colorido; não se inventa
  tinta que a plataforma não aplica.
- **Hoje:** `apps/brand-generator/desktop/make_icon_theme.py` gera `symbolic/apps` para os ícones nossos e para os `-symbolic`
  oficiais; a web usa máscara para a família de interface.
- **Cobrança:** `test_icon_theme.py` (currentColor, sem hex, sem placa) e a revisão visual do
  símbolo chapado.

## R4. Escuro é a identidade

- **Regra:** a superfície é o navy escuro. Desktop, portal e apps não têm tema claro
  (ARCH.md, 207).
- **Hoje:** Sway, Swaylock, Waybar, Ghostty, GTK, KDE, Firefox, Rofi, Wofi, o portal e os APKs
  Android usam o escuro como única superfície.
- **Cobrança:** os testes de tema conferem o escuro; uma variante clara que volte ao gerador, ao
  portal ou aos apps falha o teste.

## R5. Linux com fonte de leitura, mono só no terminal

- **Regra:** a interface do Linux (Sway, Waybar, menus, launcher, diálogos, GTK, KDE, portal) usa
  **Noto Sans**. O mono (`Hack Nerd Font Mono`) fica no terminal, no código, na CLI e nos editores;
  não é fonte de rótulo, menu, barra ou lista de apps. No Android a UI é Google Sans; sem a família,
  cai no sans do aparelho (Roboto, SamsungOne), nada é embarcado, porque Google Sans não é FOSS.
- **Hoje:** Sway, Swaylock, Waybar, Rofi, Wofi, Dunst, GTK, KDE/Dolphin e o portal no desktop
  usam `type.family` (Noto Sans) na escala `type.desktop`; o Ghostty, o yazi e o código continuam em
  `type.mono`. Início, Alertas, Apps e o portal no WebView usam `type.android`
  (`Google Sans` → `Roboto` → `sans-serif`).
- **Cobrança:** o teste de tokens cobra as duas pilhas em `tokens.json` e a escala fixa do desktop;
  o teste de tema cobra a fonte certa em cada superfície e a paridade do artefato Android
  (`Luna.java`)/`app.css`.

## R5a. Interface chapada

- **Regra:** a interface não usa gradiente, bisel, sombra em cartão ou popover, nem borda acima de
  1 px. A separação vem da cor da superfície e de uma borda de 1 px.
- **Hoje:** GTK, KDE, Waybar, Rofi, Wofi e Dunst são gerados sem `background-image` de
  gradiente e sem sombra; a seleção de aba é uma pílula chapada.
- **Cobrança:** `tests/brand/theme/test_theme_gtk.py` recusa sombra em popover/cartão e sublinhado de aba;
  a prévia HTML não usa `text-shadow`.

## R6. Sway + Arch Linux base é o alvo

- **Regra:** o desktop suportado é **Sway sobre Arch Linux base**. Manjaro, EndeavourOS e qualquer
  derivado são compatibilidade, não dependência: nada no projeto pode exigir pacote, caminho ou
  comportamento que só exista neles. GNOME, KDE/Plasma, X11 e outros gerenciadores também não são
  alvo de suporte; o que existir deles é compatibilidade, não identidade. As dependências de sistema
  do desktop e de cada fatia (pacotes Arch) ficam descritas em arquivo legível do próprio projeto,
  nunca presas a um derivado. Android e web são portas que herdam os tokens; não inventam valor
  próprio nem viram a fonte. O **launcher Android** é uma porta Android; o menu do Sway
  (Rofi) não é esse launcher.
- **Hoje:** o desktop usa Sway, Swaylock, Waybar, Ghostty, GTK, Firefox, Rofi e o tema de ícones
  XDG; o gerador
  de PNG usa `librsvg`; o esquema KDE/Dolphin continua gerado como compatibilidade. Android e web
  consomem `tokens.json`.
- **Cobrança:** `brand/desktop/` é a primeira fatia e fala de Sway/Arch base; o teste de tokens cobra
  paridade das cópias Android/web, não o contrário. Suporte a outro desktop só entra por decisão
  explícita (ou pelo emulador futuro).

## R7. Só FOSS, com licença e origem

- **Regra:** dependência, app, fonte e artefato são FOSS. Cada logo de terceiro declara licença e
  origem; a marca continua do dono. Nada de app fechado, fonte paga ou asset sem procedência.
- **Hoje:** o código do `redemoinho` ainda não tem `LICENSE`; é o bloqueio número um.
  O tema de ícones registra `license`/`upstream` por app, os serviços registram
  licença/origem/sha256 no `manifest.json` e há `docs/brand/desktop/NOTICE.md`.
- **Cobrança:** manifesto do tema exige os campos; `NOTICE` lista as marcas; o repo de identidade
  só publica depois de `LICENSE` e `LICENSE-CONTENT`.

## R8. Tudo é userland

- **Regra:** a identidade instala e roda embaixo de `$HOME`, sem `sudo`, `pkexec`, `doas`, unit de
  sistema ou escrita em `/etc` e `/usr`. Ler `/usr/share` para achar o ícone oficial é permitido;
  escrever lá não é. Root é assunto da infra (`ansible/`, `services/`), que fica fora deste repo.
- **Hoje:** o tema XDG instala em `${XDG_DATA_HOME:-$HOME/.local/share}/icons`; o gerador só lê e
  escreve em `brand/dist/` e no destino do usuário.
- **Cobrança:** `tests/brand/lib/test_userland.py` recusa `sudo`, `pkexec`, `doas` e destino `/etc` ou
  `/usr` nos arquivos da identidade; o `install.sh` só aceita destino dentro de `$HOME`.

## R9. Determinístico, com a LLM orquestrando

- **Regra:** a LLM escolhe o passo e interpreta o erro; quem produz o resultado é script com
  entrada, saída e `--check`/`--dry-run`. O mesmo comando, rodado por humano ou CI, dá o mesmo
  byte. A LLM não edita arquivo gerado nem inventa hex, tamanho ou fonte.
- **Hoje:** os geradores têm `--check`; o `apps/brand-generator/Makefile` junta a sequência; o `AGENTS.md` é o
  protocolo.
- **Cobrança:** `make check` e o teste da pasta; saída de gerador não entra no git.

## R10. Grade 108, zona segura e tamanho óptico

- **Regra:** ícone próprio usa viewBox 108, traço 7, zona segura de raio 33 no centro (54, 54) e
  fundo navy quadrado. A zona segura é limite máximo, não o tamanho alvo. No ícone adaptativo (APK), o glifo é reduzido por
  `72/108` em torno de (54, 54) para ocupar a mesma
  fração da janela visível (72 de 108) que ocupa no tile de 108 do portal. App de terceiro usa a mesma tela 108 e a mesma placa, com o
  logo dentro de uma caixa de 72 no desktop (a caixa do adaptativo Android é outra, menor).
- **Hoje:** `apps/brand-generator/services/make_services.py` mede a zona segura dos ícones próprios e a caixa de 72 do logo
  oficial de serviço; os `build.py` dos APKs aplicam `OPTICAL_SCALE` (72/108) à camada
  `foreground`;
  `apps/brand-generator/desktop/make_icon_theme.py` centraliza o logo de terceiro na caixa de 72.
- **Cobrança:** os testes de ícone medem o alfa rasterizado e a bbox com e sem o fator; o tema XDG confere viewBox e placa.

## R11. Fonte única, artefato descartável

- **Regra:** `tokens.json` e `redemoinho.svg` são a fonte. O que é gerado mora em `brand/dist/`,
  fica fora do git e é publicado por versão. Consumidor não edita cópia adotada à mão.
- **Hoje:** `brand/dist/` está no `.gitignore`; `redemoinho theme` gera e aplica.
- **Cobrança:** `--check` de cada gerador e `tests/brand/theme/test_tokens.py` para as cópias adotadas.

## R12. Acessibilidade não é opcional

- **Regra:** texto ≥ 4,5:1, foco visível, alvo ≥ 48 dp, estado nunca só por cor, `prefers-reduced-
  motion` respeitado. Vale para tema, ícone e app.
- **Hoje:** medido no `DESIGN.md`; o tema de ícones não depende de cor para significar estado.
- **Cobrança:** `tests/brand/theme/test_tokens.py` mede contraste; revisão visual na fatia.

## R13. Sem segredo, sem caminho de máquina

- **Regra:** identidade não guarda segredo, chave, `.env`, keystore, caminho absoluto de usuário
  nem dado da casa. Caminho de consumidor entra por argumento ou configuração.
- **Hoje:** `instance/dotfiles/secrets.enc.yaml` fica no repo de dotfiles; os `config.json` dos apps ainda
  têm `~` e serão ajustados na F1.
- **Cobrança:** `gitleaks` antes do push; teste de manifesto recusa caminho fora da raiz.

## R14. Nome em inglês, texto em pt-BR

- **Regra:** pasta, arquivo, identificador e slug em inglês; README, comentário e texto de tela em
  pt-BR. Sem i18n nesta fase.
- **Hoje:** cumprido no repo.
- **Cobrança:** revisão e os testes de nome (`^[a-z][a-z0-9-]*$`).

## R15. Nada de emoji na interface

- **Regra:** ícone é SVG da família; emoji não substitui ícone.
- **Hoje:** cumprido.
- **Cobrança:** revisão do front e dos temas.

## R16. Tela principal mínima

- **Regra:** a superfície principal (desktop e launcher Android) mostra busca, estado e o
  essencial. O resto vive em plugin, menu, comando ou app drawer; não há painel, widget nem grade de
  ícones fixa na tela principal. O mínimo é escolha da pessoa.
- **Hoje:** a regra vale para o desktop e o launcher Android; o estado aparece
  discreto, não como painel.
- **Cobrança:** revisão da tela principal na fatia que a desenha; painel, widget ou grade fixa saem
  para plugin, menu, comando ou app drawer.

## R17. Marca reservada

- **Regra:** o código é MIT e o conteúdo é CC BY 4.0; as marcas (símbolo, ícones, nomes Autonomia
  Tecnológica e Redemoinho) são reservadas ao dono, e o uso por terceiro exige autorização. As
  licenças do código e do conteúdo não cobrem as marcas.
- **Hoje:** a regra vale para `brand/identity/`, `brand/redemoinho.svg`, os ícones próprios e os
  nomes; os logos de terceiro seguem a licença de cada um, declarada no `manifest.json`.
- **Cobrança:** leitura na publicação e revisão de asset novo; o teste de manifesto continua cobrando
  licença e origem de terceiro.

## R18. Duas marcas próprias, uma construção

- **Regra:** Autonomia Tecnológica e Redemoinho compartilham a construção de disco cheio, fita branca
  contínua e palavra geométrica arredondada, e mudam só o matiz: roxo `#7C3AED` na AT e azul
  `#2563EB` no Redemoinho. A assinatura principal é chapada e não usa o degradê da apresentação
  antiga.
- **Hoje:** cumprido em `brand/identity/`; cada marca tem `logo-horizontal.svg`,
  `logo-horizontal-dark.svg`, `symbol.svg` e `favicon.svg`, e os geradores conferem byte a byte.
- **Cobrança:** `tests/brand/identity/test_identity.py` cobra a fórmula do Redemoinho, o vetor
  oficial da AT, a ausência de gradiente na versão plana e o contraste da paleta.

## R19. Logo de terceiro só a autorizada

- **Regra:** no status bar entram só as logos de terceiro autorizadas pelo dono: terminal, Firefox,
  e-mail e pasta. Herdr não é mais suportado e não aparece na barra; cliente de mídia não entra no
  catálogo de ícones nem de serviços. Logo de app ou serviço continua sendo ícone de terceiro, não
  identidade da marca.
- **Hoje:** a Waybar tem os quatro módulos; `brand/desktop/icons.json` e `brand/manifest.json` não
  listam cliente de mídia; `brand/herdr/` não existe.
- **Cobrança:** revisão da Waybar e os testes de manifesto e de tema; a lista de logos autorizadas
  não cresce sem decisão do dono.

## O que está aberto

1. **Ícones de serviço pendentes**: LanguageTool não publica logo oficial vetorial; segue
   com placeholder nosso até existir SVG com licença clara.
2. **Android**: o adaptativo já usa o tamanho óptico da tela de apps; falta a revisão
   no aparelho.
3. **Emuladores Windows/macOS**: um desktop Redemoinho emulável fora do Arch é item futuro
   (193), não suporte nativo.
