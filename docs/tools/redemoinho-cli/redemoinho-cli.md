# redemoinho-cli

completion. Não existem `workspace`, `forced-harness` nem scripts `redemoinho-*`. O despacho é uma
allowlist: o nome do subcomando nunca vira busca no `PATH`, glob ou descoberta de arquivos, e só
existe o que está escrito em `commands.json`. Contrato descritivo: [`architecture.md`](../../architecture.md); decisões canônicas no JSONL;
política de segurança: [`SECURITY.md`](../../../SECURITY.md).

## Uso

```sh
redemoinho                         # ajuda + comandos permitidos
redemoinho --version | -V          # versão do checkout (git describe; "dev" fora do git)
redemoinho list                    # nomes + descrições
redemoinho harness install         # assistente de instalação: link da CLI, completion, config, política e hooks
redemoinho harness remove          # desfaz a instalação pelo manifesto
redemoinho harness update          # leva config, política, mecanismo (gate), settings e hooks do repo à cópia instalada
redemoinho harness update --dry-run   # só mostra o que mudaria
redemoinho harness config          # mostra a config efetiva
redemoinho hooks install           # registra os hooks do gate em ~/.claude/settings.json
redemoinho doctor [--warn]         # confere a cópia instalada contra o repo
redemoinho backlog [list|check|show|add|set|take|release|done|spaces|dir|discard]
redemoinho decisions review [--plain] [--all|--pending|--approved|--rejected] [--topic T] [--file F]
redemoinho decisions context [DOMÍNIO ...]   # o estado vigente para agente, sem as reprovadas
redemoinho decisions check|summary|report|open   # valida o estado JSONL e imprime o relatório
redemoinho decisions topic T       # o que está vigente sobre um assunto
redemoinho decisions import [--src DIR] [--dest DIR] [--only LISTA]   # normaliza a extração
redemoinho theme [--dry-run] [--no-reload] [--firefox]
redemoinho completion install      # grava o shim de zsh e bash
redemoinho completion bash|zsh|fish
redemoinho vm ...                  # máquinas virtuais Redemoinho
redemoinho emulation build|run ... # VM vitrine do desktop para Windows/macOS
redemoinho 3d <arquivo.glb>        # visualizador local do GLB (export.py/check.py são bibliotecas)
redemoinho web-helper --url URL    # Chromium headless isolado (--dump-dom, --screenshot)
redemoinho waydroid-helper ...     # APKs da suíte no Waydroid
redemoinho pii-scan ...            # dado pessoal em árvore e histórico
redemoinho secrets request|import|generate ...  # grava o cofre cifrado
redemoinho publish [--dry-run] [--title T] [--body-file F]   # envia a branch do repo atual e abre o PR
redemoinho publish --checks [--timeout S]   # espera os checks do PR
redemoinho atchi ...               # comando externo da allowlist
```

`harness update` também aponta `~/.local/bin/redemoinho` para este checkout e remove os comandos antigos
(`workspace`, `forced-harness`, `herdr-workspace` e os `redemoinho-*` de tema, menu, modo e
status line) quando são links. Sem alias de compatibilidade.

mesclado por `redemoinho theme`.

## Valores da casa

Para IP, nomes e outras variáveis que **não são segredo**, a CLI guarda tudo num arquivo só da instância,
`instance/redemoinho.yaml`; ninguém precisa editar arquivo à mão.

```sh
redemoinho set DNS_LL fe80::1        # guarda o valor
redemoinho set DNS_LL fe80::2        # troca o valor
redemoinho set DOMAIN exemplo.test --export algum/site.env   # opcional: também escreve um .env da instância
redemoinho get DNS_LL                # mostra o valor
redemoinho vars list                 # lista todos
redemoinho unset DNS_LL              # apaga
```

Depois de mudar um valor que vai para uma máquina, rode o deploy (`redemoinho deploy nas --tags files`).

O formato do `instance/redemoinho.yaml`:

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

## Publicar

PR novo segue a regra do commit: a descrição (`--body-file`) termina com a linha `AI Generated` e nem
ela nem o título levam coautoria ou rastro de ferramenta; fora disso o publish recusa antes do push.

`redemoinho publish` age no repo git da pasta atual e existe para a sessão de IA usar a credencial da
pessoa sem recebê-la (arch-053, sec-200). Envia a branch atual ao `origin`; no GitHub abre o PR contra a
principal (ou mostra o que já existe). Não faz commit: mudanças pendentes viram aviso com a lista.
Com `--main`, envia a branch principal, sem PR, a qualquer remoto permitido, público ou privado; sem a flag, a
principal é recusada.

- Recusa: branch principal sem `--main` (a que o remoto informa, além de `main` e `master`), remoto que não
  informa a principal, remoto vazio (as duas últimas só quando a flag não é passada), push forçado, tags, apagar branch, merge, refspec, HEAD destacado, branch com
  `-` inicial ou `:`, caminho local e protocolo que não seja HTTPS ou SSH.
- Não usa a config do repo nem a global do git: a rede roda num repo temporário que só toma emprestados os
  objetos. Hooks, helpers, `insteadOf`, `pushurl`, `sshCommand`, `fsmonitor` e filtros não rodam. Por
  isso objetos do Git LFS (enviados por hook) não sobem.
- Antes do envio o gitleaks varre os commits que o remoto ainda não tem, as mensagens, o título e o corpo,
  ignorando `.gitleaks.toml`, `.gitleaksignore` e `gitleaks:allow` do repo publicado.
- O corpo do PR só é lido de arquivo dentro do repo ou de `/tmp`.
- Cada tentativa vai para `~/.local/state/redemoinho/publish.log`, sem segredo; sem log não há envio.
- `--checks` sai 0 se todos passam, 1 se algum falha e 3 se não dá para concluir (nenhum check ou tempo).

Credencial do GitHub, por dono do remoto: `github_<dono em minúsculas>_token` no cofre
(`redemoinho secrets request github_<dono>_token`). Token fine-grained: Contents e Pull requests em
leitura e escrita; Actions e Commit statuses em leitura para o `--checks`. SSH usa a chave da pessoa.

O que a instância declara fica em `instance/publish.yaml`, no checkout do redemoinho (nunca no repo
publicado). Todas as chaves são listas e opcionais:

```yaml
hosts:                        # servidores além do github.com para onde o publish envia
  - nas
personal_credential_owners:   # donos no GitHub para os quais, sem token no cofre, vale o login do gh
  - owner-name
```

### Binário instalado

Fora do sandbox, o que roda não pode ser arquivo que a sessão edita (sec-201). A sessão usa
`/usr/local/bin/redemoinho-publish`, com as mesmas opções de `redemoinho publish`, que segue valendo para a
pessoa direto do checkout.

- **Release:** a pessoa cria a tag `publish-vN` num commit da `main`;
  `.github/workflows/publish-release.yml` monta o binário (PyInstaller fixado por hash), atesta a origem e
  publica com o SHA256. Tag fora da `main` falha.
- **Instalação:** o [`README.md`](../../../README.md) traz o comando. A lista de repos é a cópia `root` em
  `/usr/local/lib/redemoinho/publish/instance/publish.yaml`; o cofre continua no checkout, cifrado, por atalho.
- **Extração:** o binário se extrai em `/var/lib/redemoinho/run` a cada execução, nunca em `/tmp`.
- **Atualização:** nada se atualiza sozinho. Mudou o código, crie outra tag; mudou a lista, instale de novo.

A garantia vale enquanto só a pessoa fizer merge na `main` e nenhuma outra exceção de sandbox rodar
arquivo que a sessão edita.

## Backlog e sessões

`redemoinho backlog` é a tela que a pessoa deixa aberta o tempo todo: as tarefas (`backlog/backlog.jsonl`) e as
sessões (sessões que uma sessão de IA deixou) de cada repo próprio. Existe porque coisa importante
se perde no texto longo da IA (`MANIFESTO.md`, item 7): pedido vai em texto aberto; decisão, comando
e diff para avaliar chegam aqui, numa fila. A CLI é em inglês (comando e flags); a tela é interface para a pessoa e fala pt-BR, com os
textos de `i18n/pt-BR.json`. O formato é validado por `redemoinho backlog --check`; a regra canônica
está em `decisions/data/`, e o detalhe histórico em `docs/harness/rules/`.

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
- Na sessão: o Resumo diz primeiro o que precisa de você, com a conta e a ordem, e depois o que foi feito.
  A Fila tem uma linha por item, em grupos (precisa de você, esperando, já respondido), e o item escolhido
  inteiro ao lado ou embaixo: a pergunta, o que foi feito, como ver, por que sua opinião importa, a
  resposta recomendada e as opções; fundamento, comando inteiro e caminhos ficam em "Detalhes", no fim.
  PgDn e PgUp rolam esse texto. Enter responde a decisão.
  Num comando (com aviso quando é de administrador), Enter pede confirmação e roda no
  seu terminal, com a saída ao vivo e o teclado chegando ao comando; saída maior que a tela abre no
  pager (`$PAGER` ou `less -R`), salvo `ADMIN`. Comando de perigo abre um aviso vermelho e só roda
  depois de você digitar `confirmar`. `d` numa revisão mostra o diff inteiro em uma tela
  contínua, separado por arquivo (git só de leitura); `n` e `p` pulam de arquivo.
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
  escrito. Teclas: setas, PgUp, PgDn, Enter, Tab, Esc, `d`, `x`, `?` e `q`.
- Segurança: toda pasta de sessões é sua, modo 0700, sem symlink; os arquivos são comuns, seus,
  0600 e sem escrita de grupo ou outros; o resto é recusado com o comando para corrigir. Nunca `/tmp`.
  A sessão é só dado JSON: a sessão de IA nunca roda nada dela, quem roda é você, pela tela.
- A tela usa o Textual (`python-textual`, em `deps/arch/core.txt`). Sem ele, o comando diz como instalar e
  imprime o texto simples.

## Revisão das decisões

`redemoinho decisions review` abre a revisão das decisões canônicas de `decisions/data/*.jsonl`
na mesma tela e com as mesmas teclas do backlog: arquivos, decisões e o detalhe de cada decisão;
`a` aprova, `r` reprova com nota e `f` troca o filtro (pendentes, aprovadas, reprovadas, todas).
A revisão é uma linha em `instance/decisions/reviews.jsonl`, com `decision`, `verdict`, `note` e
`fingerprint`; o JSONL canônico não é editado. Reprovar exige nota; aprovar não. Se a decisão mudar
depois da revisão, o `fingerprint` antigo faz a tela mostrá-la como alterada (laranja) e pedir de novo.
`--plain` imprime o mesmo estado, e `--topic`/`--file` limitam a revisão.

## Cores e banner

A CLI tem um esquema de cor só, em `redemoinho_cli/base/colors.py`. O código
pede um estilo pelo uso, nunca pela cor, e o `Theme` decide como ele aparece:

| Estilo | Uso | Escuro | Claro |
|---|---|---|---|
| `brand`, `heading` | nome do produto e títulos de seção | glow `#8fd0f0` | blue `#1d5f8a` e `#164b6e` |
| `text` | texto que precisa se destacar | moon `#e6f3fa` | navy `#10304b` |
| `command`, `link` | o que a pessoa digita, URLs e caminhos | glow-400 `#5fb6e0` | blue `#164b6e` e `#1d5f8a` |
| `muted` | descrição, dica, horário | steel-soft `#93b3c7` | steel `#45677e` |
| `ok`, `warn`, `error` | estado, com o significado universal | verde, laranja, vermelho | idem, mais escuros |

- Toda cor tem contraste mínimo de 4,5:1 no fundo do tema; o teste calcula, não confia no olho.
- As cores de marca vêm de `brand/tokens.json`; o teste reprova hex que não esteja lá. Os estados
  ficam fora da marca de propósito: vermelho erro, laranja aviso e verde ok não mudam.
- Tema escuro é o padrão. `REDEMOINHO_THEME=light` ou um `COLORFGBG` claro escolhem o claro.
- Sem cor quando há `NO_COLOR`, `TERM=dumb` ou a saída não é terminal (`FORCE_COLOR` força).
  `COLORTERM=truecolor` usa 24 bits; sem ele, aproxima para 256 cores.

O banner (`redemoinho_cli/app/banner.py`) é só a espiral da marca em braille (`app/logo.txt`, desenhada a
partir de `brand/redemoinho.svg`), com o lema e a revisão do checkout centralizados embaixo; não tem o
nome ao lado, para caber em tela estreita (40 colunas). Aparece apenas antes de uma ajuda (`redemoinho`,
`--help`, `-h` e a ajuda de uma extensão, como `redemoinho teach --help`), e só quando a saída é um
terminal com UTF-8. O único ponto que decide isso é `banner.show_in_help`; comando nenhum desenha o
banner. A espiral vai do azul da borda ao luar do miolo e, na ajuda, fica parada. O `redemoinho logo`
é a exceção: alterna 5 s da faixa de luz com um redemoinho em 3D, até `q` ou `Ctrl+C`. Em pipe ou arquivo a ajuda sai
em texto puro.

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

## Layout das pastas

A árvore da CLI segue o comando que a pessoa roda:

- `redemoinho <nome>` de um comando do núcleo → `tools/desktop/redemoinho-cli/<nome>/`: script e assets
  daquele comando ficam dentro da pasta dele (`vm/`, `emulation/`, `web-helper/`, `waydroid-helper/`,
  `pii-scan/`, `secrets/`); os testes moram no espelho `tests/tools/desktop/redemoinho-cli/<nome>/`.
- Comando de ambiente pode ser uma **extensão**: mora fora do pacote
  (`tools/desktop/redemoinho-cli/<nome>/` ou `extras/<assunto>/`), é declarado em `extensions` no
  `commands.json` e tem o próprio manifesto, i18n e servidor (se declarado). São extensões `teach/`,
  `deploy/`, `vars/` (com `set`, `get` e `unset`), `theme/`, `atchi/` (tipo `exec`, que roda
  `tools/desktop/atchi`) e `3d` (`3d/`).
- Sinônimo não ganha pasta própria: no núcleo, o campo `folder` do `commands.json` aponta para a
  pasta do dono; na extensão, o mesmo manifesto declara os vários nomes (`vars/`).
- `list`, `help` e `version` são meta do dispatcher e não contam como subcomando.
- `redemoinho_cli/` guarda o dispatcher, com `base/` (stdlib, caminhos, nomes e i18n), `app/`
  (allowlist, builtins, completion e `main.py`) e `ext/` (API, manifesto, loader e `FakeContext`).
  `core/`, `ui/` e `features/` guardam o código dos comandos internos; a pasta homônima é o destino.

O freio é `tests/tools/desktop/redemoinho-cli/test_architecture.py::CommandFolderTest`: ele lê o
`commands.json` e exige a pasta de cada comando, ignorando só os meta.

## Allowlist

`commands.json` tem `schema: 2` e um objeto `commands`. Cada nome precisa casar
`^[a-z0-9][a-z0-9-]*$` e cada entrada declara:

| campo | obrigatório | regra |
|---|---|---|
| `description` | sim | texto mostrado em `list`, na ajuda e no completion |
| `builtin` | não | `true` para comando interno (código de `redemoinho_cli/`, sem `path`) |
| `subcommands` | não | mapa nome para descrição dos subcomandos, usado pelo completion |
| `folder` | não | pasta homônima do dono quando o comando é sinônimo |
| `path` | sim, se não for `builtin` | caminho relativo à raiz do repo; arquivo existente e executável |
| `fallback` | não | lista argv (ex.: `["python3", "-m", "atchi"]`), usada só quando `path` não existe |
| `cwd` | não | diretório relativo à raiz, validado; o dispatcher faz `chdir` antes do exec |

O schema 1 continua aceito para uma allowlist sem `extensions`; com `extensions` a única forma é o
schema 2. Nomes reservados: `list` (e as opções `--help`, `-h`, `--version`, `-V`). Não há prefixo nem
partial match: `har` não casa `harness`.

## Extensões

`extensions` é a lista de pastas relativas à raiz. Cada pasta tem um `redemoinho-extension.json`:

| campo | regra |
|---|---|
| `schema` | 1 |
| `id` | nome simples (o mesmo regex do comando) |
| `api` | inteiro em `SUPPORTED_API` do núcleo (hoje 1, 2 ou 3); quem usa o que entrou numa versão declara essa versão (3: `args`, `ctx.theme`, `ctx.out.ok/row/heading`) |
| `type` | `python` (padrão, mesmo processo) ou `exec` (executável da própria pasta) |
| `capabilities` | `loopback-server` e `opens-browser`, quando a extensão precisa delas |
| `commands` | mapa nome → `description`, `subcommands` e `entry` (`modulo:funcao`) ou `path`/`cwd` no tipo `exec` |
| `commands.<nome>.complete` | opcional: subcomando → subcomando que lista os candidatos do argumento (`{"start": "lessons"}`); o completion roda `redemoinho <nome> lessons` com a saída em pipe e lê uma linha `valor<TAB>descrição` por candidato |
| `commands.<nome>.own_help` | api 2, opcional: `true` faz a extensão escrever a própria ajuda (`vars`) |
| `commands.<nome>.notes` | opcional: linhas que a CLI mostra no fim da ajuda do comando (atalhos, dicas) |
| `commands.<nome>.args` | api 3, opcional: `{subcomando: {argumento: texto}}` (sem subcomandos, `{argumento: texto}`); a CLI desenha `<nome> <sub> --help`. `commands.json` aceita `complete`, `notes` e `args` para os comandos do núcleo |

O loader lê só JSON: a ajuda, o `list` e o completion listam a extensão sem importar o código dela.
A ajuda de uma extensão com subcomandos (`redemoinho <nome>`, `--help` ou `-h`) é desenhada pela CLI a
partir do manifesto, com o mesmo banner e as mesmas cores do `redemoinho --help`; sem `own_help`, a
extensão não guarda texto de ajuda próprio. O completion também é só da CLI: a extensão declara em `complete` de onde vêm
os candidatos e não carrega código de shell. O shim instalado confere o `commands.json` e cada
manifesto, e regenera o cache quando um deles muda.
Pasta ausente (extras não clonado) é pulada sem erro; manifesto inválido vira aviso no `list` e a
extensão é ignorada; nome repetido ou igual a um comando do núcleo derruba só a extensão. Um erro de
import ou de execução devolve código `70` e não derruba a ajuda.

A extensão recebe `ctx` com `paths` (repo, instância e estado próprio em `$WS_STATE/ext/<id>/`),
`config` (somente leitura da seção `extensions.<id>`), `t` (i18n da própria pasta), `out` (say, warn,
error, confirm) e `log`. O contrato é `def main(ctx, argv) -> int`. A api 2 acrescenta `out.err`,
`api.checkout_root`, `api.config_section`, `api.house_values` (o dono de `instance/redemoinho.yaml`,
em `redemoinho_cli/core/values.py`) e o YAML mínimo (`api.yaml_loads`, `api.yaml_dumps`). A primeira extensão é `3d` em
`tools/desktop/redemoinho-cli/3d/`: `view3d.command:main`, com o servidor de `127.0.0.1` declarado como capacidade
`loopback-server`.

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

1. Comando do núcleo: edite `commands.json` e acrescente a entrada com `description` e, para comando
   interno, `builtin: true` (mais `subcommands`); para externo, `path` e, se precisar, `fallback`/`cwd`.
   Registre o handler em `COMMANDS` de `redemoinho_cli/app/builtins.py` e escreva o texto ao usuário em
   `i18n/pt-BR.json`.
2. Extensão: crie a pasta (`tools/desktop/redemoinho-cli/<nome>/` ou `extras/<assunto>/`) com o
   `redemoinho-extension.json`, o pacote Python (ou o executável) e o i18n próprio; acrescente o
   caminho em `extensions` no `commands.json`. A suíte vai para o espelho em `tests/`.
3. Crie `tools/desktop/redemoinho-cli/<nome>/` com scripts, testes e assets do comando do núcleo;
   sinônimo declara a pasta do dono no campo `folder`.
4. Abra a mudança para revisão. O `commands.json` é o único lugar que define nomes; não existe
   descoberta automática.

## Instalar

```sh
python3 ~/Repos/redemoinho/tools/desktop/redemoinho-cli/redemoinho harness update
```

Cria o link `~/.local/bin/redemoinho` e leva o harness à cópia instalada; `~/.local/bin` precisa estar
no `PATH`. Primeira instalação numa máquina nova: `python3 tools/desktop/redemoinho-cli/redemoinho harness install`.

## Dívidas conhecidas

A regra de uma pasta por comando vale desde já, mas a migração dos comandos antigos está em
andamento. O teste fixa a lista abaixo, com motivo, e ela só encolhe: pasta que já existe não pode
continuar declarada como dívida.

| pasta pendente | motivo |
|---|---|
| `backlog/` | o código está em `redemoinho_cli/features/backlog/`; falta a pasta homônima |
| `completion/` | o código está em `redemoinho_cli/app/completion.py`; falta a pasta homônima |
| `decisions/` | o código está em `redemoinho_cli/features/decisions/`; falta a pasta homônima |
| `doctor/` | o código está em `redemoinho_cli/features/doctor/` e `core/harness/drift.py`; falta a pasta homônima |
| `harness/` | o código está em `redemoinho_cli/features/harness/`; falta a pasta homônima |
| `hooks/` | o registro está em `redemoinho_cli/features/harness/hooks.py`; falta a pasta homônima |
| `install/` | o link está em `redemoinho_cli/features/harness/links.py`; falta a pasta homônima |

`vm/`, `emulation/`, `web-helper/`, `waydroid-helper/`, `pii-scan/` e `secrets/` já saíram
da dívida, assim como `atchi/`, `deploy/`, `theme/` e `vars/`. `3d` saiu da CLI: virou a extensão `tools/desktop/redemoinho-cli/3d/`.

## Testes

```sh
make test-tools/desktop/redemoinho-cli
make test-tools/desktop/redemoinho-cli/vm
make test-tools/desktop/redemoinho-cli/emulation
python3 -m py_compile tools/desktop/redemoinho-cli/redemoinho
```
