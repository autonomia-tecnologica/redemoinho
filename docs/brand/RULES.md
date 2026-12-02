# Regras duras da identidade Redemoinho

Estas são as regras que não se negociam ao desenhar, gerar ou aplicar a identidade. O
`DESIGN.md` explica o sistema; este arquivo diz o que é obrigatório, o que está cumprido hoje e o
que ainda falta. Regra que não dá para cobrar não é regra: cada uma tem um teste ou um comando.
A estrutura de ícones por classe e plataforma está em `ICONS.md`.

## R1. Vetor antes de raster

- **Regra:** todo ícone, logo e símbolo nasce em SVG editável. PNG, favicon, ICO e mipmap são
  derivados do SVG pelo gerador; nunca são fonte.
- **Hoje:** cumprido em `brand/redemoinho.svg`, `brand/apps/`, `brand/services/` e `brand/ui/`;
  os PNG de `brand/dist/` são saída.
- **Cobrança:** `make_icons.py`, `make_services.py` e `make_ui_icons.py` recusam `<image>`, filtro,
  texto e raster na fonte.

## R2. Logo oficial para app de terceiro

- **Regra:** app que não é nosso usa o logo oficial vetorial do próprio app, como ele publica.
  Não redesenhar, não traçar por cima, não recolorir, não trocar a forma.
- **Hoje:** os 17 serviços estão classificados (): 14 usam o logo oficial em
  `brand/services/upstream/` (origem e licença no `manifest.json`), o Visualizador é próprio e
  Subtitles e LanguageTool seguem `pendente`, com placeholder nosso, por não publicarem logo vetorial.
- **Cobrança:** `brand/desktop/icons.json` exige `upstream` e `license` em toda entrada de
  terceiro; `manifest.json` (`services.items`) faz o mesmo para os serviços e cobra o `sha256`;
  `make_icon_theme.py` e `make_services.py` só aceitam SVG e preservam as cores do arquivo de origem.

## R3. Cores: marca no nosso, original no de terceiro

- **Regra:** o que é nosso usa a paleta da marca (navy, moon, steel, blue, glow, teal). O logo de
  terceiro mantém as cores oficiais; a unificação é a placa navy e a grade, não a recoloração.
- **Hoje:** cumprido nos ícones próprios (só navy/moon), nos logos oficiais de
  `brand/services/upstream/` (cor original na placa navy) e no tema de ícones XDG (placa
  `#10304b`, logo intacto).
- **Cobrança:** `make_services.py` recusa cor fora de navy/moon nos ícones próprios;
  `make_icon_theme.py` não altera `fill`/`stroke` do SVG de origem.

## R3a. Chapado só onde a plataforma pinta

- **Regra:** onde a plataforma permite mudar só a cor (ícone `-symbolic` do GTK, camada
  `monochrome` do ícone adaptativo Android, `mask-image` com `currentColor` na web) usar o
  mecanismo nativo. O ícone colorido oficial continua sendo o principal. App de terceiro usa o
  `-symbolic` oficial quando existe; o desenho nosso (`symbolic_path`) cobre o que falta; derivar
  silhueta do logo cheio é opt-in (`"derive"`) e nunca o padrão. Onde o menu do Sway não pinta SVG
  (Rofi/Fuzzel), fica o colorido; não se inventa tinta que a plataforma não aplica. O launcher
  Android é outra fatia (), com pacote de ícones e camada `monochrome`.
- **Hoje:** `make_icon_theme.py` gera `symbolic/apps` para os ícones nossos e para os `-symbolic`
  oficiais; `make_icons.py` gera a camada `monochrome` do Android dos nossos; a web usa máscara
  para a família de interface.
- **Cobrança:** `test_icon_theme.py` (currentColor, sem hex, sem placa) e a revisão visual do
  símbolo chapado.

## R4. Escuro é a identidade

- **Regra:** a superfície é o navy escuro. Desktop, portal, apps e visualizador não têm tema claro
  (ARCH.md, 207). O Lauda é a única exceção: é um editor de texto e mantém o tema claro próprio.
- **Hoje:** Sway, Waybar, Ghostty, GTK, KDE, Firefox, Rofi, nwg-menu, Wofi, o portal, os APKs Android e o
  visualizador usam o escuro como única superfície; o Lauda segue com Sistema/Claro/Escuro.
- **Cobrança:** os testes de tema conferem o escuro; uma variante clara que volte ao gerador, ao
  portal ou aos apps falha o teste. O tema do Lauda não é tocado.

## R5. Linux mono, Android Google Sans

- **Regra:** no Linux (terminal, barra, menu de apps, launcher, rótulos e interface) a tipografia é
  monoespaçada. No Android a UI é Google Sans; sem a família, cai no sans do aparelho (Roboto,
  SamsungOne), nada é embarcado, porque Google Sans não é FOSS. No Lauda, a UI sans e os controles
  (rótulos, botões, campos) usam Google Sans; o serif editorial dos itens de menu/intro e o conteúdo
  do editor seguem Source Serif 4, Inter e JetBrains Mono (as três OFL embarcadas).
- **Hoje:** Sway, Waybar, Rofi, Wofi, Dunst e o portal no desktop usam a pilha mono de `type.linux`;
  Alertas, Apps, os controles do Lauda e o portal no WebView usam `type.android` (`Google Sans` →
  `Roboto` → `sans-serif`); o serif editorial e o conteúdo do Lauda ficam nas fontes do editor.
- **Cobrança:** o teste de tokens cobra as duas famílias em `tokens.json`, a paridade do
  artefato Android (`Luna.java`)/`Ui.java`/`app.css` e a classe `android` do portal.

## R6. Sway + Arch Linux base é o alvo

- **Regra:** o desktop suportado é **Sway sobre Arch Linux base**. Manjaro, EndeavourOS e qualquer
  derivado são compatibilidade, não dependência: nada no projeto pode exigir pacote, caminho ou
  comportamento que só exista neles. GNOME, KDE/Plasma, X11 e outros gerenciadores também não são
  alvo de suporte; o que existir deles é compatibilidade, não identidade. As dependências de sistema
  do desktop e de cada fatia (pacotes Arch) ficam descritas em arquivo legível do próprio projeto,
  nunca presas a um derivado. Android e web são portas que herdam os tokens; não inventam valor
  próprio nem viram a fonte. O **launcher Android** () é uma porta Android; o menu do Sway
  (Rofi/Fuzzel) não é esse launcher.
- **Hoje:** o desktop usa Sway, Waybar, Ghostty, GTK, Firefox, Rofi e o tema de ícones XDG; o gerador
  de PNG usa `librsvg`; o esquema KDE/Dolphin continua gerado como compatibilidade. Android e web
  consomem `tokens.json`.
- **Cobrança:** `brand/desktop/` é a primeira fatia e fala de Sway/Arch base; o teste de tokens cobra
  paridade das cópias Android/web, não o contrário. Suporte a outro desktop só entra por decisão
  explícita (ou pelo emulador futuro, ).

## R7. Só FOSS, com licença e origem

- **Regra:** dependência, app, fonte e artefato são FOSS. Cada logo de terceiro declara licença e
  origem; a marca continua do dono. Nada de app fechado, fonte paga ou asset sem procedência.
- **Hoje:** o código do `redemoinho` ainda não tem `LICENSE`; é o bloqueio número um do .
  O tema de ícones registra `license`/`upstream` por app, os serviços registram
  licença/origem/sha256 no `manifest.json` e há `docs/brand/desktop/NOTICE.md`.
- **Cobrança:** manifesto do tema exige os campos; `NOTICE` lista as marcas; o repo de identidade
  só publica depois de `LICENSE` e `LICENSE-CONTENT`.

## R8. Tudo é userland

- **Regra:** a identidade instala e roda embaixo de `$HOME`, sem `sudo`, `pkexec`, `doas`, unit de
  sistema ou escrita em `/etc` e `/usr`. Ler `/usr/share` para achar o ícone oficial é permitido;
  escrever lá não é. Root é assunto da infra (`hosts/`, `services/`), que fica fora deste repo.
- **Hoje:** o tema XDG instala em `${XDG_DATA_HOME:-$HOME/.local/share}/icons`; o gerador só lê e
  escreve em `brand/dist/` e no destino do usuário.
- **Cobrança:** `brand/tests/test_userland.py` recusa `sudo`, `pkexec`, `doas` e destino `/etc` ou
  `/usr` nos arquivos da identidade; o `install.sh` só aceita destino dentro de `$HOME`.

## R9. Determinístico, com a LLM orquestrando

- **Regra:** a LLM escolhe o passo e interpreta o erro; quem produz o resultado é script com
  entrada, saída e `--check`/`--dry-run`. O mesmo comando, rodado por humano ou CI, dá o mesmo
  byte. A LLM não edita arquivo gerado nem inventa hex, tamanho ou fonte.
- **Hoje:** os geradores têm `--check`; o `brand/Makefile` junta a sequência; o `AGENTS.md` é o
  protocolo.
- **Cobrança:** `make check` e o teste da pasta; saída de gerador não entra no git.

## R10. Grade 108, zona segura e tamanho óptico

- **Regra:** ícone próprio usa viewBox 108, traço 7, zona segura de raio 33 no centro (54, 54) e
  fundo navy quadrado. A zona segura é limite máximo, não o tamanho alvo. No ícone adaptativo (APK
  e pacote Kvaesitso), o glifo é reduzido por `72/108` em torno de (54, 54) para ocupar a mesma
  fração da janela visível (72 de 108) que ocupa no tile de 108 do portal. A exceção é o Lauda, cuja
  haste desce até a borda de propósito. App de terceiro usa a mesma tela 108 e a mesma placa, com o
  logo dentro de uma caixa de 72 no desktop (a caixa do adaptativo Android é outra, menor).
- **Hoje:** `make_services.py` mede a zona segura dos ícones próprios e a caixa de 72 do logo
  oficial de serviço; os `build.py` dos APKs e o `make_android_iconpack.py` aplicam
  `OPTICAL_SCALE` (72/108) ao launcher e às camadas `foreground`/`monochrome`, exceto o Lauda;
  `make_icon_theme.py` centraliza o logo de terceiro na caixa de 72.
- **Cobrança:** os testes de ícone medem o alfa rasterizado e a bbox com e sem o fator; o teste do
  pacote confere o grupo de transformação nas camadas e o Lauda fora; o tema XDG confere viewBox e
  placa.

## R11. Fonte única, artefato descartável

- **Regra:** `tokens.json` e `redemoinho.svg` são a fonte. O que é gerado mora em `brand/dist/`,
  fica fora do git e é publicado por versão. Consumidor não edita cópia adotada à mão.
- **Hoje:** `brand/dist/` está no `.gitignore`; `redemoinho theme` gera e aplica.
- **Cobrança:** `--check` de cada gerador e `tests/test_tokens.py` para as cópias adotadas.

## R12. Acessibilidade não é opcional

- **Regra:** texto ≥ 4,5:1, foco visível, alvo ≥ 48 dp, estado nunca só por cor, `prefers-reduced-
  motion` respeitado. Vale para tema, ícone e app.
- **Hoje:** medido no `DESIGN.md`; o tema de ícones não depende de cor para significar estado.
- **Cobrança:** `tests/test_tokens.py` mede contraste; revisão visual na fatia.

## R13. Sem segredo, sem caminho de máquina

- **Regra:** identidade não guarda segredo, chave, `.env`, keystore, caminho absoluto de usuário
  nem dado da casa. Caminho de consumidor entra por argumento ou configuração.
- **Hoje:** `dotfiles/secrets.enc.yaml` fica no repo de dotfiles; os `config.json` dos apps ainda
  têm `/home/user` e serão ajustados na F1.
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

- **Regra:** a superfície principal (Herdr, desktop e launcher Android) mostra busca, estado e o
  essencial. O resto vive em plugin, menu, comando ou app drawer; não há painel, widget nem grade de
  ícones fixa na tela principal. O mínimo é escolha da pessoa.
- **Hoje:** a regra vale para o Herdr, o desktop e o launcher Android (); o estado aparece
  discreto, não como painel.
- **Cobrança:** revisão da tela principal na fatia que a desenha; painel, widget ou grade fixa saem
  para plugin, menu, comando ou app drawer.

## O que está aberto

1. **Licença** do código e do conteúdo (bloqueia o ).
2. **Monospace** na UI: token e regeneração (sessão de temas).
3. **Launcher Android** específico (); o menu do Sway (Rofi/Fuzzel) é outro assunto.
4. **Ícones de serviço pendentes**: Subtitles e LanguageTool não publicam logo oficial vetorial; seguem
   com placeholder nosso até existir SVG com licença clara.
5. **Android**: o adaptativo já usa o tamanho óptico da tela de apps (); falta a revisão
   no aparelho.
6. **Emuladores Windows/macOS**: um desktop Redemoinho emulável fora do Arch é item futuro
   (193), não suporte nativo.
7. **Fuzzing/checksums/CI** do parser de SVG e dos logos versionados ().
