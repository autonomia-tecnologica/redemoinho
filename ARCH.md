# ARCH.md

Documento de desenho do Redemoinho: camadas, direção das dependências, dono de cada efeito e as
decisões do arquiteto. Onde código e documentação discordarem, vale este arquivo.

O usuário do Redemoinho é o arquiteto do próprio ambiente. O que ele pede é encaixado aqui antes de
virar código; se o pedido conflitar com uma seção deste documento, a sessão **para e avisa** antes de
executar, apontando a seção e a decisão em conflito. Conflito não se resolve em silêncio.

## Camadas

| camada | pasta/arquivos | responsabilidade | proibido |
|---|---|---|---|
| Marca | `brand/` (`tokens.json`, `make_*.py`, SVG-fonte de `apps/`, `services/` e `ui/`, `tests/`) | gerar tema, ícones, favicon e prévias a partir de `tokens.json` e dos SVG-fonte; saída em `brand/dist/` (fora do git) | pintar tela de app; falar com serviço externo; ler estado da máquina |
| Apps | `apps/` (`<nome>/`, `tests/`, `brand_icon.py`) | um APK por pasta; build headless; ícone do app derivado da marca | instalar no aparelho; guardar dado do usuário; abrir serviço externo |
| Ambiente | `dotfiles/` (`home/` espelha o `$HOME`, `env/manifest.yaml`, `bin/`, `pkg/`, `secrets.enc.yaml`) | dono do ambiente do desktop: ponteiros do `$HOME`, variáveis, segredos cifrados, tema aplicado | elevar privilégio; gravar segredo em claro; abrir janela |
| Hosts | `hosts/<máquina>/` | declarar a máquina: cloud-init, units, scripts, `services.yaml` | embutir segredo; comandar serviço de outra máquina |
| Serviços | `services/<stack>/` (`compose.yaml`, units, scripts, README) | um stack por pasta, rodando na máquina declarada em `hosts/` | expor porta fora da rede sem `SECURITY.md`; escrever em `dotfiles/` |
| Ferramentas | `tools/<assunto>/` | ferramentas e scripts avulsos, um assunto por pasta; inclui `ai-workspace` e `atchi` | virar camada de app; importar código de `apps/` ou `brand/` |
| Dependências | `deps/arch.txt` | pacotes de repositório oficial do Arch para `make test` e CI | pacote de AUR ou de derivado |
| Automação | `Makefile`, `.github/workflows/` | rodar as suítes e a CI headless; consumir `deps/arch.txt` | elevar privilégio; guardar segredo |
| Documentos | `README.md`, `a lista de pendencias`, `SECURITY.md`, `SEPARATION.md`, `ARCH.md` | contrato do repo, backlog, segurança, separação e desenho | virar histórico ou diário |

## Direção de dependência

- `brand/` é a montante: consome `tokens.json` e os SVG-fonte (`redemoinho.svg`, `apps/`, `services/`,
  `ui/`) e escreve `brand/dist/`.
- `dotfiles/` e `apps/` consomem `brand/dist/`, mas hoje também leem a fonte: `apps/brand_icon.py` lê
  `brand/redemoinho.svg` e `brand/apps/alertas.svg`; `redemoinho-theme` executa
  `brand/make_theme.py` e `make_icons.py`. O desenho-alvo (só o artefato gerado) está na dívida.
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
| configuração da sessão de IA | `~/.config/ai-workspace/config.yaml`, dono `tools/ai-workspace` | a pessoa edita; a sessão não |
| registro do que rodou | `~/.config/ai-workspace/state/`, dono `tools/ai-workspace` | a ferramenta escreve |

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
- Chave de config e rótulo de formato ficam como string e são nomeados aqui quando fogem da regra.
- Nome antigo só como constante `LEGACY_*`, para leitura e migração.

## Dívidas conhecidas

| dívida | motivo | direção da correção |
|---|---|---|
| falta o freio `tests/test_architecture.py` na raiz | o `HARNESS.md` cita esse freio para a categoria Arquitetura, mas a raiz não tem `tests/`; este `ARCH.md` nasceu sem gate | criar o teste que reprova seção mínima faltando ou módulo não citado |
| este `ARCH.md` foi derivado do `README.md`, do `Makefile` e do código em 2026-11-30 | o repo não tinha `ARCH.md`; a sessão revisou os fatos contra o código no mesmo dia, mas as decisões de desenho ainda não passaram pelo arquiteto | aval da pessoa nas seções Camadas e Dono único; o que ela mudar vale sobre o texto atual |
| `a lista de pendencias` é versionado | o `HARNESS.md` diz que o backlog é gitignored, e o arquivo está no git | decidir: tirar do git ou corrigir a regra |
| decisão de escopo `geral` só vale neste repo | as decisões moram aqui, e sessão de outro repo não lê este `ARCH.md` | repetir a decisão no `ARCH.md` do outro repo ou aceitar o alcance local |
| `apps/` e `dotfiles/` consomem a fonte de `brand/`, não só `brand/dist/` | `apps/brand_icon.py` lê os SVG de `brand/` e `redemoinho-theme` executa `brand/make_theme.py`/`make_icons.py`; a direção declara só o artefato gerado | mover o consumo para `brand/dist/` ou aceitar a fonte como contrato e corrigir a direção |
| `brand/` lê estado da máquina | `make_icon_theme.py` lê `HOME`/`XDG_DATA_DIRS` e `make_android_iconpack.py` lê `ANDROID_SDK_ROOT`, apesar do "proibido ler estado da máquina" | declarar a exceção na camada ou receber os caminhos por argumento |
| quadro de donos sem os cinco efeitos mínimos | falta chamada a serviço externo, escrita de arquivo, formatação de caminho, persistência e i18n; o `arch-format` exige os cinco | mapear o dono real de cada efeito e preencher a tabela; até lá vale o dono da pasta |
| texto ao usuário sem i18n | o `README.md` diz "sem i18n" e o `arch-format` exige i18n; o portal tem pt-BR no `index.html`/`app.js`, e a decisão de pt-BR único cobre a língua, não o mecanismo | adotar i18n de uma locale nos apps/portal ou declarar a exceção e relaxar o formato |
| `dotfiles/pkg/*.txt` sem mecanismo de atualização | `bill backup pacman-pkgs` / `aur-pkgs` morreu | script de snapshot próprio ou remover os arquivos |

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
Decisão nova entra aqui na hora em que a pessoa responde, antes do próximo passo.

- A sessão pode ler o log do Caddy do NAS (só leitura; root só para isso enquanto o log não fica legível pelo `nas`) · 2026-11-29 · geral
- Nunca encher o `/tmp`: venv, download, render, build e qualquer saída pesada vão para o disco de dados, com a pasta dita no despacho; o scratchpad só leva arquivo pequeno, e quem cria apaga ao terminar · 2026-11-29 · geral
- Tom objetivo e técnico em documentação, comentários e texto de UI: sem metáfora, slogan ou texto de marketing · 2026-11-30 · geral
- Interface só em pt-BR, sem i18n multi-idioma: o texto ao usuário mora no `strings.xml` do app ou no README, nunca na lógica · 2026-11-30 · redemoinho
- Acima de 200k de contexto (sessão principal ou subagente) parar e entregar ao arquiteto para limpar a sessão; o mínimo fica na sessão principal. "Ignore limites de contexto" manda ir ao máximo definido · 2026-11-30 · geral
- No Redemoinho só entra pacote de repositório oficial; nada do AUR, nem como dependência nem como alternativa sugerida · 2026-11-30 · redemoinho
- A home não tem pasta primária; o layout é `~/Repos` (só repositórios, inclusive o checkout `~/Repos/redemoinho`), `~/Scripts` (scripts e pastas soltas), `~/Apps` e `~/Biblioteca` na raiz; `~/Codes` e `~/Codes/home` não existem; o backlog pessoal foi absorvido no `a lista de pendencias` do Redemoinho · 2026-11-30 · geral
- Decisão do ambiente mora neste `ARCH.md`, não num arquivo solto na home; fora do repo só fica atalho (ponteiro de `$HOME`, hook de harness) · 2026-11-30 · redemoinho
- Código separado ao máximo em módulos e arquivos, uma responsabilidade por arquivo, para que fatias paralelas em worktree não disputem o mesmo arquivo · 2026-11-30 · redemoinho
