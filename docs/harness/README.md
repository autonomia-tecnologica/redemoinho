# Harness adicional do projeto

Este é o harness do projeto: os documentos de trabalho que valem para quem mantém este repositório.
Ele não é o `HARNESS.md` do workspace, o arquivo instalado em
`~/.local/share/ai-workspace/harness/HARNESS.md`, que vence em segurança, isolamento e no que ele
já declara.

**Não confunda com a pasta pessoal de regras.** Aquela pasta é da pessoa, com os documentos dela, e o
projeto não a lê nem a edita. A pasta do harness adicional é outra coisa, e é versionada junto com o
projeto.

**Texto, não motor.** Esta pasta guarda só regra e declaração. O motor e o freio determinístico
(o gate do Claude, o plugin de estado do OpenCode e as settings renderizadas) moram em
`../security/` na cópia instalada, e em
[`tools/ai-workspace/security/`](../../tools/ai-workspace/security/) neste repositório; não fazem
parte deste índice de leitura.

## Índice

- [`HARNESS.md`](HARNESS.md): o texto de regra enxuto, canônico, que entra em toda sessão.
- [`enforced.yaml`](enforced.yaml): a lista declarativa do que deve virar bloqueio de hook ou `deny`.
- [`ORIGEM.md`](ORIGEM.md): a origem de cada regra, decisão por decisão.
- [`arch-format.md`](arch-format.md): o piso do `ARCH.md`: camadas, direção de dependência, dono
  único por efeito, dívidas e manutenção.
- [`choke-point.md`](choke-point.md): dono único por efeito: quem produz cada efeito, a dívida de
  desenho e o teste de allowlist que só encolhe.
- [`regras/`](regras/): detalhe do que o `HARNESS.md` resume em uma linha.
  - [`regras/glossary.md`](regras/glossary.md): termos do ambiente e o motivo das regras; leia
    quando um termo ou o motivo não estiver claro.
  - [`regras/autonomia.md`](regras/autonomia.md): componente maduro antes de código próprio, mais
    declarativo e menos código; leia antes de decidir escrever código novo.
  - [`regras/ambiente.md`](regras/ambiente.md): repositórios, pastas, sessões, caminho protegido,
    comando administrativo e alvo Arch Linux base.
  - [`regras/conversa.md`](regras/conversa.md): arquiteta × IA, um item por vez, enquete, decisão do
    conjunto e comando para a pessoa.
  - [`regras/backlog.md`](regras/backlog.md): ciclo, `Depende de`, bloqueio e fio da meada; leia
    antes de criar, refinar ou despachar item.
  - [`regras/agent-rules.md`](regras/agent-rules.md): mapa das regras de agente que moram no
    `HARNESS.md` (Backlog, Agentes, Commits); leia só para localizar essas seções.
  - [`regras/agentes.md`](regras/agentes.md): papéis, comunicação entre sessões e custo.
  - [`regras/dispatch.md`](regras/dispatch.md): modo de despacho, laço e worktree; leia antes de
    despachar subagente, abrir worktree ou paralelizar fatias.
  - [`regras/isolamento.md`](regras/isolamento.md): padrão fechado, caixa, formas de uso, auto mode,
    sessões e rastro.
  - [`regras/permissions.md`](regras/permissions.md): comando administrativo: definição, decisão da
    pessoa, pedido fora do painel do agente e freio por categoria.
  - [`regras/commits.md`](regras/commits.md): mensagem, scan de segredos e custo.
  - [`regras/segredos.md`](regras/segredos.md): onde o segredo mora, canal seguro e chave de acesso.
  - [`regras/pendencias.md`](regras/pendencias.md): ação pontual que precisa do acesso da pessoa
    (`~/pendencias.sh`, log e decisões) e o acesso da sessão sem SSH nem credencial remota; leia ao
    salvar pendências ou decidir ação remota.
  - [`regras/operacao.md`](regras/operacao.md): operação da máquina, infra versionada e tela
    principal mínima.

## Como usar

- Leia só o arquivo que a tarefa pede, e só quando ela pedir. Não leia a pasta inteira.
- O `HARNESS.md` diz qual arquivo de `regras/` ler e quando; o índice acima repete o gatilho.
- Ao criar ou mover um efeito (desenhar, chamar `tmux`, escrever arquivo, formatar caminho), leia
  `choke-point.md` antes da primeira linha.
- O `HARNESS.md` instalado vence este harness em segurança, isolamento e no que ele já declara. O que
  estiver aqui vale como regra deste projeto.

## Plugin Herdr de tarefas

O popup de tarefas é um plugin v1 do Herdr (pane de terminal, `placement = "popup"`) e não abre
servidor nem socket próprio. Ele lê o `a lista de pendencias` do repositório da janela pelo
`HERDR_PLUGIN_CONTEXT_JSON` e chama `bin/workspace tasks`; sem o binário, importa `src/tasks.py`.

Linkar o plugin do checkout (ação da pessoa; o Herdr não vem instalado):

```bash
herdr plugin link tools/ai-workspace/herdr-plugin
```

Abrir o popup da janela atual:

```bash
herdr plugin pane open --plugin redemoinho.tasks --entrypoint tasks
```

Para uma tecla, aponte o comando para o mesmo `plugin pane open` (o Herdr 0.9.5 não abre pane
diretamente por tecla sem uma ação):

```toml
[[keys.command]]
key = "prefix+alt+t"
type = "popup"
command = "herdr plugin pane open --plugin redemoinho.tasks --entrypoint tasks"
description = "tarefas do repo"
```

No popup, `Enter` abre o próximo item no `$EDITOR`, um número abre o item escolhido e `q` fecha. A
lista é a mesma do `workspace tasks`: agrupada por categoria, com `#id prioridade status · título` e a
descrição em linha quebrada. Os tokens `tasks`, `next`, `task` e `desc` (contagem, próximo id, título e
descrição curta do próximo) vão para a sidebar do workspace quando `workspace open` ou o próprio popup
roda dentro de um workspace Herdr.

O formato do item tem título no cabeçalho, `- Descrição: <uma linha>` e `- Categoria:` obrigatória;
`workspace backlog check` reprova a falta.