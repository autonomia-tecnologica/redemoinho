# CLI `redemoinho`: arquitetura alvo (núcleo + extensões)

Desenho proposto por uma sessão de IA (modelo Opus) a pedido do arquiteto, que o aprovou (decisão no
`ARCH.md` da raiz), para a CLI crescer sem virar uma
pasta de arquivos soltos e sem carregar dentro dela os comandos que gerenciam o ambiente. O estado
atual está no [`architecture.md`](../../architecture.md); este documento é o alvo, e a ordem da migração está nos itens
no backlog. Quando uma fatia fecha, o `docs/architecture.md` passa a descrever o novo estado.

## Ideia em uma frase

Um **núcleo pequeno** (harness, hooks, doctor, backlog, completion, statusline) dentro do
pacote Python `redemoinho_cli/`, e o resto como **extensões** que moram fora do pacote
(`tools/<assunto>/` ou `extras/<assunto>/`) e falam com o núcleo só por uma API pública e versionada.

## Árvore alvo

```
tools/desktop/redemoinho-cli/
  redemoinho              # ~20 linhas: põe a pasta da CLI no sys.path e chama redemoinho_cli.app.main
  commands.json           # schema 2: comandos do núcleo + "extensions": [caminhos]
  i18n/  config/  security/   # sem mudança (security/ é instalado à parte)
  redemoinho_cli/
    base/      paths, yaml_min, i18n, colors, fsutil, gitinfo, log     # só stdlib
    core/      config/ (store, profiles, settings, merge, legacy), agents/
    ui/        prompt, output, palette
    features/  harness/, backlog/ (spec, journal, runner, trust, model, pager, command, tui/),
               doctor/, backlog/, statusline/
    ext/       api, manifest, loader, testing
    app/       allowlist, registry, builtins, help, completion, main
  src/         # só aliases durante a migração; some na última fatia
  tests/
```

## Direção de dependência (só import no nível do módulo)

| pasta | importa | não importa |
|---|---|---|
| `base/` | stdlib | nada do pacote; `paths.py` e `yaml_min.py` são copiados para a instalação, ao lado do gate |
| `core/` | `base` | ui, features, ext, app; não faz prompt nem lê argv |
| `ui/` | `base` | core, features; Textual só dentro de função ou em `features/backlog/tui/` |
| `features/<x>/` | `base`, `core`, `ui` | `features/<y>`, ext, app |
| `ext/` | `base`, `core`, `ui` | features, app |
| `app/` | tudo | é o único lugar que conhece todas as features |
| extensão | `redemoinho_cli.ext.api` e o pacote dela | qualquer outro `redemoinho_cli.*` |

## Extensões

- **Declaração:** `redemoinho-extension.json` na pasta da extensão (`schema`, `id`, `api`, `commands`
  com `entry: "modulo:funcao"`, `capabilities`). Dois tipos: `python` (padrão, mesmo processo) e `exec`
  (executável da própria árvore, como o `atchi` hoje).
- **Descoberta:** o `commands.json` lista os caminhos (`"extensions": ["tools/desktop/redemoinho-cli/3d", ...]`), com as
  mesmas regras de hoje (relativo à raiz, nada escapa dela, sem glob e sem busca no `PATH`). Pasta
  ausente (extras não clonado) é pulada sem erro. Nome repetido, ou igual ao de um comando do núcleo,
  derruba só a extensão.
- **Contrato:** `def main(ctx, argv) -> int`. O `ctx` oferece `paths` (repo, instância, estado próprio em
  `$WS_STATE/ext/<id>/`), `config` (só leitura da seção `extensions.<id>`), `t` (i18n da própria
  extensão), `out` (say, warn, error, confirm) e `log`. A extensão nunca escreve no `config.yaml`, no
  manifesto da instalação nem na cópia instalada do harness. `api` é um inteiro verificado ao carregar.
- **Isolamento:** um processo por comando; erro de manifesto, de import ou exceção vira mensagem e
  código 70, com traceback só em `REDEMOINHO_DEBUG=1`. O help e o completion só leem JSON, nunca
  importam código de extensão. Python no mesmo processo não é sandbox: a confiança vem da allowlist,
  das permissões dos arquivos e dos freios.
- **Capacidades** (`opens-browser`, `loopback-server`) só valem para extensão em allowlist (hoje só o
  `model3d`); o pacote do núcleo não abre socket, sem exceção.

## Núcleo × extensão

| núcleo | extensão |
|---|---|
| install, harness, hooks, doctor, completion, backlog, claude-statusline, list, help, version | `3d` → `tools/desktop/redemoinho-cli/3d`; `theme` → `tools/theme` (roda o gerador de `brand/` como processo); `deploy` → `tools/deploy`; `vars`/`set`/`get`/`unset` → `tools/values`; `secret` (339) → `tools/desktop/redemoinho-cli/secrets`; `sync` (356) → `tools/sync`; `data`/`backup` (357) → `tools/backup`; `atchi` (tipo `exec`); mídia → `extras/media` |

Exemplo, `redemoinho 3d`: `tools/desktop/redemoinho-cli/3d/redemoinho-extension.json` mais `redemoinho_ext/{command,server}.py`;
o servidor só em `127.0.0.1` vira capacidade declarada da extensão; as chaves `view3d.*` do i18n e o
`test_view3d_cmd.py` vão para `tools/desktop/redemoinho-cli/3d/`.

## Fatias (ordem e paralelismo)

0. Freios primeiro: o teste de arquitetura da CLI lê as camadas por pasta do pacote.
1. Pacote e `base/`; cada `src/x.py` vira alias (`sys.modules`) do módulo novo, então os testes antigos seguem valendo.
2. `app/`: o dispatcher fica fino e os comandos internos são importados só quando rodam.
3. Sessões em `features/backlog/` (a fatia que libera 360 a 362).
4. `core/`: `lib.py` e `agents/`.
5. Harness: `installer.py` (1598 linhas) quebrado em módulos coesos (risco alto: instalação real; validar com `--dry-run`); o `config_cmd.py` já foi quebrado, com o merge do texto em `config_merge.py` e as etapas em `config_cmd.py`.
6. Backlog, statusline e completion para features e app.
7. `ext/`: API, manifesto, loader, `commands.json` schema 2 e uma extensão de fixture nos testes.
8. Piloto: `3d`.
9. `theme`, `deploy`, `values`, `atchi`: uma fatia por extensão.
10. Fim dos aliases: `src/` deixa de existir e um freio garante isso.

Sequenciais: 0, 1, 2. Depois da 2, em paralelo: 3, 4, 6 e 7 (caminhos disjuntos). A 5 espera a 4; a 8 espera a 7;
as da 9 rodam entre si em paralelo; a 10 é a última.

## O que não fazer

Entry points, `pip install`, `pyproject` instalável ou venv para a CLI; descobrir extensão por glob;
RPC ou barramento de eventos entre processos; container de injeção de dependência, ABC por comando ou
framework próprio de argparse; semver na API; levar `security/gate.py` para dentro do pacote; renomear
as chaves de i18n junto (isso é o item 358); migrar tudo de uma vez.

## Riscos

Dividir um arquivo quebra `mock.patch.object` dos testes: o teste migra junto, sem alias para arquivo
dividido. O gate instalado e `POLICY_SOURCES` dependem de `paths.py` e `yaml_min.py` planos. Testes que
rodam subprocesso com `sys.path.insert(0, 'src')` dependem dos aliases até a fatia 10. Uma mudança na
API de extensão quebra o repo de extras em silêncio, por isso o número `api`.
