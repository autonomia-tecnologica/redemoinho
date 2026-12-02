# AGENTS: como uma LLM aplica a identidade Redemoinho

Este arquivo é o protocolo para um agente (LLM) orquestrar a identidade. A LLM **decide o passo e
lê o resultado**; os scripts **produzem o resultado**. Se um passo não tiver comando determinístico,
ele não está pronto: pare e proponha o script antes de "aplicar no olho".

## Leia antes de mexer

1. `docs/brand/RULES.md`: as regras duras e o que está aberto.
2. `docs/brand/DESIGN.md`: o sistema: cor, tipo, espaço, componentes, plataformas.
3. `brand/tokens.json`: a fonte única de cor, tipo, grade, movimento e plataforma.
4. `docs/brand/ICONS.md`: as classes de ícone e o que cada plataforma pinta.
5. `brand/manifest.json`: o que é identidade, o que é consumidor e o que bloqueia a extração.
6. `docs/brand/desktop/README.md`: a primeira fatia (Sway + Arch) e o menu de apps do Sway.
7. `docs/brand/android/launchers.md`: o launcher Android, que é outra fatia ().

## Regra de ouro

```
LLM  -> escolhe o alvo, o gancho e a ordem; lê o erro; pede o próximo comando
script -> gera, valida e escreve; mesmo comando = mesmo byte
```

A LLM **não** edita `brand/dist/`, não escreve hex "quase igual", não inventa tamanho de fonte, não
redesenha logo de terceiro e não usa `sudo`. Ela edita a fonte (token, manifesto, SVG, config) e
roda o gerador.

## Tema

- Só escuro no desktop, portal, apps e visualizador (ARCH.md, 207). O Lauda é a única exceção: é um
  editor de texto e o tema claro dele não se toca.

## Fluxo

1. **Classifique o alvo**
   - é nosso? (app da suíte, portal, símbolo, serviço próprio) → asset próprio, paleta da marca;
   - é de terceiro? (Firefox, Streaming, Photos, Movie-manager...) → logo oficial, cor original, placa navy.
2. **Classifique a plataforma**: o desktop suportado é **Sway + Arch Linux base**; Manjaro,
   EndeavourOS e outros derivados são compatibilidade, não dependência. Não introduza pacote ou
   caminho de derivado; as dependências do desktop estão declaradas em `dotfiles/pkg/arch-base.txt`.
   Android e web são portas; serviço/portal vem por último (consome os
   mesmos SVGs). O **launcher Android** é o  (pacote de ícones + `monochrome`), não o
   Rofi/Fuzzel do Sway. GNOME/KDE/X11 não são alvo: se o pedido for para eles, pare e mande para o
   backlog.
3. **Escolha o gancho menos invasivo**, nesta ordem:
   1. gerador da identidade (`make_theme.py`, `make_icon_theme.py`);
   2. configuração nativa do app;
   3. CSS injetado (quando o app aceita);
   4. fork, **nunca** nesta fase.
4. **Edite a fonte, não a saída**: `tokens.json`, `brand/desktop/icons.json`, o SVG em
   `brand/`. Arquivo em `brand/dist/` é descartável.
5. **Rode o comando determinístico** (tabela abaixo) e leia a saída.
6. **Confira**: `--check`, testes, contraste, zona segura, olho humano quando for visual.
7. **Entregue** o diff com arquivos, tokens usados, comandos e validação. Se algo ficou aberto,
   diga o que e por quê.

## Comandos

Rodar da raiz do repo:

| objetivo | comando |
|---|---|
| gerar todos os temas de plataforma | `make -C brand generate` |
| conferir se `dist/` está atualizado | `make -C brand check` |
| gerar o tema de ícones XDG | `python3 brand/make_icon_theme.py` |
| conferir o tema de ícones | `python3 brand/make_icon_theme.py --check` |
| instalar o tema de ícones no usuário | `make -C brand install-icons` |
| gerar PNG/favicon/adaptativo | `python3 brand/make_icons.py` |
| validar a grade dos serviços | `python3 brand/make_services.py --check` |
| validar a família de interface | `python3 brand/make_ui_icons.py --check` |
| gerar papel de parede | `python3 brand/make_wallpaper.py` |
| testes da identidade | `make -C brand test` |

Nada acima pede root. O destino do `install-icons` é
`${XDG_DATA_HOME:-$HOME/.local/share}/icons/Redemoinho`; `--dest` só aceita caminho dentro de
`$HOME`.

## Onde cada plataforma ganha o tema

| plataforma | arquivo/fonte | como aplicar | não faça |
|---|---|---|---|
| Sway | `brand/dist/sway/redemoinho-colors.conf` | `include` no topo do config; `redemoinho-theme` copia | editar o `dist` |
| Waybar | `brand/dist/waybar/style.css` | copiar para `~/.config/waybar/` | hex no `config.jsonc` |
| Ghostty | `brand/dist/ghostty/redemoinho` | copiar para `~/.config/ghostty/themes/` | mudar ANSI à mão |
| GTK 3/4 | `brand/dist/gtk-{3,4}.0/gtk.css` | copiar para `~/.config/gtk-*.0/` | misturar tema claro |
| KDE/Dolphin | `brand/dist/kde/Redemoinho.colors` | copiar para `~/.local/share/color-schemes/` e apontar `kdeglobals` | editar o esquema instalado |
| VLC | `brand/dist/vlc/redemoinho.conf` | `brand/install_vlc.py` mescla só `[qt]` no `vlcrc`; `redemoinho-theme` chama | skin `.vlt`, hex à mão |
| Firefox | `brand/dist/firefox/user.js` | copiar para o perfil (`--firefox`); só tema e papel de parede nativos | CSS de chrome/conteúdo, perfil errado |
| Rofi/Wofi (menu do Sway) | `brand/dist/rofi/redemoinho.rasi`, `brand/dist/wofi/style.css` | apontar no config do menu | chamar de launcher Android |
| Ícones XDG | `brand/dist/icon-theme/Redemoinho/` | `make -C brand install-icons` | copiar para `/usr` |
| Android (apps) | `brand/dist/android/values/colors.xml` e `brand/dist/android/Luna.java` (copiados pelo `build.py`) | consumir o artefato; ícone adaptativo pela grade | cor nova no app |
| Launcher Android | `brand/android/`, `docs/brand/ICONS.md` | : launcher FOSS + Lawnicons + pacote Redemoinho | criar pacote antes de escolher o launcher |
| Web/portal | `brand/dist/web/tokens.css`, ícones em `brand/{services,ui}/` | copiar para o estático do portal | CSS com hex solto |

## Ícones

- **Próprio:** SVG na grade 108, traço 7, zona segura de raio 33, só navy/moon.
  `make_services.py --check` é a régua.
- **Terceiro:** SVG oficial (vetor), cores originais, centralizado na placa navy de 108; o
  manifesto `brand/desktop/icons.json` exige `upstream` e `license`; nos serviços, o
  `brand/manifest.json` (`services.items`) classifica `own`/`upstream`/`pending` e o arquivo em
  `services/upstream/` exige `license`, `origin` e `sha256`. O gerador não recolore nem redesenha.
  Se só existir PNG, o item fica `pending` com placeholder nosso; não rasterize para "resolver".
- **Interface:** viewBox 24, traço 2, `currentColor`, `fill="none"`; `make_ui_icons.py --check`.
- **Chapado/tintável:** onde a plataforma pinta (`-symbolic` do GTK, `monochrome` do Android,
  `mask` na web), usar o mecanismo nativo. O `make_icon_theme.py` gera
  `symbolic/apps/<id>-symbolic.svg` a partir do `-symbolic` oficial, do nosso
  `desktop/symbolic/` ou do próprio ícone; o colorido oficial continua principal. Não derivar
  silhueta de logo cheio sem `"symbolic": "derive"` explícito.

## Userland

- Pode ler `/usr/share/icons` para achar o SVG oficial instalado pelo pacote.
- Não escreve em `/etc`, `/usr`, nem chama `sudo`, `pkexec` ou `doas`.
- Instalação é sempre `$HOME`: `~/.local/share/icons`, `~/.local/share/applications`,
  `~/.local/bin`, `~/.config`.
- Se o pedido exigir root (firewall, systemd de sistema, mount), ele **não é identidade**: pare e
  mande para a infra (`hosts/`, `services/`).

## Determinismo

- Um `--check` que falha é o contrato: o `dist` está velho ou a fonte mudou.
- Nada de valor aleatório, data, hostname ou caminho absoluto na saída.
- Ordem de arquivos e de manifesto é estável; `sort` quando necessário.
- A LLM não "corrige" a saída à mão: corrige a fonte e regenera.
- O mesmo comando tem de passar num clone limpo, sem estado escondido.

## Quando parar e perguntar

- Precisa de licença, marca ou aprovação de terceiro.
- Precisa de `sudo`/root ou de escrever fora de `$HOME`.
- Precisa escolher o **launcher Android** () ou mudar a fonte para monoespaçada (decisão
  de token na sessão de temas).
- O pedido é para GNOME, KDE/Plasma, X11 ou Windows/macOS nativo; o alvo é Sway + Arch Linux base.
  Emulador fora do Arch é o , futuro.
- Precisa de fork de app de terceiro.
- A regra e o pedido se contradizem (ex.: "deixa o logo colorido" num ícone próprio, "clareia o
  fundo" na identidade escura).
- O teste de contraste, zona segura ou acessibilidade falha e a correção muda o desenho.

Parar não é falhar: é não inventar decisão que é do Fulano Exemplo.

## Checklist de entrega

- [ ] classifiquei próprio × terceiro e a plataforma;
- [ ] editei a fonte, não o gerado;
- [ ] usei token, não hex solto;
- [ ] rodei o `--check` e os testes da pasta;
- [ ] o comando não pede root e o destino está em `$HOME`;
- [ ] registrei origem/licença quando entrou logo de terceiro;
- [ ] o diff diz o que mudou, por quê e o que ficou aberto;
- [ ] não toquei em arquivo de outra sessão sem combinar.
