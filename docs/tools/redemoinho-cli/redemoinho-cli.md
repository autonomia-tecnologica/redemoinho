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
