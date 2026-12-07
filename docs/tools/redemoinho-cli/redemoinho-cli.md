# redemoinho-cli

`redemoinho` é a CLI única do ambiente: harness, hooks, doctor, backlog, decisões, tema, status line do Claude e
completion. Não existem `workspace`, `ai-workspace` nem scripts `redemoinho-*`. O despacho é uma
allowlist: o nome do subcomando nunca vira busca no `PATH`, glob ou descoberta de arquivos, e só
existe o que está escrito em `commands.json`. Contrato descritivo: [`architecture.md`](../../architecture.md); decisões canônicas no JSONL;
política de segurança: [`SECURITY.md`](SECURITY.md).

## Uso

```sh
redemoinho                         # ajuda + comandos permitidos
redemoinho --version | -V          # versão do checkout (git describe; "dev" fora do git)
redemoinho list                    # nomes + descrições
redemoinho harness install         # assistente de instalação: link da CLI, completion, config, harness e hooks
redemoinho harness remove          # desfaz a instalação pelo manifesto
redemoinho harness update          # leva config, harness, mecanismo (gate), settings e hooks do repo à cópia instalada
redemoinho harness update --dry-run   # só mostra o que mudaria
redemoinho harness config          # mostra a config efetiva
redemoinho hooks install           # registra os hooks do gate em ~/.claude/settings.json
redemoinho doctor [--warn]         # confere a cópia instalada contra o repo
redemoinho backlog [list|check|show|add|set|take|release|done|spaces|dir|discard]
redemoinho decisions review [--plain] [--all|--pending|--approved|--rejected] [--topic T] [--file F]
redemoinho theme [--dry-run] [--no-reload] [--firefox]
redemoinho claude-statusline       # status line do Claude Code (lê o JSON da sessão no stdin)
redemoinho completion install      # grava o shim de zsh e bash
redemoinho completion bash|zsh|fish
redemoinho vm ...                  # máquinas virtuais Redemoinho
redemoinho atchi ...               # comando externo da allowlist
```

`harness update` também aponta `~/.local/bin/redemoinho` para este checkout e remove os comandos antigos
(`workspace`, `ai-workspace`, `herdr-workspace` e os `redemoinho-*` de tema, menu, modo e
status line) quando são links. Sem alias de compatibilidade.

mesclado por `redemoinho theme`.

## Valores da casa

Para IP, nomes e outras variáveis que **não são segredo**, a CLI guarda tudo num arquivo só da instância,
`instance/redemoinho.conf`; ninguém precisa editar arquivo à mão.

```sh
redemoinho set DNS_LL fe80::1        # guarda o valor
redemoinho set DNS_LL fe80::2        # troca o valor
redemoinho set DOMAIN exemplo.test --export algum/site.env   # opcional: também escreve um .env da instância
redemoinho get DNS_LL                # mostra o valor
redemoinho vars list                 # lista todos
redemoinho unset DNS_LL              # apaga
```

Depois de mudar um valor que vai para uma máquina, rode o deploy (`redemoinho deploy nas --tags files`).

O formato do `instance/redemoinho.conf`:

```yaml
values:        # valores pessoais (NAS, stacks, impressora, ...)
  DNS_LL: fe80::1
env:           # valores que o apply-env lê como ${NOME}
  REDEMOINHO_LT_URL: https://languagetool.exemplo.test
exports:       # opcional: arquivos .env gerados a partir dos valores
  algum/site.env: [DNS_LL]
```

`redemoinho set`/`unset` só mexe em `values`/`exports`; as outras seções (`env`, comentários e futuras)
ficam como estão.

- O nome usa letras maiúsculas, números e `_`. O valor fica numa linha só.
- Cada arquivo exportado fica com linhas `NOME=valor`, o formato que o deploy e as units já leem.
- `--export` aceita só caminho dentro da instância e fica lembrado nas próximas vezes.
- Os arquivos são gravados de uma vez (sem ficar pela metade) e com acesso só do dono.
- Nomes que parecem senha, chave ou token (SENHA, TOKEN, KEY...) são recusados: senha a pessoa guarda por
  conta própria no cofre dela; a CLI não mexe nisso.

## Backlog e sessões

`redemoinho backlog` é a tela que a pessoa deixa aberta o tempo todo: as tarefas (`backlog/backlog.jsonl`) e as
sessões (sessões que uma sessão de IA deixou) de cada repo próprio. Existe porque coisa importante
se perde no texto longo da IA (`MANIFESTO.md`, item 7): pedido vai em texto aberto; decisão, comando
e diff para avaliar chegam aqui, numa fila. A CLI é em inglês (comando e flags); a tela é interface para a pessoa e fala pt-BR, com os
textos de `i18n/pt-BR.json`. Formato da sessão e do backlog: `docs/harness/rules/sessoes.md` e
`docs/harness/rules/backlog.md`.

```text
redemoinho backlog [--repo <nome>]           # a tela (sem terminal, o mesmo que --plain)
redemoinho backlog --plain                   # texto: sessões, sessões paradas e tarefas
redemoinho backlog --check <arquivo.json>    # valida uma sessão e mostra a ordem da fila
redemoinho backlog --wait [<sessão>] [--timeout SEG]
redemoinho backlog spaces [--all] | list | check | parallel | show N | dir
redemoinho backlog add "Título" Campo=valor ... [--refine] | set N Campo valor
redemoinho backlog take N | release N | done N   # --session <slug> ou REDEMOINHO_SESSION; --force
redemoinho backlog discard <sessão> | discard --stale [--stale-hours H]
```

- Três níveis, Enter desce e Esc sobe. **Repos**: o núcleo e cada repo próprio em
  `instance/repos/<nome>/`, com tarefas, sessões, decisões abertas, falhas e sessões paradas. **Menu do
  repo** (sempre o início dele, mesmo com uma sessão só): Sessões em cima (o que falta decidir e rodar,
  falhas e "sem atividade há X") e as tarefas em duas abas, Refinadas e Não refinadas (por prioridade
  e pilar, com tipo, tamanho, quem está com o item e o que o bloqueia); Tab troca de aba. **Sessão**
  (Resumo, Fila e Feito) ou
  **tarefa** (todos os campos). Com um repo só, ou com `--repo`, a tela começa no menu do repo.
- Sem `--repo`, vale o repo da pasta atual (ou o núcleo). A sessão de outro repo mora em
  `backlog/repos/<nome>/` do núcleo; `dir` diz onde e cria a pasta 0700. Repo de terceiro não entra.
- Na sessão: decisão de segurança vem primeiro, com consequência e opção recomendada; Enter responde.
  Comando aparece inteiro (`ADMIN` em âmbar quando mexe no sistema); Enter pede confirmação e roda no
  seu terminal, com a saída ao vivo e o teclado chegando ao comando; saída maior que a tela abre no
  pager (`$PAGER` ou `less -R`), salvo `ADMIN`. Comando de perigo abre um aviso vermelho e só roda
  depois de você digitar `confirmar`. `d` numa revisão mostra o diff (git só de leitura).
- `x` descarta a sessão escolhida (no menu ou dentro dela): o aviso vermelho lista o que sai (o JSON e
  as saídas guardadas) e pede `confirmar`; o log e as decisões ficam, e a sessão que esperava é
  avisada. Sessão sem atividade há mais de 72 h (`--stale-hours`) aparece como parada, com a sugestão
  de descartar; `discard --stale` lista as paradas e pede a mesma confirmação. Nada é apagado sozinho,
  e sem terminal o `discard` recusa.
- A tela se atualiza sozinha: uma vez por segundo vê se algo mudou na pasta de sessões ou no
  `backlog/backlog.jsonl` de cada repo e relê. Falha de comando aparece em vermelho e a sessão fica marcada no
  menu, sem tirar você da tela.
- O backlog só muda pelos subcomandos `add`, `set`, `take`, `release` e `done`: trava o arquivo,
  relê, grava de uma vez e anota em `backlog.log`; o id novo vem do `Próximo id`. Item reservado por
  outra sessão (`Sessão:`) é recusado sem `--force`.
- `--wait` sai com `0` tudo fechado, `10` decisão respondida, `20` tarefa falhou, `30` `--timeout`
  acabou, `40` sessão descartada pela pessoa, `2` uso errado, `1` arquivo ilegível.
- Cores só dos tokens da marca (`brand/tokens.json`); com `NO_COLOR` fica sem cor e todo estado segue
  escrito. Teclas: setas, Enter, Tab, Esc, `x`, `?` e `q`.
- Segurança: toda pasta de sessões é sua, modo 0700, sem symlink; os arquivos são comuns, seus,
  0600 e sem escrita de grupo ou outros; o resto é recusado com o comando para corrigir. Nunca `/tmp`.
  A sessão é só dado JSON: a sessão de IA nunca roda nada dela, quem roda é você, pela tela.
- A tela usa o Textual (`python-textual`, em `deps/python.txt`). Sem ele, o comando diz como instalar e
  imprime o texto simples.

## Revisão das decisões

`redemoinho decisions review` abre a revisão das decisões canônicas de `docs/decisions/data/*.jsonl`
na mesma tela e com as mesmas teclas do backlog: arquivos, decisões e o detalhe de cada decisão;
`a` aprova, `r` reprova com nota e `f` troca o filtro (pendentes, aprovadas, reprovadas, todas).
A revisão é uma linha em `docs/decisions/reviews.jsonl`, com `decision`, `verdict`, `note` e
`fingerprint`; o JSONL canônico não é editado. Reprovar exige nota; aprovar não. Se a decisão mudar
depois da revisão, o `fingerprint` antigo faz a tela mostrá-la como desatualizada e pedir de novo.
`--plain` imprime o mesmo estado, e `--topic`/`--file` limitam a revisão.

## Completion

`redemoinho completion install` grava, e `redemoinho harness install`/`harness update` mantém, um
shim em cada shell que lê a árvore de `commands.json` a cada uso, com cache em `~/.cache/redemoinho/`:

| shell | arquivo |
|---|---|
| zsh | `~/.local/share/zsh/site-functions/_redemoinho` |
| bash | `~/.local/share/bash-completion/completions/redemoinho` |

O shim não guarda comando nenhum: a árvore (nomes, descrições e `subcommands`) é a fonte única, lida
pelo próprio CLI; quando `commands.json` muda, o completion muda no próximo Tab. O `fpath` do zsh e o
`bash-completion` já apontam para essas pastas no dotfiles do repo.

`redemoinho completion bash|zsh|fish` imprime o script estático (para inspecionar ou para um shell
fora do dotfiles); `--body` imprime só a função gerada, que é o que o shim guarda em cache.

## Allowlist

`commands.json` tem `schema: 1` e um objeto `commands`. Cada nome precisa casar
`^[a-z][a-z0-9-]*$` e cada entrada declara:

| campo | obrigatório | regra |
|---|---|---|
| `description` | sim | texto mostrado em `list`, na ajuda e no completion |
| `builtin` | não | `true` para comando interno (código de `src/`, sem `path`) |
| `subcommands` | não | mapa nome para descrição dos subcomandos, usado pelo completion |
| `path` | sim, se não for `builtin` | caminho relativo à raiz do repo; arquivo existente e executável |
| `fallback` | não | lista argv (ex.: `["python3", "-m", "atchi"]`), usada só quando `path` não existe |
| `cwd` | não | diretório relativo à raiz, validado; o dispatcher faz `chdir` antes do exec |

Nomes reservados: `list` (e as opções `--help`, `-h`, `--version`, `-V`). Não há prefixo nem
partial match: `har` não casa `harness`.

## Segurança

- `<nome>` é comparado exatamente com a allowlist. Desconhecido → mensagem curta, lista dos nomes
  permitidos e exit `2`, sem tentar `PATH`, sem shell, sem glob e sem executar nada.
- Nomes com `/`, `\`, `.`, `..`, espaço ou fora do regex são rejeitados com exit `2`.
- `path` absoluto, com `..` ou que resolva (inclusive via symlink) para fora da raiz é recusado.
- `cwd` segue a mesma regra e precisa ser diretório.
- O dispatcher não usa `shell=True`, `eval`, `exec` de string, `shutil.which` para o nome do
  subcomando nem descoberta de arquivos. A execução é `os.execvpe` com argv explícito.
- `fallback` também é argv explícito; `PATH` só entra nele se o próprio fallback declarar um
  programa sem caminho (ex.: `python3`).

## Adicionar um comando

1. Edite `commands.json` e acrescente a entrada com `description` e, para comando interno, `builtin: true`
   (mais `subcommands`); para externo, `path` e, se precisar, `fallback`/`cwd`.
2. Comando interno: registre o handler em `COMMANDS` de `src/cli.py` e escreva o texto ao usuário em
   `i18n/pt-BR.json`.
3. Abra a mudança para revisão. O `commands.json` é o único lugar que define nomes; não existe
   descoberta automática.

## Instalar

```sh
python3 ~/Repos/redemoinho/tools/redemoinho-cli/redemoinho harness update
```

Cria o link `~/.local/bin/redemoinho` e leva o harness à cópia instalada; `~/.local/bin` precisa estar
no `PATH`. Primeira instalação numa máquina nova: `python3 tools/redemoinho-cli/redemoinho harness install`.

## Testes

```sh
make test-tools/redemoinho-cli
python3 -m py_compile tools/redemoinho-cli/redemoinho
```
