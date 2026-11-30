# Harness adicional do projeto

Este é o harness do projeto: os documentos de trabalho que valem para quem mantém este repositório.
Ele não é o `HARNESS.md` do workspace — o arquivo instalado em
`~/.local/share/ai-tmux-workspace/harness/HARNESS.md`, que vence em segurança, isolamento e no que ele
já declara.

**Não confunda com a `Harness/` da Pasta de Trabalho.** Aquela pasta é da pessoa: é a face da função
`harness` do AT, com os documentos dela, e o projeto não a lê nem a edita. A pasta do harness adicional
é outra coisa, e é versionada junto com o projeto.

**Texto, não motor.** Esta pasta guarda só regra e declaração. O motor e o freio determinístico
(o gate do Claude, o plugin de estado do OpenCode e as settings renderizadas) moram em
[`../security/`](../security/) e não fazem parte deste índice de leitura.

## Índice

- [`HARNESS.md`](HARNESS.md) — o texto de regra enxuto, canônico, que entra em toda sessão.
- [`forcado.yaml`](forcado.yaml) — a lista declarativa do que deve virar bloqueio de hook ou `deny`.
- [`ORIGEM.md`](ORIGEM.md) — a origem de cada regra, decisão por decisão.
- [`arch-format.md`](arch-format.md) — o piso do `ARCH.md`: camadas, direção de dependência, dono
  único por efeito, dívidas e manutenção.
- [`choke-point.md`](choke-point.md) — dono único por efeito: quem produz cada efeito, a dívida de
  desenho e o teste de allowlist que só encolhe.
- [`regras/`](regras/) — detalhe do que o `HARNESS.md` resume em uma linha.
  - [`regras/glossary.md`](regras/glossary.md) — termos do ambiente e o motivo das regras; leia
    quando um termo ou o motivo não estiver claro.
  - [`regras/ambiente.md`](regras/ambiente.md) — repositórios, pastas, home, caminho protegido e
    comando administrativo.
  - [`regras/conversa.md`](regras/conversa.md) — arquiteta × IA, um item por vez, enquete, decisão do
    conjunto e comando para a pessoa.
  - [`regras/backlog.md`](regras/backlog.md) — ciclo, `Depende de`, bloqueio e fio da meada; leia
    antes de criar, refinar ou despachar item.
  - [`regras/agent-rules.md`](regras/agent-rules.md) — mapa das regras de agente que moram no
    `HARNESS.md` (Backlog, Agentes, Commits); leia só para localizar essas seções.
  - [`regras/agentes.md`](regras/agentes.md) — papéis, comunicação entre sessões e custo.
  - [`regras/dispatch.md`](regras/dispatch.md) — modo de despacho, laço e worktree; leia antes de
    despachar subagente, abrir worktree ou paralelizar fatias.
  - [`regras/isolamento.md`](regras/isolamento.md) — padrão fechado, caixa, formas de uso, auto mode,
    sessões e rastro.
  - [`regras/permissions.md`](regras/permissions.md) — comando administrativo: definição, decisão da
    pessoa, pedido fora do painel do agente e freio por categoria.
  - [`regras/commits.md`](regras/commits.md) — mensagem, scan de segredos e custo.
  - [`regras/segredos.md`](regras/segredos.md) — onde o segredo mora, canal seguro e chave de acesso.
  - [`regras/operacao.md`](regras/operacao.md) — operação da máquina e infra versionada.

## Como usar

- Leia só o arquivo que a tarefa pede, e só quando ela pedir. Não leia a pasta inteira.
- O `HARNESS.md` diz qual arquivo de `regras/` ler e quando; o índice acima repete o gatilho.
- Ao criar ou mover um efeito (desenhar, chamar `tmux`, escrever arquivo, formatar caminho), leia
  `choke-point.md` antes da primeira linha.
- O `HARNESS.md` instalado vence este harness em segurança, isolamento e no que ele já declara. O que
  estiver aqui vale como regra deste projeto.
