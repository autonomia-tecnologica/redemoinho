# Premissas do projeto

Contrato de organização para toda fatia nova. Diz o que vale antes da primeira linha, onde cada
premissa mora e como ela se prova. Não substitui o [`ARCH.md`](../ARCH.md) (camadas, donos e
dívidas) nem o [`HARNESS.md`](../harness/HARNESS.md) (regra de sessão); não fixa valor de demanda.

A ordem é a da pessoa: **1. Segurança**, **2. Autonomia**, **3. Identidade visual**, **4. Automação**.
Em conflito, vale a de cima.

Convenção de caminho: relativo à raiz do repo que possui o arquivo. `brand/` e o `SECURITY.md` da
raiz são do Redemoinho; `tools/ai-workspace/` é o workspace. Nenhum caminho absoluto de máquina
entra neste documento.

## 1. Segurança

**O que vale**

- Segurança é premissa, não opcional; o padrão é o fechado. Menos seguro é escolha informada da
  pessoa, com o preço dito antes.
- Freio é código, não texto: gate, `deny`, teste que reprova. O `HARNESS.md` orienta a LLM e não
  conta como barreira.
- Menor privilégio; userland, sem escalada; segredo nunca em claro, nunca no chat, em argv ou em
  variável de ambiente.
- Comando administrativo é decisão da pessoa, fora da interface do agente.
- Na identidade, asset não executa código, o build não usa rede e todo logo de terceiro declara
  licença e origem.

**Onde mora**

- Workspace: `tools/ai-workspace/SECURITY.md` (modelo, garantias e riscos),
  `tools/ai-workspace/security/` (motor: `gate.py`, `settings.json`),
  `tools/ai-workspace/harness/forcado.yaml` (declaração do bloqueio) e
  `tools/ai-workspace/harness/HARNESS.md` (regra lida pela LLM).
- Redemoinho: `SECURITY.md` (modelo de ameaça da identidade) e `brand/tests/test_security.py`
  (freio da identidade).
- Detalhe: `tools/ai-workspace/harness/regras/segredos.md`, `permissions.md` e `isolamento.md`.

**Como se prova**

- `python3 -m unittest tests.test_architecture` e `python3 -m unittest discover tests`, no
  workspace; `make -C brand check`, na identidade.
- `gitleaks dir --redact .` antes do push; achado diz onde, nunca o valor.
- O teste do freio, não a promessa no README.

**O que exige de uma fatia nova**

- Freio no mesmo commit: teste ou regra determinística que reprova o efeito inseguro.
- Segredo fora do repo (`.env` em `~/.config`, `sops`); nenhum valor em código, teste, doc ou log.
- Se a fatia precisa de root, ela não é identidade nem workspace: para e devolve a decisão à pessoa.

## 2. Autonomia

**O que vale**

- Componente maduro antes de código próprio. O que a pessoa quer desenvolver é o produto; o resto
  é integração. Por padrão, procurar componente bom, mantido e FOSS, e não gerenciar código.
- Mais declarativo, menos código: tema, ícone, markdown, config e plugin antes de um módulo novo.
  Código é bem-vindo quando necessário — e sempre será; o que não se admite é código sem dono e
  sem motivo.
- A autonomia é da pessoa: ela escolhe o que fica na tela, o que vira componente e o que sai. A
  sessão não troca componente maduro por código próprio sem motivo dito.
- Cada dependência nova declara licença, manutenção, versão fixa e o que ela substitui de código
  nosso.
- Alvo de sistema: **Arch Linux base image** (compatível). Nada de dependência de Manjaro,
  EndeavourOS ou outro derivado; o que existir de derivado é compatibilidade. Cada projeto declara
  as dependências de sistema (pacotes Arch) num arquivo legível.

**Onde mora**

- As escolhas de componente: Herdr (sessão, panes, worktree, notificação), Claude Code e OpenCode
  (agente), Kvaesitso (launcher Android), Lawnicons (ícones), `sops` (segredo), `git` e o resto do
  userland.
- O que sobra de código próprio: `tools/ai-workspace/src/` (config, harness, perfis, settings) e o
  miolo que não existe pronto; `ARCH.md` diz o dono de cada efeito.
- O declarativo: `brand/tokens.json`, `brand/*.svg`, `config.yaml`, `herdr-plugin/*.toml`,
  `a lista de pendencias` e os markdowns de regra.
- O sistema: `deps/arch.txt` (dependências do `make test` e da CI), `brand/manifest.json` (distros),
  `brand/desktop/` e `dotfiles/pkg/` (dependências de sistema); o alvo é Arch Linux base, não o
  snapshot de uma máquina Manjaro.

**Como se prova**

- A fatia diz qual componente maduro usa e o que sobra de código próprio; o handback traz a
  contagem de linhas que entraram, saíram ou foram substituídas.
- `wc -l` do módulo que o componente cobre; teste do que permanece; `--check` do que é declarativo.
- Dependência nova com licença, versão fixa e motivo no commit/README.

**O que exige de uma fatia nova**

- Antes de escrever: procurar componente maduro; se não houver, escrever o mínimo e dizer por quê.
- Preferir config/tema/ícone/markdown a módulo; preferir plugin do Herdr a camada no workspace.
- Apagar o código que o componente cobre na mesma fatia, não deixar os dois caminhos.
- Declarar as dependências de sistema (pacotes Arch) e não introduzir pacote ou caminho de derivado.

## 3. Identidade visual

**O que vale**

- `brand/` é a fonte única: `tokens.json` e `redemoinho.svg`. O resto consome por tema ou artefato;
  não redesenha valor, não inventa hex, tamanho ou fonte.
- Vetor antes de raster. O gerado mora em `brand/dist/`, fica fora do git e é reproduzível.
- Escuro é o padrão, monoespaçado é a voz, Sway + Arch é o alvo; dependência e asset são FOSS com
  licença e procedência.
- Consumidor herda o token. Cópia adotada é conferida, não editada à mão.

**Onde mora**

- `brand/tokens.json` (fonte legível por máquina), `brand/redemoinho.svg` (símbolo),
  `brand/DESIGN.md` (sistema), `brand/RULES.md` (regras duras), `brand/ICONS.md` (ícones) e
  `brand/manifest.json`.
- Geradores e provas: `brand/make_*.py` e `brand/tests/`.
- Cópias adotadas em `dotfiles/` e no portal; a paridade é cobrada em `brand/tests/test_tokens.py`.

**Como se prova**

- `make -C brand check` (confere com `--check` e roda os testes) e `make -C brand test`.
- `--check` do gerador da fatia; teste de paridade da cópia adotada; revisão visual quando cor ou
  forma forem o assunto.

**O que exige de uma fatia nova**

- Reusa o token e o ícone existentes. Valor novo nasce em `brand/` e é regenerado, não copiado.
- Artefato novo declara de onde veio o token/ícone e entra com `--check` ou teste de paridade.
- Nada de emoji, logo de terceiro redesenhado, hex solto ou caminho de máquina.

## 4. Automação

**O que vale**

- O mesmo comando, rodado por pessoa ou CI, dá o mesmo resultado: script com entrada, saída e
  `--check`/`--dry-run`. A LLM escolhe o passo e interpreta o erro; não inventa valor.
- Teste nasce com o código e roda headless: sem janela, som, notificação nem navegador visível; web
  usa Chromium headless.
- CI e `Makefile` são o lugar da prova. Script reutilizável fica na pasta de scripts do repo, com
  README.
- Nada fixo da demanda no código: entra por argumento ou `config.json`/`config.yaml`.

**Onde mora**

- `tools/ai-workspace/.github/workflows/ci.yml` (invariantes de arquitetura, testes e launcher).
- `Makefile` da raiz (`deps`, `test`, `check`, `secrets`) e `deps/arch.txt` (dependências de sistema
  do Arch Linux base); a CI da raiz (`.github/workflows/ci.yml`) roda a mesma sequência.
- `brand/Makefile` (`generate`, `check`, `test`, `install-icons`).
- Scripts e testes: `tools/ai-workspace/bin/` e `tools/ai-workspace/tests/`, `brand/make_*.py` e
  `brand/tests/`.
- Regra de operação: `tools/ai-workspace/harness/regras/operacao.md`.

**Como se prova**

- Workspace: `python3 -m unittest tests.test_architecture`, `python3 -m unittest discover tests` e
  `bash bin/workspace --help`.
- Raiz: `make test` roda todas as suítes; `make check` soma `make secrets` e `make -n test` é o
  dry-run. Dependências de sistema: `deps/arch.txt`.
- Identidade: `make -C brand check`.
- A fatia entrega o comando que a valida, rodado, com o resultado no handback.

**O que exige de uma fatia nova**

- Um comando por tarefa; `--check`/`--dry-run` para o que gera artefato; passo manual declarado.
- Teste headless no mesmo commit; CI ou `Makefile` cobre o caminho novo.
- README da pasta atualizado; script genérico, sem valor da demanda preso no código.

## Índice dos arquivos que implementam

| arquivo | premissa | o que é |
|---|---|---|
| `brand/tokens.json` | Identidade visual | fonte única de paleta, tipografia, grade e plataformas |
| `brand/redemoinho.svg` | Identidade visual | símbolo da marca; fonte de todo ícone |
| `brand/DESIGN.md` | Identidade visual | sistema de design e mapa de plataformas |
| `brand/RULES.md` | Identidade visual | regras duras e o que ainda falta |
| `brand/ICONS.md` | Identidade visual | estrutura de ícones por classe e plataforma |
| `brand/manifest.json` | Identidade visual | manifesto de assets e bloqueios |
| `brand/Makefile` | Identidade visual, Automação | sequência `generate`/`check`/`test` |
| `Makefile` | Automação | sequência da raiz: `deps`, `test`, `check`, `secrets` |
| `deps/arch.txt` | Automação, Autonomia | dependências de sistema do `make test` e da CI (Arch Linux base) |
| `brand/tests/` | Identidade visual, Segurança, Automação | provas de token, ícone, tema e segurança |
| `SECURITY.md` | Segurança | modelo de ameaça da identidade |
| `tools/ai-workspace/SECURITY.md` | Segurança | modelo do workspace, garantias e riscos |
| `tools/ai-workspace/security/` | Segurança | freio determinístico (`gate.py`, `settings.json`) |
| `tools/ai-workspace/harness/forcado.yaml` | Segurança | declaração do que vira hook ou `deny` |
| `tools/ai-workspace/harness/HARNESS.md` | Segurança | regra enxuta lida pela LLM |
| `tools/ai-workspace/ARCH.md` | Segurança, Autonomia, Automação | camadas, donos e dívidas; a prova é `tests/test_architecture.py` |
| `tools/ai-workspace/.github/workflows/ci.yml` | Automação | CI do workspace |
| `tools/ai-workspace/tests/` | Segurança, Automação | provas executáveis do workspace |
| `tools/README.md` | Autonomia, Automação | índice das ferramentas; pasta nova atualiza a tabela |

## Checklist de pasta, app ou serviço novo

- [ ] Pasta e arquivos em inglês; texto em pt-BR.
- [ ] `README.md` na pasta diz o que é, como roda e o comando de validação; a tabela do README pai
      (`tools/README.md` ou a raiz) muda no mesmo passo.
- [ ] Código genérico: nada da demanda fixo; parâmetros por argumento ou `config.json`/`config.yaml`.
- [ ] Componente maduro antes de código próprio: a fatia diz o que usa e o que sobra; declarativo
      (tema, ícone, markdown, config) antes de módulo novo; se escrever, diz por quê.
- [ ] Dependências de sistema declaradas (pacotes Arch); nenhum `manjaro-*`/`endeavouros-*` no que é
      do projeto; derivado é compatibilidade, não dependência.
- [ ] Teste headless no mesmo commit, com o comando de validação no README.
- [ ] Segredo fora do repo (`.env` em `~/.config`, `sops`); `gitleaks dir --redact .` antes do push.
- [ ] Identidade consome `brand/`; não redesenha, não inventa hex; `--check` ou paridade quando adotar
      cópia.
- [ ] CI ou `Makefile` cobre o caminho novo; gerador tem `--check`/`--dry-run`.
- [ ] Efeito com dono (`texto`, `caminho`, `config`, `worktree`) chama o dono; não cria um segundo.
- [ ] Sem caminho absoluto de máquina, sem dado da casa e sem segredo em doc ou teste.
