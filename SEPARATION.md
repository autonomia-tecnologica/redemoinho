# Separação do repo: a identidade sai primeiro

Este documento planeja tirar a identidade visual do `redemoinho` e transformá-la num repo próprio,
sem parar a casa. A regra que vale para a extração é uma só: **a identidade não depende de infra,
de app nem de máquina; são eles que dependem da identidade.** Enquanto essa direção estiver certa, a
separação é mecânica.

O repo não é dividido nesta rodada. O que dá para fazer agora (contrato, regras, protocolo de
aplicação por LLM, manifesto de extração e a primeira fatia do desktop Linux (tema de ícones XDG))
está feito. A separação em si vira o  do `a lista de pendencias`.

## O que é a identidade

Pertence ao repo de identidade:

- a marca e o símbolo (`brand/redemoinho.svg`);
- o sistema de design (`brand/DESIGN.md`, `brand/tokens.json`);
- a regra dos ícones e das cores (`brand/README.md`, `brand/RULES.md`);
- a estrutura unificada de ícones (`brand/ICONS.md`), por classe e plataforma;
- os ícones próprios (`brand/apps/`, `brand/services/own/`, `brand/ui/`) e os logos oficiais de
  serviço (`brand/services/upstream/`, com licença e origem no manifesto);
- os geradores de tema e de ícone (`brand/make_*.py`);
- o protocolo para uma LLM aplicar a identidade (`brand/AGENTS.md`);
- a fatia de desktop Sway + Arch (`brand/desktop/`), incluindo o tema de ícones XDG;
- a porta Android (`brand/android/`): contrato do launcher (Kvaesitso) e pacote de ícones;
- os testes da identidade (`brand/tests/`).

Não pertence:

- `services/` e `hosts/`: infraestrutura da casa, independente da marca; é a única parte que
  pode pedir root, e ela fica fora da identidade;
- `apps/`: os apps têm lógica própria; consomem a identidade, não a definem;
- `dotfiles/`: é a máquina do Fulano Exemplo; consome a identidade e guarda segredo (`sops`);
- `tools/`: ferramentas avulsas, um assunto por pasta;
- `~/Biblioteca/`: dado, fora de qualquer repo de código;
- `brand/dist/`: saída regenerável, nunca fonte.

## Userland e determinismo

Duas regras valem para tudo que for da identidade:

- **Userland**: nada de `sudo`, `pkexec`, `doas` ou unit de sistema. Tudo instala e roda embaixo de
  `$HOME`: `~/.local/share/icons`, `~/.local/share/applications`, `~/.local/bin`, `~/.config`.
  Ler `/usr/share/icons` para descobrir o SVG oficial do app é permitido; escrever em `/usr` ou
  `/etc` não é. Quem precisa de root é a infra (`hosts/`, `services/`), que não entra neste repo.
- **Determinismo**: a LLM pode orquestrar (escolher o passo, ler o erro, pedir o próximo comando),
  mas cada passo é um script com entrada, saída e `--check`/`--dry-run`. Nada de "a LLM aplica o
  tema no olho": ela edita a fonte (`tokens.json`, manifesto, SVG), roda o gerador e confere o
  resultado. Um humano ou a CI consegue repetir a mesma sequência sem LLM nenhuma.

O `brand/Makefile` junta a sequência determinística (`make check`, `make generate`, `make test`,
`make install-icons`). O `brand/AGENTS.md` diz como a LLM usa isso sem inventar valor.

## Inventário do repo hoje

| pasta | o que é | destino na separação | depende de |
|---|---|---|---|
| `brand/` | marca, design system, ícones e geradores | **repo de identidade** (primeiro) | nada |
| `dotfiles/` | ambiente do desktop (Sway, Ghostty, GTK, KDE, Firefox, Rofi) | repo de dotfiles | identidade |
| `apps/` | APKs da suíte (apps, alertas, lauda) | repo de apps (suíte junta; um repo por app só se doer) | identidade |
| `hosts/vps/host/apps/` | portal web e PWA | infra ou repo de apps do portal | identidade (ícones e CSS) |
| `hosts/` | VPS, NAS, desktop: compose, units, Caddy, firewall | repo de infra (`redemoinho`) | nenhum |
| `services/` | stacks da casa (NAS) | repo de infra | nenhum |
| `tools/` | scripts avulsos | repo de ferramentas (ou infra) | nenhum |

Dependência desejada:

```
identidade  <--  dotfiles
     ^      <--  apps
     ^      <--  portal/PWA
     ^      <--  tema do launcher Android
infra (services/hosts)  --  independente
tools                    --  independente
```

## Os repos-alvo

Não criar todos de uma vez. A ordem importa porque a identidade é a base.

1. **`redemoinho-identity`**: primeiro. Recebe `brand/` inteiro (menos `dist/`), os novos
   documentos e o tema de ícones. É o repo pequeno, estável e reaproveitável.
2. **`redemoinho`**: fica com `services/` + `hosts/` (infra). Não muda de nome agora; o remote,
   o deploy do NAS e o backup continuam valendo.
3. **`redemoinho-dotfiles`**: depois da identidade. Consome os artefatos gerados por versão;
   guarda `secrets.enc.yaml` e o que é da máquina.
4. **`redemoinho-apps`**: a suíte `apps/` junta. Um repo por app só quando um app tiver vida
   própria (o Lauda é o candidato natural, já que está fora da suíte visual).
5. **`redemoinho-tools`**: opcional; se `tools/` continuar crescendo, sai. Se não, fica na infra.

## O que bloqueia a separação

| bloqueio | por quê | como resolver |
|---|---|---|
| **Licença** | o `redemoinho` não tem `LICENSE`; um repo FOSS precisa de licença de código e de conteúdo | decidir com o Fulano Exemplo: código (MIT? GPL? AGPL?) e conteúdo (CC BY 4.0? CC BY-SA 4.0? CC0?) |
| **Testes de consumidor** | `brand/tests/test_tokens.py` lê `dotfiles/`, `apps/` e o portal; o repo de identidade não pode depender deles | o teste de paridade com as cópias adotadas fica no consumidor; a identidade só testa a própria saída |
| **Caminhos absolutos** | `apps/*/config.json` aponta para `/home/user` e para `brand/...` | no repo de identidade, caminho relativo à raiz do pacote; no app, um `path` de checkout ou cópia versionada |
| **Segredos** | `dotfiles/secrets.enc.yaml` (sops/age) | nunca vão para a identidade; o repo de dotfiles continua dono |
| **Logos de terceiros** | o tema usa SVG oficial instalado pelo pacote; a licença e a marca são do app | registrar origem e licença no manifesto; não redesenhar nem relicenciar; `NOTICE` |
| **Launcher Android** | o launcher da tela inicial é o **Kvaesitso** (decisão de 30/11/2026, `brand/android/launchers.md`); não é o Rofi/Fuzzel do Sway | pacote de ícones (Lawnicons + pacote Redemoinho) e camada `monochrome`; gerado por `brand/make_android_iconpack.py` |
| **Monospace** | `tokens.json` ainda usa família proporcional na UI; a regra nova é mono | decisão de token na sessão de temas; a identidade documenta a regra, a sessão do Sway aplica |
| **Root** | a identidade não pode depender de `sudo`, `/etc` ou `/usr` como destino | `brand/tests/test_userland.py` cobra; o que pedir root fica em `hosts/`/`services/` |
| **Fonte da verdade duplicada** | apps e portal repetem `Theme.java`/`app.css` | gerar/copiar por versão e cobrar paridade no consumidor, não no repo de identidade |

## Fases

### F0: agora (esta rodada)

- contrato de separação (este arquivo);
- regras duras (`brand/RULES.md`);
- protocolo de aplicação por LLM (`brand/AGENTS.md`);
- manifesto de extração (`brand/manifest.json` + teste);
- primeira fatia do desktop Linux: tema de ícones XDG a partir de logos oficiais
  (`brand/desktop/`, `brand/make_icon_theme.py` + teste);
- instalação userland do tema de ícones (`brand/desktop/install.sh`) e a sequência determinística
  (`brand/Makefile`);
- teste que recusa `sudo`/`pkexec`/`doas` no que é da identidade (`brand/tests/test_userland.py`);
- nada de split de git, nada de deploy, nada de tocar no que a sessão do Sway está mexendo.

### F1: deixar `brand/` autossuficiente

- tirar do `brand/tests/` o que lê consumidor;
- trocar caminho de consumidor por caminho relativo à raiz da identidade;
- `pyproject.toml` (ou um `Makefile`) com os comandos, sem instalar dependência de infra;
- `LICENSE` + `LICENSE-CONTENT` + `NOTICE` (logos de terceiros);
- CI mínima: `python3 -m unittest discover -s brand/tests` e `--check` de cada gerador;
- publicar uma versão (`v0.1.0`) com os artefatos de `dist/` em anexo, não no git.

### F2: extrair o repo

Recomendação: `git subtree split -P brand` para criar `redemoinho-identity` com o histórico do
`brand/`, e **não** submodule. O consumidor fixa uma versão e recebe os arquivos por cópia
versionada ou roda o gerador a partir de um checkout fixo. Submodule em repo de dotfiles/app é
atrito sem ganho.

Na transição, o `redemoinho` pode manter `brand/` como cópia somente-leitura ou um `vendor/identity`
fixado por commit; no fim, `brand/` sai do repo de infra.

### F3: separar o resto

`dotfiles/` (com os segredos), `apps/` e, se valer, `tools/`. O `redemoinho` vira infra-only.
Atualizar remote, deploy key do NAS, backup e `test-espelho.sh` a cada repo que sair.

### F4: fechar o monorepo

Só depois que os quatro repos tiverem remote próprio e backup: aposentar os caminhos antigos e
atualizar o `README.md` da pasta de trabalho.

## Primeira fatia: Sway + Arch Linux base

O desktop suportado é **Sway sobre Arch Linux base**. Manjaro, EndeavourOS e qualquer outro
derivado são compatibilidade, não dependência: nada na identidade exige pacote, caminho ou
comportamento que só exista neles. GNOME, KDE/Plasma e X11 não são alvo; o que existir deles é
compatibilidade. Android é porta da suíte, não desktop. Emulador do Redemoinho em Windows/macOS é
item futuro (193), não suporte nativo: o caminho de vitrine mora em `tools/desktop-vm/` e monta a VM
a partir deste repo, sem root no host. As dependências de sistema do desktop ficam declaradas em
`dotfiles/pkg/arch-base.txt` (pacotes Arch); `dotfiles/pkg/pkglist.txt` é o snapshot da máquina,
não o alvo.

O que já existe e continua valendo:

- Sway, Waybar, Ghostty, GTK 3/4, KDE/Dolphin, Firefox e Rofi/Wofi gerados por
  `brand/make_theme.py` a partir de `brand/tokens.json` (sessão `desktop/170a-theme-gen` está
  mexendo nisso; esta rodada não toca);
- `redemoinho-theme` aplica o conjunto no `$HOME`;
- papel de parede e ícones da marca.

O que esta rodada acrescenta:

- **tema de ícones XDG** `Redemoinho` para o menu do Sway e apps GTK, gerado a partir de um
  manifesto (`brand/desktop/icons.json`): logo oficial do app, em SVG, dentro da grade 108, sobre
  a placa navy; apps próprios entram como estão; **não** é o launcher Android;
- **contrato do menu do Sway** (`brand/desktop/app-menu.md`): Rofi/Fuzzel/Wofi leem o tema XDG;
  o **launcher Android** segue `brand/android/launchers.md` (Kvaesitso);
- **regra mono/dark/FOSS** explícita, para a sessão de temas aplicar sem inventar.

Próximo passo depois desta fatia (não nesta rodada, para não colidir com a sessão do Sway):

1. aplicar o tema no menu do Sway (Rofi já é o atual; Fuzzel é o candidato Wayland) e no Waybar;
2. decidir o token de fonte monoespaçada e regenerar Sway/Waybar/GTK;
3. auditar o que é "identidade escura" e o que é "compatibilidade clara";
4. o **launcher Android** (Kvaesitso, `brand/android/launchers.md`): usar Lawnicons e o pacote
   Redemoinho para o que faltar, com camada `monochrome`; o pacote já é gerado pelo
   `brand/make_android_iconpack.py`.

## Como uma LLM aplica a identidade

A LLM é a orquestradora, não a executora. O jeito recomendado é dar a ela o contrato e os
comandos, não a liberdade de desenhar valor:

1. ela lê `brand/RULES.md`, `brand/DESIGN.md`, `brand/tokens.json` e `brand/AGENTS.md`;
2. classifica o alvo (próprio × terceiro, plataforma);
3. escolhe o gancho menos invasivo (gerador > config nativa > CSS injetado > fork; fork nunca);
4. edita a fonte (token, manifesto, SVG), nunca o arquivo gerado;
5. roda os comandos determinísticos (`make check`, `--check`, testes) e lê a saída;
6. entrega o diff com os arquivos, os tokens usados e a validação.

O mesmo caminho tem de funcionar sem LLM: um humano ou a CI roda `brand/Makefile` e chega ao mesmo
resultado. Se um passo só existe como "a LLM decide", ele ainda não está pronto.

O `brand/AGENTS.md` tem o passo a passo, a tabela de ganchos por plataforma e a lista do que não
fazer. O `brand/manifest.json` diz o que a LLM pode mover e o que é consumidor.

## Launcher Android: Kvaesitso (decidido)

O "launcher" do pedido é o da **tela inicial do Android**. Não é o Rofi/Fuzzel/Wofi do Sway; esse
é só o menu de apps do desktop (`brand/desktop/app-menu.md`) e já funciona com o tema XDG. A
confusão de nomes no `tokens.json` (`platform.launcher`) é histórica: aquele bloco é o Rofi/Wofi,
não o launcher Android.

O launcher é o **Kvaesitso** (decisão do Fulano Exemplo, 30/11/2026; `brand/android/launchers.md`). O contrato:

- launcher FOSS, sem root; instalação normal no aparelho.
- pacote de ícones padrão: `appfilter.xml` (mapa `ComponentInfo{pacote/classe}` → drawable),
  `drawable.xml`, `iconpack.xml`; camada `monochrome`/ícone temático quando o launcher pinta.
- **usar o Lawnicons** (Apache-2.0, ícones monocromáticos de marca, compatível com vários
  launchers) para o que ele cobre; o pacote Redemoinho cobre o que faltar e os apps nossos.
- papel de parede 1080×2400 e tema escuro; sem widget fechado.

Candidatos e o que cada um consome estão em `brand/android/launchers.md`. O pacote Android é
gerado por `brand/make_android_iconpack.py`; o  fechou.

## Regras que não se negociam

Estão em `brand/RULES.md`, em forma curta e cobrável. Resumo: vetor antes de raster, logo oficial
para app de terceiro, cores da marca só no que é nosso, chapado só onde a plataforma pinta, escuro
como identidade, monoespaçado como voz, **Sway + Arch Linux** como alvo, só FOSS, userland,
determinístico, grade 108 com zona segura, fonte única e `--check`.

## Coordenação com a sessão do Sway

Há uma sessão em `desktop/170a-theme-gen` mexendo em `brand/make_theme.py`, `brand/tokens.json`,
`brand/dist/` e `dotfiles/` do Sway. Esta rodada:

- não edita esses arquivos;
- não edita `brand/README.md` nem `brand/DESIGN.md`;
- cria arquivos novos (`SEPARATION.md`, `SECURITY.md`, `brand/RULES.md`, `brand/AGENTS.md`,
  `brand/ICONS.md`, `brand/manifest.json`, `brand/Makefile`, `brand/desktop/`, `brand/android/`,
  `brand/make_icon_theme.py`, testes);
- mexe só no `README.md` da raiz (documentos de base), sem tocar nas linhas de desktop;
- escreve em `brand/dist/icon-theme/`, subpasta que o `make_theme.py` não usa.

Se a sessão do Sway for mexer em `brand/README.md` ou `DESIGN.md`, os novos documentos entram por
link no fim, sem conflito de conteúdo.

## Mapa do backlog

- **189**: esta rodada: contrato, regras, protocolo, manifesto, tema de ícones XDG, chapado e
  `SECURITY.md`.
- **190**: separar o repo de identidade (F1/F2), bloqueado por licença e testes de consumidor.
- **191**: launcher Android: **Kvaesitso** decidido (`brand/android/launchers.md`) e pacote gerado; fechado.
- **192**: migrar os ícones de serviço de terceiros para os logos oficiais.
- **193**: emulador do desktop Redemoinho em Windows/macOS: vitrine em `tools/desktop-vm/` (VM Arch + Sway pelo cloud-init, sem root no host); não é suporte nativo.
- **194**: fuzzing do SVG, checksums e CI de segurança.
