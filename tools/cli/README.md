# cli

`redemoinho` é o comando central da instância. Ele não descobre ferramentas: só despacha para os
nomes escritos, um por um, em `commands.json`. O arquivo é versionado e revisado; adicionar um
comando é uma mudança no repositório, não um efeito de `PATH`, glob ou busca de arquivos.

## Uso

```sh
redemoinho                    # ajuda + comandos permitidos
redemoinho --help | -h        # idem
redemoinho --version | -V     # versão do checkout (git describe; "dev" fora do git)
redemoinho list               # nomes + descrições
redemoinho <nome> [args...]   # executa o alvo, preservando o exit code
```

`redemoinho ai-workspace --help` e `ai-workspace --help` chamam a mesma implementação:
`tools/ai-workspace/bin/ai-workspace` é um symlink relativo para `workspace`, que continua
funcionando para compatibilidade. O mesmo vale para o `atchi`: o comando individual e o
despachado usam o binário do `.venv` ou o fallback declarado.

## Allowlist

`commands.json` tem `schema: 1` e um objeto `commands`. Cada nome precisa casar
`^[a-z][a-z0-9-]*$` e cada entrada declara:

| campo | obrigatório | regra |
|---|---|---|
| `description` | sim | texto mostrado em `list` e na ajuda |
| `path` | sim | caminho relativo à raiz do repo; arquivo existente e executável |
| `fallback` | não | lista argv (ex.: `["python3", "-m", "atchi"]`), usada só quando `path` não existe |
| `cwd` | não | diretório relativo à raiz, validado; o dispatcher faz `chdir` antes do exec |

Nomes reservados: `list` (e as opções `--help`, `-h`, `--version`, `-V`). Não há prefixo nem
partial match: `ai` não casa `ai-workspace`.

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

1. Edite `commands.json` e acrescente a entrada com `description`, `path` e, se precisar,
   `fallback`/`cwd`.
2. Garanta que `path` (ou o alvo do fallback) existe e é executável no checkout.
3. Abra a mudança para revisão. O `commands.json` é o único lugar que define nomes; não existe
   descoberta automática.

## Instalar uma vez

```sh
ln -sf ~/Codes/redemoinho/tools/cli/redemoinho ~/.local/bin/redemoinho
ln -sf ~/Codes/redemoinho/tools/ai-workspace/bin/ai-workspace ~/.local/bin/ai-workspace
```

`~/.local/bin` precisa estar no `PATH`. Depois disso, `redemoinho <nome>` e o comando individual
funcionam de qualquer diretório e apontam para o mesmo checkout.

## Testes

```sh
python3 -m unittest discover -s tools/cli/tests
python3 -m py_compile tools/cli/redemoinho
```
