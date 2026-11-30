# ARCH.md

Documento de desenho do Redemoinho: camadas, direção das dependências, dono de cada efeito e as
decisões do arquiteto. Onde código e documentação discordarem, vale este arquivo.

O usuário do Redemoinho é o arquiteto do próprio ambiente. O que ele pede é encaixado aqui antes de
virar código; se o pedido conflitar com uma seção deste documento, a sessão **para e avisa** antes de
executar, apontando a seção e a decisão em conflito. Conflito não se resolve em silêncio.

## Camadas

| camada | pasta/arquivos | responsabilidade | proibido |
|---|---|---|---|
| Marca | `brand/` (`tokens.json`, `make_*.py`, SVG-fonte de `apps/`, `services/` e `ui/`, `tests/`) | gerar tema, ícones, favicon e prévias a partir de `tokens.json` e dos SVG-fonte; saída em `brand/dist/` (fora do git) | pintar tela de app; falar com serviço externo; ler estado da máquina fora dos caminhos de instalação (`HOME`, `XDG_DATA_DIRS`, `ANDROID_SDK_ROOT`) |
| Apps | `apps/` (`<nome>/`, `tests/`, `brand_icon.py`) | um APK por pasta; build headless; ícone do app derivado da marca | instalar no aparelho; guardar dado do usuário; abrir serviço externo |
| Ambiente | `dotfiles/` (`home/` espelha o `$HOME`, `env/manifest.yaml`, `bin/`, `pkg/`, `secrets.enc.yaml`) | dono do ambiente do desktop: ponteiros do `$HOME`, variáveis, segredos cifrados, tema aplicado | elevar privilégio; gravar segredo em claro; abrir janela |
| Hosts | `hosts/<máquina>/` | declarar a máquina: cloud-init, units, scripts, `services.yaml` | embutir segredo; comandar serviço de outra máquina |
| Serviços | `services/<stack>/` (`compose.yaml`, units, scripts, README) | um stack por pasta, rodando na máquina declarada em `hosts/` | expor porta fora da rede sem `SECURITY.md`; escrever em `dotfiles/` |
| Ferramentas | `tools/<assunto>/` | ferramentas e scripts avulsos, um assunto por pasta; inclui `ai-workspace` e `atchi` | virar camada de app; importar código de `apps/` ou `brand/` |
| Dependências | `deps/arch.txt` | pacotes de repositório oficial do Arch para `make test` e CI | pacote de AUR ou de derivado |
| Automação | `Makefile`, `tests/`, `.github/workflows/` | rodar as suítes, a validação de camadas e a CI headless; consumir `deps/arch.txt` | elevar privilégio; guardar segredo |
| Documentos | `README.md`, `a lista de pendencias`, `SECURITY.md`, `SEPARATION.md`, `ARCH.md` | contrato do repo, backlog, segurança, separação e desenho | virar histórico ou diário |

## Direção de dependência

- `brand/` é a montante: consome `tokens.json` e os SVG-fonte (`redemoinho.svg`, `apps/`, `services/`,
  `ui/`) e escreve `brand/dist/`.
- A fonte de `brand/` (tokens e SVG) é contrato de build e `brand/dist/` é o artefato de runtime:
  `apps/brand_icon.py` lê o SVG no build do APK e `redemoinho-theme` chama os geradores; `dotfiles/`
  aplica o que saiu de `brand/dist/`. Chamar o dono (executar o gerador ou ler o SVG) não é importar a
  camada; nenhum consumidor escreve em `brand/`.
- `hosts/` referencia `services/` por caminho e mantém cópia dos ícones de `brand/services/` e
  `brand/ui/` (o `app.py` serve a cópia); não importa código de outra camada.
- `services/` pode ler `dotfiles/` (segredos e `pkg/`), nunca escrever nele; não conhece `hosts/`.
- `tools/` não importa código de `apps/`, `brand/`, `dotfiles/` nem `services/`; é folha. Exceção de
  caminho: `tools/secrets` lê e escreve `dotfiles/secrets.enc.yaml`.
- `apps/` não importa `dotfiles/` nem `tools/`.
- Camada de baixo não importa camada de cima. Ciclo entre camadas é proibido; ciclo dentro da mesma
  camada só com import local e motivo declarado no arquivo.

## Dono único por efeito

| efeito | dono | como se pede |
|---|---|---|
| cor e tema | `brand/tokens.json` (única fonte) com `make_theme.py` | muda o token; roda `redemoinho-theme` |
| ícone de marca, serviço e interface | SVG em `brand/redemoinho.svg`, `brand/apps/`, `brand/services/` e `brand/ui/`, validado pelos `make_*.py` | edita o SVG; roda o validador |
| tema aplicado no desktop | `dotfiles/home/.local/bin/redemoinho-theme` | roda o script; ele gera `brand/dist/` e copia com backup |
| alternância color/mono | `dotfiles/home/.local/bin/redemoinho-mode` | roda o script |
| ponteiro do `$HOME` | `dotfiles/bin/link-configs.sh` | adiciona o arquivo em `dotfiles/home/` e roda o script |
| variável de ambiente e segredo | `dotfiles/env/manifest.yaml` + `dotfiles/bin/apply-env.py` | declara o alvo no manifesto; roda o engine |
| build de APK | `apps/<nome>/build.py` | roda na pasta do app |
| ícone de app | `apps/brand_icon.py`, lendo os SVG de `brand/` (não `dist/`) | chamado pelo `build.py` |
| id do backlog | `a lista de pendencias` (próximo id no topo) | a sessão principal escreve |
| texto ao usuário | recurso do app (`android/res/values/strings.xml`) ou o README | não nasce no meio da lógica |
| chamada a serviço externo | `tools/atchi/atchi/jev.py` (Jev) e o README de cada stack em `services/<stack>/` (único ponto de chamada) | o módulo/stack chama; nada de socket, servidor ou API própria fora dele |
| escrita de arquivo | cada script no seu domínio: `redemoinho-theme`/`redemoinho-mode` (`$HOME`), `apply-env.py` (ambiente), `brand/make_*.py` (`brand/dist/`), `apps/<nome>/build.py` (APK), `hosts/<máquina>/scripts/` (máquina) | escreve só no próprio domínio; o resto pede ao dono |
| formatação de caminho | `pathlib` na camada dona; caminho de `$HOME` só em `dotfiles/bin/link-configs.sh` e `apply-env.py`; caminho do repo só em `apps/brand_icon.py` e nos scripts de `dotfiles/`/`hosts/` | resolve com a raiz da camada; não monta string com `/home/...` |
| persistência | `dotfiles/secrets.enc.yaml` (sops), `App/`/`Arquivos/` do `tools/atchi/`, `~/.config/ai-workspace/state/`, `brand/tokens.json` | o dono do arquivo grava; nenhum outro escreve |
| i18n | não se aplica: pt-BR único; o texto mora em `strings.xml`/README | não há catálogo de locale nem `t()`; texto novo em pt-BR no recurso do app/README |
| configuração da sessão de IA | `~/.config/ai-workspace/config.yaml`, dono `tools/ai-workspace` | a pessoa edita; a sessão não |
| registro do que rodou | `~/.config/ai-workspace/state/`, dono `tools/ai-workspace` | a ferramenta escreve |

## Tema e superfícies

- Uma fonte, `brand/tokens.json`, e um gerador, `brand/make_theme.py`. Nenhuma superfície visual ganha
  estilo próprio fora do artefato gerado; valor fixo em CSS/config de app é dívida.
- Cada superfície declara de onde lê o tema: Sway (`redemoinho-colors.conf`), Waybar (`style.css`),
  Rofi (`redemoinho.rasi`), GTK 3/4 (`gtk.css` + `settings.ini`), Ghostty (`themes/redemoinho`), Qt
  (`QT_QPA_PLATFORMTHEME=gtk3`) e terminal (config do app).
- App novo só entra se consumir uma dessas superfícies: GTK3/GTK4, Qt pelo plugin GTK3 ou terminal.
  Electron/Chromium exige arquivo de tema próprio e motivo registrado; a exceção vira dívida.
- `settings.ini` do GTK é gerado e adotado como o CSS: fonte, ícone, cursor e preferência de tema não
  ficam em arquivo de máquina editado à mão.

## Eventos

Não há barramento nem processo residente. O que existe: units do `systemd` declaradas em
`hosts/<máquina>/systemd/`, stacks do compose em `services/`, e leitura sob demanda (git, pacman,
`dotfiles/pkg/`, `a lista de pendencias`). Sinal só acorda; estado vem por releitura do arquivo, não por
mensagem.

## Ciclo de vida do agente

A sessão roda na ferramenta da pessoa (Claude Code hoje, OpenCode também) e nunca abre janela. Quem
prepara arquivos é `tools/ai-workspace` (configuração, caminhos, backlog, regras); a ferramenta
externa é dona de id de sessão, retomada e fim. `dotfiles/` entrega o ambiente que a sessão usa; o
`ARCH.md` e o `a lista de pendencias` entregam o desenho e o trabalho aberto.

Acima de 200k de contexto, a sessão principal ou o subagente para e entrega ao arquiteto para limpar
a sessão; por isso o mínimo fica na sessão principal e o resto vai para subagente. "Ignore limites de
contexto" manda ir ao máximo definido (no estilo `/goal`).

## Adaptadores de agente

`tools/ai-workspace` é o adaptador: toda diferença entre agentes (Claude, OpenCode) passa por ele, não
por `if` espalhado. A sessão não escreve na cópia instalada do harness; entrega o comando de uma linha
que leva o harness do repo à cópia instalada.

## Integração externa

A fronteira é o `hosts/`: NAS (remote git `nas:`, Syncthing, mídia), VPS (VPS) e os stacks de
`services/` (Caddy como borda, Calibre, Immich, Jellyfin, AdGuard). Cada serviço tem um único ponto de
chamada, declarado no README do stack; nada de socket, servidor ou API própria fora dele.

## Config e estado

| arquivo | dono do formato | escritores |
|---|---|---|
| `brand/tokens.json` | `brand/` | a pessoa |
| `brand/dist/` (gerado, fora do git) | `brand/make_*.py` | `redemoinho-theme` e os geradores |
| `dotfiles/env/manifest.yaml` | `apply-env.py` | `apply-env.py` |
| `dotfiles/secrets.enc.yaml` | sops + age | a pessoa; `tools/secrets/*` e `services/backup` |
| `hosts/<máquina>/*.yaml` | `render.py` do host | a pessoa |
| `~/.config/ai-workspace/config.yaml` | `tools/ai-workspace` | a pessoa |
| `~/.config/ai-workspace/state/` | `tools/ai-workspace` | a ferramenta |
| `a lista de pendencias` | `tools/ai-workspace`, ids globais | a sessão principal |
| `ARCH.md` | a pessoa (arquiteta) | a sessão propõe; a pessoa decide |
| `dotfiles/pkg/*.txt` | snapshot manual | a pessoa |
| `apps/<nome>/config.json` | `build.py` do app | a pessoa |

## Idioma e contratos

- Código em inglês: pastas, arquivos, identificadores. Texto para gente, comentário e README em pt-BR.
- Sem i18n multi-idioma: a interface é só pt-BR e o texto mora em `strings.xml` do app ou no README,
  nunca no meio da lógica.
- Não há mecanismo de i18n (catálogo, `t()`, troca de locale): esta é a exceção declarada ao
  `arch-format`; o freio `tests/test_architecture.py` cobra a seção, não um catálogo.
- Chave de config e rótulo de formato ficam como string e são nomeados aqui quando fogem da regra.
- Nome antigo só como constante `LEGACY_*`, para leitura e migração.

## Backlog

- Um arquivo, `a lista de pendencias`, com id global e `Próximo id` no topo; entrega concluída sai do arquivo.
- `## Refinadas` e `## A refinar` são o estado; dentro deles, a área é um `###` e o item é `####`.
- Áreas fixas, nesta ordem de atenção: Segurança, Serviços, Tema Linux, Tema Android, Identidade,
  Arquitetura. `## Outros` fica fora do despacho.
- `Categoria` continua sendo o freio do harness (`Segurança`, `HARNESS.md`, `Arquitetura`),
  independente da área; não usar `Categoria` como área.
- Item novo entra em uma área só. Se cruzar áreas, vale o dono do efeito (`Dono único por efeito`) e
  a dependência vai em `Depende de`; não se cria área nova por app, stack ou máquina.
- Dentro da área, a ordem é `P0`–`P3` e id; a ordem das áreas é a de atenção. O parser do
  `tools/ai-workspace` lê a área da seção e agrupa por ela, com fallback para `Categoria`.

## Dívidas conhecidas

| dívida | motivo | direção da correção |
|---|---|---|
| este `ARCH.md` foi derivado do `README.md`, do `Makefile` e do código em 2026-11-30 | o repo não tinha `ARCH.md`; a sessão revisou os fatos contra o código no mesmo dia, mas as decisões de desenho ainda não passaram pelo arquiteto | aval da pessoa nas seções Camadas e Dono único; o que ela mudar vale sobre o texto atual |
| `dotfiles/pkg/*.txt` sem mecanismo de atualização | `bill backup pacman-pkgs` / `aur-pkgs` morreu | script de snapshot próprio ou remover os arquivos |
| menu único é script Python que monta a lista a cada clique (~165 ms antes do Rofi) | não há componente maduro com o bloco de ações e o visual atuais; a decisão de troca está aberta |  decide entre `nwg-menu`, Rofi combi e cache |

## Manutenção

- Mudou camada, dono, evento ou dívida, o `ARCH.md` muda no mesmo commit do código.
- A migração que fecha uma dívida tira a linha daqui e a do freio no mesmo commit.
- Pedido novo do arquiteto que conflite com seção existente: a sessão aponta o conflito e espera a
  decisão; não reescreve a seção por conta própria.

## Modularidade e paralelismo

- Um módulo por responsabilidade e um arquivo por módulo. Arquivo que serve a duas responsabilidades
  é dividido, não comentado.
- Arquivo não acumula camadas: regra de negócio, I/O, formatação e acesso a serviço externo não moram
  no mesmo arquivo. O ponto de entrada é fino; a lógica fica em módulo importável e testável.
- A divisão existe para o trabalho paralelo: uma fatia deve tocar poucos arquivos e `Caminhos`
  disjuntos, para duas worktrees não disputarem o mesmo arquivo no merge (`regras/dispatch.md`).
- Fatia que obriga a editar um arquivo central é sinal de desenho errado: divide o arquivo primeiro,
  ou a concentração vira linha em `## Dívidas conhecidas` com o motivo.
- Teste fica na suíte da pasta que cobre a unidade, nunca num arquivo único de testes do repo.

## Decisões do arquiteto

Uma linha por decisão: `- <regra> · <AAAA-MM-DD> · <escopo>`; escopo `geral` ou o nome do repo.
`geral` é ambiente: a cópia canônica é o `HARNESS.md` instalado e este arquivo guarda a leitura; o que
está só aqui vale para o Redemoinho até ser promovido ao harness pela pessoa (a sessão entrega o
comando/patch, nunca escreve na cópia instalada). Decisão nova entra aqui na hora em que a pessoa
responde, antes do próximo passo.

- A sessão pode ler o log do Caddy do NAS (só leitura; root só para isso enquanto o log não fica legível pelo `nas`) · 2026-11-29 · geral
- Nunca encher o `/tmp`: venv, download, render, build e qualquer saída pesada vão para o disco de dados, com a pasta dita no despacho; o scratchpad só leva arquivo pequeno, e quem cria apaga ao terminar · 2026-11-29 · geral
- Tom objetivo e técnico em documentação, comentários e texto de UI: sem metáfora, slogan ou texto de marketing · 2026-11-30 · geral
- Interface só em pt-BR, sem i18n multi-idioma: o texto ao usuário mora no `strings.xml` do app ou no README, nunca na lógica · 2026-11-30 · redemoinho
- Acima de 200k de contexto (sessão principal ou subagente) parar e entregar ao arquiteto para limpar a sessão; o mínimo fica na sessão principal. "Ignore limites de contexto" manda ir ao máximo definido · 2026-11-30 · geral
- Pacote de repositório oficial é o padrão; AUR só quando não houver alternativa oficial, com o motivo registrado no item · 2026-11-30 · redemoinho
- A home não tem pasta primária; o layout é `~/Repos` (só repositórios, inclusive o checkout `~/Repos/redemoinho`), `~/Scripts` (scripts e pastas soltas), `~/Apps` e `~/Biblioteca` na raiz; `~/Codes` e `~/Codes/home` não existem; o backlog pessoal foi absorvido no `a lista de pendencias` do Redemoinho · 2026-11-30 · geral
- Decisão do ambiente mora neste `ARCH.md`, não num arquivo solto na home; fora do repo só fica atalho (ponteiro de `$HOME`, hook de harness) · 2026-11-30 · redemoinho
- Código separado ao máximo em módulos e arquivos, uma responsabilidade por arquivo, para que fatias paralelas em worktree não disputem o mesmo arquivo · 2026-11-30 · redemoinho
- A licença é MIT para o código e CC BY 4.0 para o conteúdo · 2026-11-30 · redemoinho
- O Sway usa 5 workspaces por monitor; terminal/pasta à esquerda, Firefox/VM à direita; app sem regra cai na workspace 1 do monitor focado · 2026-11-30 · redemoinho
- O Moonlight troca para o VT do gamescope manualmente (Ctrl+Alt+F2) · 2026-11-30 · redemoinho
- Compra de hardware e failover (roteador, 4G, caixa do S24) mora na Biblioteca, não no backlog · 2026-11-30 · geral
- Coisas visuais são testadas no guest Arch+Sway do vm-vpn, headless; o desktop da pessoa não é ambiente de teste · 2026-11-30 · geral
- Toda VM do vm-vpn nasce com pasta shared, copy/paste, aceleração GPU e guest tools (`spice-vdagent`/`qemu-guest-agent`); não se configura isso por VM · 2026-11-30 · redemoinho
- O modo preto e branco é um filtro monocromático por cima do desktop, não uma repintura dos apps · 2026-11-30 · redemoinho
- O `a lista de pendencias` é versionado neste repo: é o único backlog do ambiente e o histórico fica no commit; a regra genérica de gitignored não vale aqui · 2026-11-30 · redemoinho
- O que não é do repo (música, consultoria, S24, perfis, migração do desktop, hardware do NAS) mora em `## Outros` no backlog; a sessão não despacha de lá · 2026-11-30 · redemoinho
- Tema: uma fonte em `brand/tokens.json` e um gerador; superfície visual só consome artefato gerado, e app novo precisa ser GTK3/GTK4, Qt via `gtk3` ou terminal · 2026-11-30 · redemoinho
- Backlog segregado por área (Segurança, Serviços, Tema Linux, Tema Android, Identidade, Arquitetura) dentro de `Refinadas`/`A refinar`; `Categoria` continua sendo o freio · 2026-11-30 · redemoinho
- O `README.md` e o `ARCH.md` da raiz são divididos em pedaços menores por parte do repo: a raiz vira índice/contrato enxuto e o detalhe de cada camada mora na doc da própria pasta · 2026-11-30 · redemoinho
- Redemoinho só suporta tema escuro: o gerador não emite variante clara (`gtk-light.css`, `RedemoinhoLight.colors`, modo `light`) e nenhuma superfície aplica tema claro · 2026-11-30 · redemoinho
- Ação destrutiva/erro na UI usa o accent (azul claro) para chamar atenção, não vermelho; vermelho não faz parte do design system · 2026-11-30 · redemoinho
- Tema tratado como sistema único de geometria + tipografia em `tokens.json` (botão, aba, diálogo, input, espaçamento, fonte), gerado para todas as superfícies e validado na VM Arch + Waydroid + Chromium, numa rodada só — não item a item por widget · 2026-11-30 · redemoinho
- Interface unificada Linux/Android com componente maduro antes de Python próprio (rofi, yazi, nwg-menu, wofi); gerador de tema declarativo e enxuto, não script grande feito à mão · 2026-11-30 · redemoinho
