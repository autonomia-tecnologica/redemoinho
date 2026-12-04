# redemoinho-cli

`redemoinho` é a CLI única do ambiente: harness, hooks, doctor, backlog, tema, status line do Claude e
completion. Não existem `workspace`, `ai-workspace` nem scripts `redemoinho-*`. O despacho é uma
allowlist: o nome do subcomando nunca vira busca no `PATH`, glob ou descoberta de arquivos, e só
existe o que está escrito em `commands.json`. Contrato de camadas e donos de efeito: [`ARCH.md`](ARCH.md);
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
redemoinho backlog list|check|parallel
redemoinho theme [--dry-run] [--no-reload] [--firefox]
redemoinho claude-statusline       # status line do Claude Code (lê o JSON da sessão no stdin)
redemoinho completion bash|zsh|fish
redemoinho pending                 # tela das pendências que a sessão de IA deixou (--plain só imprime)
redemoinho atchi ...               # comando externo da allowlist
```

`harness update` também aponta `~/.local/bin/redemoinho` para este checkout e remove os comandos antigos
(`workspace`, `ai-workspace`, `herdr-workspace` e os `redemoinho-*` de tema, menu, modo e status line)
quando são links. Sem alias de compatibilidade.

O Herdr é usado direto; a CLI não o embrulha. O tema do Herdr (`brand/herdr/`) segue sendo gerado e
mesclado por `redemoinho theme`.

## Valores da casa

Para IP, nomes e outras variáveis que **não são segredo**, a CLI guarda tudo num arquivo só da instância,
`instance/values.yaml`; ninguém precisa editar arquivo à mão.

```sh
redemoinho set DNS_LL fe80::1 --export hosts/nas/etc/nas-dns-ll.env   # guarda e escreve o arquivo do deploy
redemoinho set DNS_LL fe80::2        # troca o valor; o arquivo exportado é refeito
redemoinho get DNS_LL                # mostra o valor
redemoinho vars list                 # lista todos
redemoinho unset DNS_LL              # apaga
```

Depois de mudar um valor que vai para uma máquina, rode o deploy (`redemoinho deploy nas --tags files`).

O formato do `instance/values.yaml`:

```yaml
exports:                                   # opcional: arquivos .env gerados a partir dos valores
  hosts/nas/etc/nas-dns-ll.env: [DNS_LL]   # caminho dentro da instância -> nomes que entram nele
values:
  DNS_LL: fe80::1
```

- O nome usa letras maiúsculas, números e `_`. O valor fica numa linha só.
- Cada arquivo exportado fica com linhas `NOME=valor`, o formato que o deploy e as units já leem.
- `--export` aceita só caminho dentro da instância e fica lembrado nas próximas vezes.
- Os arquivos são gravados de uma vez (sem ficar pela metade) e com acesso só do dono.
- Nomes que parecem senha, chave ou token (SENHA, TOKEN, KEY...) são recusados: senha a pessoa guarda por
  conta própria no cofre dela; a CLI não mexe nisso.

## Pendências

`redemoinho pending` abre, no terminal, as pendências que uma sessão de IA deixou em
`pending/pendencia-<slug>.json`, na raiz do checkout (formato em `docs/harness/regras/pendencias.md`). Os textos da CLI estão
em pt-BR, simples, para leigo (decisão do arquiteto: a tela é interface para a pessoa; a CLI em si
é em inglês, e o nome do comando e as flags (`pending`, `--plain`) seguem em inglês). Os textos
vêm de `i18n/pt-BR.json`.

- Lista das pendências abertas; Enter abre uma. Dentro dela, quatro abas: **Resumo** (resumo da
  conversa e se a pendência já pode fechar), **Feito** (o que a sessão já fez), **Decisões** e
  **Comandos**.
- Decisão de risco de segurança vem primeiro, com a consequência e a opção recomendada; a tela abre
  direto nas decisões quando há uma dessas sem resposta. Enter escolhe e grava a resposta.
- Comando aparece inteiro, com `ADMIN` em âmbar quando mexe no sistema. Enter pede confirmação;
  confirmado, a tela sai da frente, o comando roda no seu terminal (pode pedir senha) e o resultado
  volta como `✔`/`✘`. A saída rola ao vivo e o teclado chega ao comando (o que pergunta algo recebe
  a sua resposta); no fim, a tela pede Enter para voltar. Sem `ADMIN`, se a saída tiver mais linhas
  que a altura do terminal, ela abre de novo num pager (`$PAGER`, ou `less -R`), com cor; se couber,
  não abre. O código de saída é sempre o do comando, não o do pager. Comando `ADMIN` roda ao vivo,
  sem pager, por causa da senha. O log fica em `pending/pendencia.log`. Comando de perigo (ex.: apagar o
  original) abre antes um aviso vermelho com o comando inteiro e o alerta de irreversível, e só roda
  depois de você digitar `confirmar` (Enter sozinho não roda; Esc cancela). Comando que espera uma
  decisão fica travado até ela ter a resposta pedida.
- A tela se atualiza sozinha: uma vez por segundo ela vê se algo mudou na pasta `pending/` (comando
  rodado em outro terminal, pendência nova, resposta gravada) e relê o estado, sem você reiniciar. Se um
  comando falhar, ela volta para a lista, avisa qual foi (em vermelho) e a decisão que depende dele
  (`after`) continua travada, com `travada: <comando> falhou`, até o comando rodar de novo e dar ok.
- A pendência fica aberta até toda decisão ter resposta e todo comando ter dado certo; aí a tela diz
  para avisar "pronto" à sessão, que lê o log e as respostas e valida.
- Teclas: setas, Enter, Tab (ou ←/→) troca de aba, Esc volta, q volta ou sai.
- Cores só dos tokens da marca (`brand/tokens.json`); com `NO_COLOR` a tela fica sem cor e todo
  estado continua escrito. Sem terminal (pipe) ou com `--plain`, imprime texto simples e não roda nada.
- Segurança: as pendências moram em `pending/` (gitignorada, só sua: modo 0700, arquivos 0600),
  nunca no `/tmp`, que é público. A tela só lista e roda o que estiver direto dentro dela e recusa
  arquivo que não seja comum, que tenha symlink no caminho, que seja de outro dono ou que grupo ou
  outros possam alterar. Se a própria pasta estiver com modo diferente de 0700, for de outro dono ou
  for um symlink, a tela não abre nada e diz como corrigir (ex.: `chmod 700 pending`). Só no formato
  novo (script de formato antigo aparece com o aviso, sem rodar). O estado vem do próprio script
  com `--json`, que não executa nada; resposta e comando também passam pelo script. A sessão de IA nunca roda nada disso: quem roda é você, pela tela.
- A tela usa o Textual (`python-textual`, pacote oficial do Arch, em `deps/python.txt`). Sem ele,
  `redemoinho pending` diz como instalar e imprime o texto simples.

## Completion

```sh
redemoinho completion zsh  > ~/.local/share/zsh/site-functions/_redemoinho
redemoinho completion bash > ~/.local/share/bash-completion/completions/redemoinho
redemoinho completion fish > ~/.config/fish/completions/redemoinho.fish
```

O texto é gerado de `commands.json` (nomes, descrições e `subcommands`), a fonte única.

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
