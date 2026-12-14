# AGENTS.md

Ponto de entrada dos agentes de IA neste repositório (Claude Code, Codex e OpenCode).

Leia sempre, nesta ordem:

1. `MANIFESTO.md`
2. `ARCH.md`
3. `README.md`

`ARCH.md` é a entrada de arquitetura e segurança. `README.md` é para pessoas. `docs/` documenta, não
carrega regra para agente.

## Como o trabalho é estruturado

- A forma padrão de estruturar ação e decisão é a **Fila** da sessão no `redemoinho backlog`: decisão,
  comando e diff para avaliar vão para a Fila, nunca soltos no chat. O backlog é o banco de tarefas; a
  Fila é a sessão.
- As regras são o conjunto estruturado de decisões em `redemoinho decisions`, com fonte canônica em
  `docs/decisions/data/*.jsonl`.
- Antes de analisar ou alterar, leia o estado vigente inteiro com `redemoinho decisions context`
  (todos os domínios de `docs/decisions/data/*.jsonl`, sem as decisões reprovadas) e rode
  `redemoinho decisions summary`;
  antes de alterar um arquivo, rode `redemoinho decisions context --paths <arquivos>`; antes de concluir, rode `redemoinho decisions check`.
- Decisão cuja última revisão em `instance/decisions/reviews.jsonl` é reprovação não é regra, mesmo
  editada depois; a nota dela é requisito para quem a reescrever.
- Decisão nova da pessoa entra primeiro no JSONL.

Este arquivo só direciona o agente: não carrega regra própria.
