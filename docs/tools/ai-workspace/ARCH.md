# Arquitetura

Camadas, direção das dependências e dono de cada efeito do `ai-workspace`. Este arquivo vence o piso
genérico de [`docs/harness/arch-format.md`](../../harness/arch-format.md); onde código e texto discordarem, ou o
código se corrige, ou a divergência entra em `## Dívidas conhecidas` com o motivo.

[`docs/harness/HARNESS.md`](../../harness/HARNESS.md) é o texto de regra enxuto e canônico. A descrição aberta
mora em `docs/harness/regras/`; a cópia instalada é somente leitura e `CLAUDE.md`/config do OpenCode só
apontam para ela. Precedência: este `ARCH.md` vence em arquitetura; o `HARNESS.md` vence em segurança e
isolamento.

O alvo é headless. O `workspace` configura e prepara o ambiente; ele não abre janela, não desenha
interface, não é dono da sessão do agente e não mantém processo residente, servidor nem socket próprio.
Quem executa o agente é a ferramenta de sessão da pessoa (Claude Code ou OpenCode). O Herdr é a
integração externa de sessão: o workspace entrega o ambiente e a linha de comando, e o adaptador
`src/herdr.py` () é a única fronteira que fala com ele.

Nome oficial: `ai-workspace`, o mesmo do repo, do comando, da pasta de config e da cópia instalada.
Repo público em `github.com/org-exemplo/ai-workspace` (`origin`): nada sensível no repo nem no
histórico; push só quando o mantenedor pedir.

## Camadas

| camada | pasta/arquivos | responsabilidade | proibido |
|---|---|---|---|
| Fundação | `src/paths.py`, `src/yaml_min.py`, `src/i18n.py`, `src/colors.py`, `src/backlog.py`, `i18n/` | dono único dos caminhos da config, do estado e da cópia instalada; leitor/escritor do subconjunto YAML; texto ao usuário; sequências ANSI para saída de texto; parser do `a lista de pendencias` | importar camada acima; abrir processo; chamar serviço externo; escrever conteúdo de estado (só `paths.py` cria a estrutura e migra o layout legado) |
| Núcleo | `src/lib.py`, `src/agents/` | config, perfis e settings geradas; adaptadores que traduzem um perfil em arquivos de harness e linha de comando | executar o agente; chamar o Herdr; importar camada acima; desenhar interface |
| Serviços | `src/drift.py`, `src/tasks.py` | doctor do harness instalado; resumo/render das tarefas do `a lista de pendencias` | escrever a config; chamar o Herdr; importar camada acima |
| Integração externa | `src/herdr.py`, `src/worktrees.py` | única fronteira de `src/` com o Herdr, mínima: só o que um comando do workspace usa (abrir workspace, dividir terminal, subir agente, publicar tokens, worktree create/list/remove); `worktrees.py` é o comando de worktree (resolve repo, valida branch, delega ao adaptador e faz o merge git) | abrir socket ou servidor próprio; expor API de controle; guardar estado de sessão; executar o agente ou enviar entrada a ele; embrulhar operação sem chamador; ser chamado por camada abaixo; reimplementar `git worktree` fora do Herdr |
| Plugins do Herdr | `herdr-plugin/` | popups v1 linkáveis (`redemoinho.tasks`, `redemoinho.repos`, `redemoinho.diff`, `redemoinho.github`, `redemoinho.sessions`); leem `HERDR_PLUGIN_CONTEXT_JSON` e chamam `herdr`, `bin/workspace`, `git` ou `gh` direto; só o `github` commita e empurra, por ação explícita, com a chave da pessoa ou uma deploy key | abrir socket ou servidor próprio; executar agente ou enviar entrada; fechar pane/sessão; forçar push; commitar ou empurrar fora do `github`; criar/remover worktree; duplicar o parser do `a lista de pendencias` ou a lógica de `src/` |
| Instalação e atualização | `src/installer.py`, `src/installer_tui.py`, `src/config_cmd.py`, `src/updater.py` | instalação/remoção com manifesto e backup; `workspace config update`; atualização e rollback | executar comando administrativo; executar o agente; chamar o Herdr; desenhar interface (a tela cheia de `installer_tui.py` é dívida até o ) |
| Entrada | `bin/workspace`, `src/cli.py` | launcher e despacho dos comandos | implementar efeito que tem dono; abrir o agente por conta própria; chamar o Herdr fora de `src/herdr.py` |
| Regra | `docs/harness/` | texto de regra e declaração (`HARNESS.md`, `arch-format.md`, `choke-point.md`, `README.md`, `regras/`, `enforced.yaml`) | importar `src/` ou `tests/`; virar dependência de runtime |
| Freio | `security/` | motor instalado (`gate.py`, `opencode-state.js`, `settings.json`) | importar `src/` ou `tests/`; depender de terceiros |
| Freios | `tests/` | provas executáveis: camadas, efeitos proibidos, idioma, config e este arquivo | ser importado por `src/` ou `bin/` |

## Direção de dependência

`A → B` significa "A pode importar B". A direção permitida, de cima para baixo:

`bin/` e `src/cli.py` → instalação e atualização → integração externa → serviços → núcleo → fundação

Permitido:

- cada camada importa a de baixo; a fundação é a única sem dependência de outra camada de `src/`;
- uma camada importa a própria camada (`config_cmd` usa `installer`, `updater` usa `config_cmd`);
- import local para quebrar ciclo dentro da mesma camada, com o motivo no código: `agents/base` importa
  `lib` dentro da função porque `lib` é a camada de baixo, mas o adaptador só a consulta quando há
  perfil configurado.

Proibido:

- camada de baixo importar camada de cima;
- ciclo entre camadas diferentes; ciclo dentro da mesma camada sem import local e motivo;
- `src/` importar `security/`, `tests/` ou `docs/harness/`; `bin/` importar `tests/`;
- qualquer módulo de `src/` fora de `src/herdr.py` chamar o Herdr;
- qualquer módulo abrir socket, servidor ou API de controle própria;
- qualquer módulo executar o agente ou desenhar interface.

## Dono único por efeito

Todo efeito tem um dono; o resto pede a ele. A pergunta é "quem pode produzir este efeito?", não
"este código é igual?".

| efeito | dono | como pedir |
|---|---|---|
| texto ao usuário | `src/i18n.py` + `i18n/` | `t("chave", ...)`; texto de usuário não nasce no código |
| caminho de config, estado e cópia instalada | `src/paths.py` | `paths.config_path()`, `paths.state_dir()`, `paths.install_dir()`; não reimplemente `Path.home() / ...` |
| leitura e escrita do `config.yaml` | `src/lib.py` | `lib.read_config()`; a escrita passa só por `lib.write_config_text` (com backup) |
| settings geradas do perfil | `src/lib.py` (`ensure_profile_settings`) + `src/agents/*` (`prepare`) | o adaptador pede ao núcleo; o núcleo grava o arquivo do formato |
| linha do agente | `src/agents/` | `agents.adapter_for(perfil).launch()`; a linha é impressa, nunca executada pelo workspace |
| chamada ao Herdr a partir de `src/` | `src/herdr.py` | o comando pede ao adaptador; nada de `subprocess` com o Herdr fora dele |
| ação/observação do Herdr fora do workspace | o plugin/ação do Herdr | chama `herdr` direto, sem wrapper Python; o adaptador não embrulha operação sem chamador |
| lista de repos do plugin | `src/worktrees.py` (`configured_repos`) | o plugin `repos` importa a função; não relê a config nem ganha parser próprio |
| obra de worktree | `src/worktrees.py` | funções do módulo; `new`/`list`/`remove` pedem ao adaptador do Herdr, `merge` é git; nenhum outro lugar cria ou remove worktree |
| lista e resumo das tarefas | `src/tasks.py` | funções do módulo; o parser continua em `src/backlog.py` |
| manifesto e backup da instalação | `src/installer.py` | o instalador e o `remove.sh` pedem a ele |
| registro do que a config já ofereceu | `src/config_cmd.py` | `load_offered`/`save_offered` em `$WS_STATE/config-offered.json` |
| registro e cópia da atualização | `src/updater.py` | `read_record`/`write_record` e `snapshot_path` |
| parser do `a lista de pendencias` | `src/backlog.py` | funções do módulo; formato do backlog não é reimplementado |
| formatação de caminho | `src/lib.py` (`expand_path`) | chame o dono; não reimplemente `expanduser` para outro fim |
| i18n | `src/i18n.py` + `i18n/pt-BR.json` | `t("chave", ...)` |

A config é editada pela pessoa e pelo `lib.write_config_text`; nenhum outro módulo abre o mesmo arquivo
para escrita. O `config.yaml` é o único dado de entrada; o estado derivado fica em `$WS_STATE`.

## Eventos

O workspace não mantém barramento de eventos, processo residente nem estado vivo de sessão. Cada comando
lê o dono do estado no momento em que roda, e o estado não viaja em sinal.

| mudança | emissor | transporte | consumidor | dono |
|---|---|---|---|---|
| config editada | a pessoa ou `workspace config update --apply` | arquivo `config.yaml` | o próximo comando que a lê | `src/lib.py` |
| harness instalado mudou | instalador ou `config update` | árvore `~/.local/share/ai-workspace/harness` | `workspace doctor` (`src/drift.py`) | `src/drift.py` |
| settings de perfil geradas | `prepare` do adaptador | `$WS_STATE/settings/` | a ferramenta externa que sobe o agente | `src/lib.py` + `src/agents/` |
| agente ficou `done` ou `blocked` | Herdr | toast/som da UI do Herdr (`[ui.toast]`, `[ui.sound]`) | a pessoa | Herdr |
| resumo do backlog na sidebar | `workspace open` ou `workspace tasks` | `workspace report-metadata` (`--source redemoinho.tasks`, tokens `tasks`/`next`/`task`/`desc`) | Herdr (linha do espaço) | `src/herdr.py` |

Sem evento, sem cópia: quem precisa do estado relê o arquivo do dono.

## Ciclo de vida do agente

O workspace prepara o ambiente; a ferramenta de sessão externa executa e é dona do processo, da janela,
das abas, da retomada e do fim da sessão.

1. A pessoa abre a ferramenta de sessão e escolhe um perfil da `config.yaml`.
2. `workspace env [perfil]` imprime as variáveis do ambiente e `workspace command [perfil]` imprime a
   linha do agente. Nenhum dos dois executa o processo.
3. Antes da linha, o comando chama `adapter.prepare(perfil)`: o adaptador do harness gera os arquivos que
   o agente lê (settings do Claude, config do OpenCode, apontamento do `HARNESS.md`). O formato é do
   núcleo; o adaptador só declara o que o harness precisa.
4. A ferramenta externa sobe a linha e passa a ser dona do id, da retomada e do encerramento. O workspace
   não guarda id de sessão, não restaura aba e não mata processo que não criou. O aviso de `done` e
   `blocked` também é do Herdr (toast/som), não do workspace.
5. Sem `herdr` no `PATH`, `workspace env`, `command`, `install`, `config` e `update` continuam
   funcionando; só o comando que depende do Herdr falha com mensagem curta e o comando de instalação.

## Adaptadores de agente

Toda diferença de agente passa por `src/agents/`: `base.py` (contrato `Adapter`, escolha pelo harness),
`claude.py` e `opencode.py`. O contrato é `prepare` (arquivos gerados que o harness lê) e `launch` (linha
que sobe o agente). Fora de `src/agents/`, o código não ramifica por agente nesse caminho:
`lib.launch_command` monta a linha com esses métodos.

O adaptador nunca executa o agente e nunca chama o Herdr. Ele só devolve a linha e prepara os arquivos. A
geração de settings ainda mora em `lib` e será levada para o adaptador no  (ver dívidas).

## Integração externa

O Herdr é a ferramenta externa de sessão. A fronteira do workspace com ele é uma só e mínima:

- `src/herdr.py` é o único módulo de `src/` que chama o Herdr; ele embrulha só o que um comando do
  workspace usa hoje: `workspace create|list|close|focus`, `pane list`, `agent list|start`,
  `workspace report-metadata`, `worktree create|list|remove` e, para `restart`, `status server`,
  `server stop` e `server start`. O prefixo global `--machine <label>`, `--session <name>` e
  `--remote <ssh-target>` é repassado como veio, antes do subcomando, em toda chamada de `open`,
  `restart` e `worktree new|list|remove`; o adaptador não inventa host nem valor. Ele nunca mantém
  servidor próprio: quando `restart --server` sobe o servidor, o processo é o `herdr` headless do alvo,
  destacado do comando.
- `workspace open` mantém um espaço por repo. Na criação, o agente principal sobe no terminal central do
  espaço (o pane raiz devolvido por `workspace create`), sem `pane split` e sem terminal de shell; os
  subagentes ficam à direita por escolha posterior da pessoa. Quando `workspace list` + `pane list`
  mostram um terminal no repo resolvido, ele foca esse espaço (preferindo o `HERDR_WORKSPACE_ID` do
  chamador) e só republica os tokens, sem criar espaço, dividir terminal ou subir agente. O nome do
  agente vem do basename do repo, sanitizado para `[a-z][a-z0-9_-]{0,31}`, com sufixo `-2`, `-3`…
  quando a base já está entre os agentes vivos de `agent list`; o nome do perfil não é usado cru.
- `workspace restart [repo]` é o mesmo dono de `open`: lê o harness do agente atual com
  `herdr.agent_kind`, fecha o espaço do repo (`workspace close`) e recria pelo caminho compartilhado
  `_create_workspace` com o mesmo harness do agente atual (o perfil configurado para ele) e as settings
  geradas no momento; sem agente no espaço, usa o perfil padrão. O comando visível só valida e agenda;
  um helper destacado (`cli.py restart --detach`) espera o processo visível sair e então fecha e recria,
  porque fechar o espaço de dentro do próprio agente mataria o comando antes da recriação.
  `workspace restart --server` pede `server stop` e sobe o `herdr server` headless destacado,
  registrando em `$WS_STATE/restart.log`; o cliente reanexa com `herdr`. O workspace não mantém esse
  processo: ele é do Herdr e sai com `server stop`.
- A sidebar é do Herdr; o workspace só publica o que o Herdr não infere. `workspace open` e
  `workspace tasks` mandam `workspace report-metadata` com `--source redemoinho.tasks` e quatro tokens
  curtos e estáveis: `tasks` (itens abertos), `next` (id do próximo item, vazio quando não há), `task`
  (título do próximo) e `desc` (descrição curta do próximo, até 120 caracteres). Nome, `branch`,
  `git_status`, `agent`, `terminal_title` e `state_icon` já são campos do Herdr e não são duplicados.
  Sem consumidor, não há `pane report-metadata`: o workspace não publica token de agente. Onde os
  tokens aparecem é escolha da pessoa, em `[ui.sidebar.spaces].rows` do `~/.config/herdr/config.toml`;
  o workspace não escreve nem gera essa config.
- Notificação de `done` e `blocked` é do Herdr. Ele classifica o agente em `idle`, `working`, `blocked`
  e `done` e dispara toast/som (`[ui.toast]`, `[ui.sound]`) quando o agente muda de estado em espaço de
  segundo plano. O workspace não faz `agent wait` em polling, não mantém daemon, cron ou estado de
  sessão e não chama `notification show`; ligar o aviso é escolha da pessoa na config do Herdr.
- `src/worktrees.py` é o dono do comando de worktree: resolve o repo, valida a branch e delega
  `new`/`list`/`remove` ao adaptador. `merge` continua git (`git merge --no-ff`) porque o Herdr não
  mergeia. O módulo não roda `git worktree`; o checkout e o workspace pertencem ao Herdr. O antigo
  preparo de `.workspace.yaml` (`include`, `shared`, `setup`) saiu: o Herdr não o cobre e o repositório
  é dono do próprio setup (ver README).
- Operação sem chamador não ganha função: `agent get|read|wait`, `pane read|wait-output` e
  `notification show` não têm wrapper enquanto nenhum comando ou plugin desta fatia as pedir. As listas
  `workspace list`, `pane list` e `agent list` só existem para `open` idempotente e para o nome livre do
  agente. O aviso de estado é nativo do Herdr; um aviso manual pontual chama `herdr` direto.
- Mínimo de código: wrapper só com consumidor. `tests/test_herdr.py` lê `src/herdr.py`, lista as
  funções públicas e reprova cada uma sem chamador em `src/*.py` ou `herdr-plugin/**/*.py` (fora do
  próprio adaptador e de `tests/`). A allowlist é vazia: exceção exige edição explícita e motivo. O
  freio é estático e simples; não prova uso em runtime.
- Quando a operação é natural de um plugin ou ação do Herdr, o próprio plugin chama `herdr` direto, sem
  wrapper Python e sem passar por `src/herdr.py`. O adaptador continua só para o que o workspace executa.
- Os popups linkáveis vivem em subpastas de `herdr-plugin/` (`repos`, `diff`, `github`, `sessions`, além de
  `tasks`). Cada um lê `HERDR_PLUGIN_CONTEXT_JSON` e é dono do próprio efeito de leitura: `repos` pede a
  lista a `src/worktrees.py` (`configured_repos`) e abre o escolhido com `bin/workspace open`; `diff` usa
  `git -C` somente leitura (`rev-parse`, `status`, `diff`, com `--no-optional-locks`); `github` lista
  `gh pr list` e `gh pr checks` e, nas ações explícitas `commit` e `push`, usa `git` para commitar e
  empurrar; `sessions` chama `herdr agent list` direto e filtra o espaço atual. Fora do `github`, nenhum
  plugin executa agente, envia entrada, fecha pane/sessão, commita, empurra ou cria/remove worktree, e
  nenhum duplica o parser do `a lista de pendencias` ou a lógica de `src/`.
- `github commit` e `github push` são o caminho da sessão para fechar a fatia sem digitar passphrase:
  `GIT_TERMINAL_PROMPT=0`, ssh com `BatchMode=yes` e `SSH_ASKPASS_REQUIRE=never`, chave em
  `HERDR_GIT_SSH_KEY` ou, quando existe, `~/.ssh/id_ed25519`. A chave é a da pessoa ou uma deploy key,
  autorizada no GitHub pela pessoa; para a sessão commitar sem passphrase, `HERDR_GIT_SSH_KEY` aponta
  para uma chave sem passphrase; o plugin não lê, copia nem guarda o segredo. O push é explícito,
  nunca `--force`, e a sessão só o faz quando a pessoa pede. Acesso ao `redemoinho` público continua
  dependendo do remote SSH e da chave autorizada, não de credencial em config do repo.
- Sem plugin linkado, o workspace não muda: `src/` e `bin/` não dependem de `herdr-plugin/`.
- Continuam proibidos em qualquer caminho: `agent prompt`, `pane run`, `pane send-text`, `pane send-keys`,
  `pane close` e qualquer comando que execute o agente, feche ou mate a sessão. `--machine`, sessão
  nomeada (`--session`) e `--remote` são opções explícitas de `open` e `worktree new|list|remove`,
  repassadas sem host inventado; `env`, `command`, `backlog` e `tasks` não as aceitam. Evento ao vivo
  (`events.subscribe`) fica fora: o workspace não mantém processo residente nem estado vivo.
- `--trust-repository` nunca é passado por padrão. Uma chamada de worktree num repositório não confiável
  falha com a mensagem do Herdr; confiar no repositório é decisão explícita da pessoa.
- O workspace não expõe API de controle, não abre socket e não sobe servidor. O  (API própria)
  está substituído pelo  (consumir a API do Herdr).
- A API concreta do Herdr mora em `src/herdr.py`; este documento fixa a fronteira e a proibição de um
  segundo ponto de chamada em `src/`.
- Sem o Herdr instalado, o núcleo continua utilizável: `env`, `command`, `install`, `config`, `update`,
  `backlog` e `worktree merge` não dependem dele; `open` e `worktree new|list|remove` falham curto com
  `herdr.missing`.

## Config e estado

Cada arquivo tem um dono do formato. Os demais pedem a ele.

| arquivo | dono do formato | escritores |
|---|---|---|
| `~/.config/ai-workspace/config.yaml` | `src/paths.py` (`config_path`); `src/lib.py` lê e grava | a pessoa, editando; `lib.write_config_text` (edição textual mínima, com backup) |
| `~/.config/ai-workspace/state/` (`WS_STATE`) | `src/paths.py` (`state_dir`, `settings_dir`) | os donos de cada arquivo abaixo |
| `$WS_STATE/settings/<perfil>.json` | `src/lib.py` (`ensure_profile_settings`) | `lib`; o adaptador pede pelo `prepare` |
| `$WS_STATE/settings/opencode-<perfil>.json` e o plugin copiado | `src/agents/opencode.py` (`prepare`) | o adaptador, pelo `prepare` |
| `$WS_STATE/config-offered.json` | `src/config_cmd.py` (`state_path`) | `config_cmd`, por `save_offered` |
| `$WS_STATE/update-previous.json` e `$WS_STATE/update-snapshot/` | `src/updater.py` (`record_path`, `snapshot_path`) | `updater` |
| `~/.local/share/ai-workspace/{app,harness,security}` (código e harness instalados) | `src/paths.py` (`layout_root`, `harness_dir`, `security_dir`) | o instalador; os demais só leem |

Defaults: `src/paths.py` é o dono de `WS_STATE`, do caminho da config, da cópia instalada e dos overrides
`WS_STATE`, `AT_WS_CONFIG`, `AT_HARNESS_DIR`, `AT_SECURITY_DIR` e `AT_WS_INSTALL_DIR`. O layout antigo é
lido e migrado uma vez por `paths.migrate_layout()`, sem sobrescrever destino existente. Prova:
`grep -n "def state_dir\|def config_dir\|def install_dir\|def migrate_layout" src/paths.py`.

Config alvo (): `manage`, `harness_managed`, `ask_gate`, `decisions` e `profiles`. O modelo fica
em `config/config.example.yaml`; o repo guarda só a estrutura.

## Idioma e contratos

- Código em inglês: identificadores, comentários e docstrings; `tests/test_code_language.py` é o freio.
- Texto ao usuário por i18n, em `i18n/pt-BR.json`; pt-BR é o locale principal. Outro locale entra como
  arquivo novo em `i18n/`, sem texto no código.
- Este `ARCH.md` é escrito em pt-BR, como o `a lista de pendencias`.
- Contratos externos continuam strings e não seguem a regra de identificador: os campos de
  `enforced.yaml`, os rótulos do `a lista de pendencias` e as chaves de config.
- Nome antigo só aparece como constante `LEGACY_*` em `src/paths.py`, para leitura e migração do layout
  anterior; código novo não usa o nome antigo.

## Dívidas conhecidas

| dívida | motivo | direção da correção |
|---|---|---|
| `src/installer_tui.py` ainda desenha um assistente em tela cheia (curses) | nasceu antes do alvo headless; o instalador será texto puro | : remover `installer_tui.py`, `run_tui`, `tui_plan`, `perform_tui` e `CollectedUI`; o instalador chama só o modo texto |
| `src/colors.py` existe para colorir a saída do instalador | é a última sobra de estilo visual no núcleo | : com o instalador em texto puro, remover o módulo e a linha da camada |
| `src/lib.py` ainda gera settings e escolhe harness fora de `src/agents/` | a geração nasceu no núcleo antes do contrato `prepare` | : o adaptador do harness passa a ser dono da geração; `lib` só pede a ele |
| `src/cli.py` mantém `REMOVED_COMMANDS` para os nomes da interface antiga | a transição precisa de erro explícito, não de silêncio | remover a lista quando os nomes antigos não precisarem mais de mensagem dedicada |
| `config/config.example.yaml` ainda carrega `groups`, `main` e outras chaves da interface antiga | o encolhimento da config é do  | : deixar só `manage`, `harness_managed`, `ask_gate`, `decisions` e `profiles` |
| `i18n/pt-BR.json` ainda tem chaves da interface removida | a limpeza do i18n é do  e não bloqueia o núcleo | : apagar chave sem uso; `tests` de i18n passam a cobrir só o que existe |
| a cópia instalada do harness ainda depende de `workspace config update --apply` | o  (update unificado) não fechou | usar o comando de uma linha já entregue; migrar para `workspace update` quando o  fechar |

## Manutenção

- Mudou camada, dono ou dívida, este arquivo muda no mesmo commit do código.
- A migração que fecha uma dívida tira a linha daqui e a linha da allowlist do teste no mesmo commit.
- `tests/test_architecture.py` reprova `ARCH.md` ausente, seção mínima faltando, módulo de `src/` não
  citado, import de camada de cima, chamada ao multiplexador externo, efeito de terminal e nome antigo
  nos documentos headless.
- `tests/test_herdr.py` reprova função pública de `src/herdr.py` sem chamador fora de `tests/`; a
  allowlist é vazia e exceção exige edição explícita e motivo ("wrapper só com consumidor").
- `tests/test_herdr_plugins.py` cobre os quatro popups com fakes de `herdr`, `git` e `gh`, sem rede nem
  janela: manifestos, contexto, geometria e a fronteira de não controle.
- O teste mantém as allowlists vazias: exceção nova exige edição explícita e justificativa aqui.
- Quando o freio não couber, a dívida é declarada aqui com motivo e vira item de `Segurança`.
