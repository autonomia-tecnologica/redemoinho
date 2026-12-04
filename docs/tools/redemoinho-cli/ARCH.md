# Arquitetura

Camadas, direção das dependências e dono de cada efeito da CLI `redemoinho` (`tools/redemoinho-cli/`).
Este arquivo vence o piso genérico de [`docs/harness/arch-format.md`](../../harness/arch-format.md); onde
código e texto discordarem, ou o código se corrige, ou a divergência entra em `## Dívidas conhecidas`
com o motivo.

[`docs/harness/HARNESS.md`](../../harness/HARNESS.md) é o texto de regra enxuto e canônico. A descrição
aberta mora em `docs/harness/regras/`; a cópia instalada é somente leitura e `CLAUDE.md`/config do
OpenCode só apontam para ela. Precedência: este `ARCH.md` vence em arquitetura; o `HARNESS.md` vence em
segurança e isolamento.

Só existe uma CLI, `redemoinho`, e ela faz tudo do ambiente em linha de comando: harness, hooks, doctor,
backlog, tema, status line do Claude, completion e a tela de pendências. Não existem as CLIs `workspace` nem `ai-workspace`, e
o Herdr é usado direto, sem wrapper. O alvo é headless: a CLI configura e prepara o ambiente; não abre
janela, não é dona da sessão do agente e não mantém processo residente, servidor nem socket próprio, salvo `redemoinho 3d`
(exceção declarada abaixo e em `## Decisões do arquiteto` do `ARCH.md` da raiz).

## Camadas

| camada | pasta/arquivos | responsabilidade | proibido |
|---|---|---|---|
| Fundação | `redemoinho_cli/base/` (`paths`, `yaml_min`, `i18n`, `colors`), `src/paths.py`, `src/yaml_min.py`, `src/i18n.py`, `src/colors.py` (aliases idênticos de `base/`), `src/backlog.py`, `i18n/` | dono único dos caminhos da config, do estado e da cópia instalada; leitor/escritor do subconjunto YAML; texto ao usuário; sequências ANSI para saída de texto; parser do `BACKLOG.md`; `base/` só stdlib e copiado plano para a cópia instalada (`paths.py` e `yaml_min.py`) | importar camada acima; abrir processo; chamar serviço externo; escrever conteúdo de estado |
| Núcleo | `src/lib.py`, `src/agents/` | config, perfis e settings geradas; adaptadores que traduzem um perfil em arquivos de harness e linha de comando | executar o agente; importar camada acima; desenhar interface |
| Serviços | `src/drift.py`, `src/completion.py` | doctor do harness instalado; completion de bash, zsh e fish gerado do `commands.json` | escrever a config; importar camada acima |
| Instalação e tema | `src/installer.py`, `src/config_cmd.py`, `src/links.py`, `src/theme_cmd.py` | instalação/remoção com manifesto e backup; `harness update`; link `~/.local/bin/redemoinho` e nomes antigos; geração e adoção do tema | executar comando administrativo; executar o agente |
| Deploy | `src/deploy_cmd.py` | `redemoinho deploy <host>`: casca sobre o `ansible-playbook` do host (os playbooks moram na instância); confere ssh-agent e core no GitHub, envia a instância e roda o playbook com a senha de administrador pedida uma vez (`-K`) | importar `hosts/`; guardar a senha de administrador (argv, ambiente, log ou arquivo); fazer o push do repo público; executar o agente |
| Valores | `src/values_cmd.py` | `redemoinho vars list`, `get`, `set`, `unset`: valores da casa que não são segredo (IP, rede, nomes), em `instance/values.yaml`, e os `.env` da instância que o deploy instala | guardar segredo (senha, token, chave); importar `hosts/`; escrever fora de `instance/` |
| Backlog e pendências | `src/backlog_cmd.py`, `src/backlog_store.py`, `src/backlog_view.py`, `src/backlog_tui.py`, `src/spaces.py`, `src/pending.py`, `src/pending_core.py`, `src/pending_spec.py`, `src/pending_queue.py`, `src/pending_state.py`, `src/pending_relations.py`, `src/pending_tui_text.py`, `src/pending_wait.py`, `src/pending_tui.py` | `redemoinho backlog` (e o alias `redemoinho pending`), a tela única da pessoa: repos próprios (spaces), tarefas do `BACKLOG.md` e sessões (`pending/pendencia-*.json`) de cada um. `backlog_cmd.py` é a linha de comando (subcomandos, `--repo`, `--plain`, `--check`, `--wait`, `discard`); `spaces.py` descobre os repos próprios (o núcleo e `instance/repos/<nome>/`) e diz onde mora o backlog e a pasta de pendências de cada um; `backlog_store.py` é o único escritor do `BACKLOG.md` (flock, releitura sob a trava, id do `Próximo id`, reserva por sessão, troca atômica e `backlog.log`); `backlog_view.py` são as contagens e as linhas que a tela e o texto mostram; `backlog_tui.py` é o app (Spaces, menu do repo com Sessões e Tarefas, detalhe da tarefa, descarte de sessão); `pending_spec.py` é o dono do formato da pendência (schema 3 e o 2 antigo; recusa ciclo entre `requires`, `needs` e `after`); `pending_queue.py`, `pending_state.py` e `pending_relations.py` são regras puras (ordem da fila; travada, falha, descartada, fechada; libera e espera); `pending_core.py` é o dono do log, das respostas, da execução, do `verify`, do diff da revisão (git só de leitura montado no código), do descarte e da última atividade; `pending.py` é a confiança nas pastas e a API da tela; `pending_wait.py` é o `--wait`; `pending_tui.py` são as telas da sessão (Resumo, Fila, Feito) e `pending_tui_text.py` os textos puros delas | ler o log ou o arquivo de respostas fora de `pending_core.py`; escrever o `BACKLOG.md` fora de `backlog_store.py`; ler repo que não seja próprio; criar pasta dentro de outro repo; executar script de pendência (só JSON); rodar argv da pendência para mostrar diff; ler arquivo que não é da pessoa; rodar comando sem confirmação; descartar sessão sem a palavra digitada no terminal da pessoa; executar tarefa no `--wait`; abrir janela; executar o agente |
| Visualizador 3D | `src/view3d_cmd.py` | `redemoinho 3d <arquivo.glb>`: servidor HTTP só em `127.0.0.1`, somente leitura, que serve a página da pasta `tools/model3d/`, `brand/dist/web/tokens.css` (lido como dado) e o único GLB nomeado; abre o navegador padrão e para no Ctrl+C | servir outro arquivo, listar diretório ou aceitar `Host` que não seja o loopback; escutar fora de `127.0.0.1`; escrever arquivo; importar `tools/model3d/` ou `brand/` (lê só como dado); executar o agente; rodar código do modelo |
| Entrada | `redemoinho` (launcher de ~30 linhas), `commands.json`, `redemoinho_cli/app/` (`allowlist.py` lê e valida o `commands.json`; `main.py` é o dispatcher fino: ajuda, `list`, `--version` e comandos externos sem importar nada interno; `builtins.py` é a tabela dos comandos internos, importada só quando um deles roda), `src/cli.py` (alias idêntico de `app/builtins.py`) | dispatcher único, allowlist dos comandos e roteamento dos internos; import dos internos sempre preguiçoso, dentro da função que os roda | implementar efeito que tem dono; abrir o agente por conta própria; importar comando interno ou `features/` no topo do dispatcher |
| Regra | `docs/harness/` | texto de regra e declaração (`HARNESS.md`, `arch-format.md`, `choke-point.md`, `harness.md`, `regras/`, `enforced.yaml`) | importar `src/` ou `tests/`; virar dependência de runtime |
| Freio | `security/` | motor instalado (`gate.py`, `settings.json`) | importar `src/` ou `tests/`; depender de terceiros |
| Freios | `tests/` | provas executáveis: camadas, efeitos proibidos, idioma, config e este arquivo | ser importado por `src/` |

## Direção de dependência

`A → B` significa "A pode importar B". A direção permitida, de cima para baixo:

`redemoinho` → `redemoinho_cli/app/` (`builtins` só quando um comando interno roda) → backlog e pendências e visualizador 3D → instalação e tema → serviços → núcleo → fundação

Permitido:

- cada camada importa a de baixo; a fundação é a única sem dependência de outra camada de `src/`;
- uma camada importa a própria camada (`config_cmd` usa `installer`);
- import local para quebrar ciclo dentro da mesma camada, com o motivo no código.

Proibido:

- camada de baixo importar camada de cima;
- ciclo entre camadas diferentes; ciclo dentro da mesma camada sem import local e motivo;
- `src/` importar `security/`, `tests/` ou `docs/harness/`;
- qualquer módulo abrir socket, servidor ou API de controle própria, salvo `src/view3d_cmd.py` (decisão do arquiteto: o visualizador local de GLB, só em `127.0.0.1` e somente leitura);
- qualquer módulo executar o agente ou desenhar interface, salvo as telas de terminal de `src/backlog_tui.py` e `src/pending_tui.py`
  (decisão do arquiteto: o `redemoinho backlog` é a interface entre a IA e ele), que não abrem janela.

## Dono único por efeito

Todo efeito tem um dono; o resto pede a ele.

| efeito | dono | como pedir |
|---|---|---|
| nomes, descrições e subcomandos | `commands.json` | fonte única do dispatcher, da ajuda e do `completion`; nada lista comando à mão |
| texto ao usuário | `src/i18n.py` + `i18n/` | `t("chave", ...)`; texto de usuário não nasce no código |
| caminho de config, estado e cópia instalada | `src/paths.py` | `paths.config_path()`, `paths.state_dir()`, `paths.harness_dir()` |
| leitura e escrita do `config.yaml` | `src/lib.py` | `lib.read_config()`; a escrita passa só por `lib.write_config_text` (com backup) |
| settings geradas do perfil | `src/lib.py` (`ensure_profile_settings`) + `src/agents/*` (`prepare`) | o adaptador pede ao núcleo; o núcleo grava o arquivo do formato |
| linha do agente | `src/agents/` | `agents.adapter_for(perfil).launch()`; a linha é impressa, nunca executada |
| manifesto e backup da instalação | `src/installer.py` | `redemoinho harness install` e `harness remove` pedem a ele |
| registro do que a config já ofereceu | `src/config_cmd.py` | `load_offered`/`save_offered` em `$WS_STATE/config-offered.json` |
| link `~/.local/bin/redemoinho` e nomes antigos | `src/links.py` (`step`) | `redemoinho harness update` |
| hooks do gate nas settings do Claude | `src/installer.py` (`install_claude_hooks`) | `redemoinho hooks install` |
| parser do `BACKLOG.md` | `src/backlog.py` | funções do módulo; formato do backlog não é reimplementado |
| escrita do `BACKLOG.md` (de qualquer repo próprio) | `src/backlog_store.py` | `redemoinho backlog add`, `set`, `take`, `release`, `done`; nenhuma sessão edita o arquivo à mão |
| repos próprios (spaces) e onde mora o backlog e a pasta de pendências de cada um | `src/spaces.py` | `redemoinho backlog spaces`, `dir` e `--repo <nome>` |
| deploy de máquina | `src/deploy_cmd.py` | `redemoinho deploy nas`, `vps` ou `desktop` (`--check` só mostra); o Ansible é o motor e os playbooks vivem em `<instância>/hosts/<pasta>/ansible/` |
| valores da casa (não segredo) e `.env` exportados | `src/values_cmd.py` | `redemoinho set`, `get`, `unset` e `vars list`; o arquivo é `instance/values.yaml` |
| tema do desktop | `src/theme_cmd.py` | `redemoinho theme`; gera com `brand/theme/make_theme.py` e adota em `~/.config` |
| status line do Claude | `brand/desktop/claude-statusline.py` | `redemoinho claude-statusline` roda o script da camada de marca |
| leitura e ação sobre pendências (`pending/pendencia-*.json`) | `src/pending_spec.py` (formato); `src/pending_core.py` (log, respostas, execução e diff da revisão); `src/pending_queue.py` (ordem da fila); `src/pending_state.py` (regras puras do estado); `src/pending.py` (confiança e API da tela); `src/pending_wait.py` (espera da sessão) | `redemoinho backlog` (alias `redemoinho pending`; `--plain` só imprime, `--check` só valida e mostra a ordem, `--wait` espera e sai com um código, `discard` descarta com a palavra digitada); a tela e o `--wait` pedem a `pending.py`, que pede a `pending_core.py`, `pending_queue.py` e `pending_state.py` |
| visualizador de GLB e o servidor local dele | `src/view3d_cmd.py`; a página mora em `tools/model3d/` | `redemoinho 3d <arquivo.glb>` (`--no-open` só imprime o endereço); o servidor serve só a página, os tokens e o GLB nomeado |
| completion | `src/completion.py` | `redemoinho completion bash|zsh|fish` |

## Eventos

A CLI não mantém barramento de eventos, processo residente nem estado vivo. Cada comando lê o dono do
estado no momento em que roda.

| mudança | emissor | transporte | consumidor | dono |
|---|---|---|---|---|
| config editada | a pessoa ou `redemoinho harness update` | arquivo `config.yaml` | o próximo comando que a lê | `src/lib.py` |
| harness instalado mudou | instalador ou `harness update` | árvore `~/.local/share/ai-workspace/harness` | `redemoinho doctor` (`src/drift.py`) | `src/drift.py` |
| hooks do gate | `redemoinho hooks install` | `~/.claude/settings.json` | o Claude Code | `src/installer.py` |
| pendência, resposta, resultado de tarefa ou descarte | a sessão de IA (arquivo), a tela (resposta, tarefa, descarte) | arquivos em `pending/` (ou `pending/repos/<nome>/`) e `pendencia.log` | a tela (polling da impressão digital) e o `--wait` da sessão (código de saída) | `src/pending_core.py` |
| item do backlog criado, mudado, reservado ou fechado | `redemoinho backlog add|set|take|release|done` | `BACKLOG.md` e `backlog.log` na pasta de pendências do repo | a tela (polling) e as outras sessões, que releem sob a trava | `src/backlog_store.py` |

Sem evento, sem cópia: quem precisa do estado relê o arquivo do dono.

## Ciclo de vida do agente

A CLI prepara o ambiente; a ferramenta de sessão da pessoa executa e é dona do processo, da janela, das
abas, da retomada e do fim da sessão. O adaptador de `src/agents/` gera os arquivos que o agente lê
(settings do Claude, config do OpenCode, apontamento do `HARNESS.md`) e `redemoinho harness update` os
mantém em dia. A CLI não guarda id de sessão e não mata processo que não criou.

## Adaptadores de agente

Toda diferença de agente passa por `src/agents/`: `base.py` (contrato `Adapter`, escolha pelo harness),
`claude.py` e `opencode.py`. O contrato é `prepare` (arquivos gerados que o harness lê) e `launch` (linha
que sobe o agente). O adaptador nunca executa o agente.

## Integração externa

- O Herdr é usado direto pela pessoa; a CLI não tem wrapper, plugin nem chamada a ele além de
  `herdr server reload-config` ao aplicar o tema e do merge do bloco `[theme]` por `brand/herdr/install_herdr.py`.
- A CLI não expõe API de controle, não abre socket e não sobe servidor, salvo o visualizador `redemoinho 3d`: servidor efêmero só em `127.0.0.1`, somente leitura, que vive enquanto a pessoa não interrompe.
- `commands.json` só aceita caminhos relativos à raiz do repo; o nome do subcomando nunca vira busca no
  `PATH`, shell ou glob.

## Config e estado

Cada arquivo tem um dono do formato. Os demais pedem a ele.

| arquivo | dono do formato | escritores |
|---|---|---|
| `~/.config/ai-workspace/config.yaml` | `src/paths.py` (`config_path`); `src/lib.py` lê e grava | a pessoa, editando; `lib.write_config_text` (edição textual mínima, com backup) |
| `~/.config/ai-workspace/state/` (`WS_STATE`) | `src/paths.py` (`state_dir`, `settings_dir`) | os donos de cada arquivo abaixo |
| `$WS_STATE/settings/<perfil>.json` | `src/lib.py` (`ensure_profile_settings`) | `lib`; o adaptador pede pelo `prepare` |
| `$WS_STATE/settings/opencode-<perfil>.json` | `src/agents/opencode.py` (`prepare`) | o adaptador, pelo `prepare` |
| `$WS_STATE/config-offered.json` | `src/config_cmd.py` (`state_path`) | `config_cmd`, por `save_offered` |
| `~/.local/share/ai-workspace/{harness,security}` (harness e gate instalados) | `src/paths.py` (`layout_root`, `harness_dir`, `security_dir`) | o instalador e `harness update`; os demais só leem |

Defaults: `src/paths.py` é o dono de `WS_STATE`, do caminho da config, da cópia instalada e dos overrides
`WS_STATE`, `AT_WS_CONFIG`, `AT_HARNESS_DIR`, `AT_SECURITY_DIR` e `AT_WS_INSTALL_DIR`. Os nomes das
pastas em `~/.config` e `~/.local/share` são identificadores em disco herdados e seguem como estão até a
decisão de renomeá-los (ver dívidas).

## Idioma e contratos

- Código em inglês: identificadores, comentários e docstrings; `tests/test_code_language.py` é o freio.
- Nomes de comando, subcomando e flag em inglês. Todo texto exibido (ajuda, mensagens, erros) é pt-BR, por i18n, em `i18n/pt-BR.json`; pt-BR é o locale principal. Texto ainda fixo no código é dívida de retrofit (item de backlog). Outro locale entra como
  arquivo novo em `i18n/`, sem texto no código. As descrições de `commands.json` são dado da allowlist.
- Este `ARCH.md` é escrito em pt-BR, como o `BACKLOG.md`.
- Contratos externos continuam strings e não seguem a regra de identificador: os campos de
  `enforced.yaml`, os rótulos do `BACKLOG.md` e as chaves de config.

## Dívidas conhecidas

| dívida | motivo | direção da correção |
|---|---|---|
| as pastas `~/.config/ai-workspace` e `~/.local/share/ai-workspace` e os marcadores `>>> ai-workspace harness >>>` mantêm o nome antigo | renomear mexe na cópia instalada que o `~/.claude/CLAUDE.md` da pessoa aponta; decisão dela | decidir o nome novo, migrar em `src/paths.py` e atualizar o `CLAUDE.md` global |
| `src/colors.py` existe para colorir a saída do instalador | sobra de estilo visual no núcleo | remover o módulo e a linha da camada quando o instalador não colorir mais |
| `src/lib.py` ainda gera settings e escolhe harness fora de `src/agents/` | a geração nasceu no núcleo antes do contrato `prepare` | o adaptador do harness passa a ser dono da geração; `lib` só pede a ele |
| `src/agents/*.launch` não tem chamador de produção desde que o `redemoinho` deixou de imprimir a linha do agente | o adaptador segue coberto por teste e útil ao `prepare` | remover `launch` ou devolver um subcomando quando houver consumidor |

## Manutenção

- Mudou camada, dono ou dívida, este arquivo muda no mesmo commit do código.
- A migração que fecha uma dívida tira a linha daqui e a linha da allowlist do teste no mesmo commit.
- `tests/test_architecture.py` reprova `ARCH.md` ausente, seção mínima faltando, módulo de `src/` não
  citado, import de camada de cima, chamada ao multiplexador externo, efeito de terminal e nome antigo
  nos documentos headless.
- O teste mantém as allowlists vazias: exceção nova exige edição explícita e justificativa aqui.
- Quando o freio não couber, a dívida é declarada aqui com motivo e vira item de `Segurança`.
