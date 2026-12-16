# Padrões de desenvolvimento

Este é o padrão do repositório inteiro, não de uma pasta. A escolha de linguagem por contexto é decisão
do arquiteto e está em [`decisions/data/*.jsonl`](../decisions/readme.md): Python para scripts gerais e
backend web; frontend em HTML, CSS e JavaScript puro, de preferência; Rust para código de desempenho;
Kotlin para Android; bash permitido, mas desencorajado. Dependência é permitida em qualquer contexto,
com a aprovação do dono e a finalidade declarada em `deps/` (ver [`deps.md`](deps.md)). Vale para código novo e para o que for
tocado; o legado que ainda não passa entra em `## Dívidas conhecidas` do [`ARCH.md`](architecture.md) e
sai no retrofit, não numa reforma única.

## Como rodar

```sh
make lint   # ruff nos .py, shellcheck nos .sh e mypy nos alvos já tipados
make test   # todas as suítes (ou make test-<pasta>)
make check  # secrets + test
```

`make lint` é tolerante à máquina, não ao código: ferramenta ausente imprime `skip <ferramenta>` e
não falha; ferramenta presente que reprova derruba o alvo. Ele olha os arquivos versionados e os
novos não ignorados (`git ls-files -co --exclude-standard`). A CI instala as três de
[`deps/arch/dev.txt`](../deps/arch/dev.txt): o job `lint` roda `make lint` e a matriz de testes só começa
depois (`needs: lint`), um `make test-<pasta>` por suíte.

## Tabela por linguagem

| linguagem | padrão | formatação | teste | freio |
|---|---|---|---|---|
| Python | linguagem padrão de script geral e de backend web; PEP 8, biblioteca padrão antes de dependência (dependência só aprovada e declarada em `deps/`); type hint onde ajuda, não em tudo | 4 espaços, 100 colunas, UTF-8 e LF | `unittest` ou `pytest` em `tests/<pasta>` na raiz, na suíte da pasta | `ruff.toml` (`E4`, `E7`, `E9`, `F`, `W`); `mypy` nos alvos de `MYPY_TARGETS` |
| Shell | desencorajado (não proibido): o que tem lógica vai para Python; bash com `set -euo pipefail`; POSIX `sh` só com o motivo no cabeçalho do script | 2 espaços, 100 colunas | teste na suíte da pasta quando há lógica; script de cola não ganha teste artificial | `.shellcheckrc` (`shell=bash`, severidade `warning`) |
| Java (legado) | só `apps/redemoinho`; código novo não nasce em Java | 4 espaços, 100 colunas | `tests/apps/shared/` | dívida de migração para Kotlin; fora do `make lint` |
| JavaScript | frontend em HTML, CSS e JS puro, de preferência; ES2022, `"use strict"`, sem framework nem bundler (exceção só como dependência aprovada); front estático quando basta | 2 espaços, 100 colunas | teste na suíte da pasta quando houver lógica | sem linter no `make lint` hoje; se crescer, entra com o motivo no item |
| Lua | Lua 5.4; configuração de micro/nvim, script pequeno com uma responsabilidade | 4 espaços, 100 colunas | teste quando houver comportamento; config pura não | sem linter no `make lint` hoje |
| Kotlin | padrão de todo Android novo; sem Gradle e sem AndroidX; Flutter só se um app iOS começar, e por decisão do arquiteto | 4 espaços, 100 colunas | `tests/apps/shared/`, build com `kotlinc` + `d8` | `kotlinc` em `deps/arch/android.txt` |
| Rust | linguagem do código de desempenho (decisão no `ARCH.md`); o primeiro uso cumpre os passos de adoção abaixo | `rustfmt`, 4 espaços, 100 colunas | `cargo test` na suíte da pasta | motivo no item e no `ARCH.md`; `clippy` entra no `make lint` junto |
| Markdown | GitHub Flavored Markdown, original em pt-BR; tom técnico, transparente, direto e orientador (item 8 do `MANIFESTO.md`), sem slogan; uma ideia por parágrafo | 100 colunas (guia), 2 espaços, sem quebra dura desnecessária | link e exemplo conferidos no item ou na suíte quando automatizável | `.editorconfig`; sem lint de Markdown no `make lint` hoje |
| Config (JSON, YAML, TOML, INI, XML) | chave minúscula, comentário só quando o motivo não é óbvio; sem segredo | 2 espaços (XML: 4), UTF-8 e LF, newline no fim | teste da pasta quando o comportamento depende do arquivo | `.editorconfig`; parser no teste quando há lógica |

Arquivo de código é `.py`, `.sh`, `.bash`, `.js`, `.mjs`, `.lua`, `.kt`, `.kts`, `.java` ou `.rs`;
arquivo gerado (`dist/`, `brand/dist/`) não é fonte e não entra no lint.

## Adoção de linguagem nova

Linguagem nova só entra quando o item declara o motivo, o JSONL de arquitetura registra a decisão e a fatia
entrega, na mesma rodada. Rust já está decidido para código de desempenho; o primeiro código Rust
ainda cumpre os passos 2 a 6:

1. o motivo no item e a decisão vigente no JSONL de arquitetura;
2. o toolchain em `deps/arch/<assunto>.txt`, de pacote oficial do Arch (AUR só com motivo);
3. o formatador e o linter em `deps/arch/dev.txt`, com alvo no `make lint` e passo na CI;
4. a entrada no `.editorconfig` (indentação, largura e fim de linha);
5. a suíte de teste na pasta que cobre a unidade, ligada em `SUITES`/`SUITES_<pasta>` do `Makefile`
   e na matriz da CI;
6. a linha nesta tabela.

Sem os seis itens a linguagem não é adotada. Exceção existente não vira precedente: Java fica só até
; Gradle e AndroidX continuam fora do Android.

## Teste

- Código novo nasce com teste na suíte da pasta; correção de defeito nasce com o teste que reproduz
  o defeito.
- Teste roda headless: sem janela, som, notificação ou navegador visível.
- Documentação, configuração sem lógica e artefato gerado não ganham teste artificial; o que tem
  comportamento (parser, regra de negócio, renderização) tem.
- A validação local é `make lint` e a suíte da pasta (ou `make test`); a CI repete os dois.

## Dívida e exceções

- `ruff.toml`, `.shellcheckrc` e `MYPY_TARGETS` podem ter exceção de legado, sempre com o motivo ao
  lado. Cada exceção só encolhe: ao tocar o arquivo, ela sai.
- `E501` (linha de 100) ainda não está no `ruff.toml`: o legado tem milhares de linhas longas. A
  largura vale para código novo pelo `.editorconfig` e pela revisão, e entra no lint quando o
  retrofit fechar.
- `mypy` cobre só os módulos já tipados; a lista cresce no retrofit, não exige anotação em tudo.
- `tools/desktop/atchi` é projeto aninhado com `pyproject.toml` e gate de lint próprio; o `make lint` da
  raiz não o reconfigura.
