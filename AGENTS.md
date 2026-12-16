# AGENTS.md

Ponto de entrada dos agentes de IA neste repositório (Claude Code, Codex e OpenCode).

Leia sempre, nesta ordem:

1. `MANIFESTO.md`
2. `ARCH.md`
3. `README.md`

`ARCH.md` é a entrada de arquitetura e segurança. `README.md` é para pessoas. `docs/` documenta, não
carrega regra para agente.

## Como o trabalho é estruturado

- Toda sessão segue o protocolo `har-207`: combinar antes, trabalhar sozinha, devolver só as pendências.
  A IA diz quando a ideia é ruim ou cedo demais (`arch-256`).
- A forma padrão de estruturar ação e decisão é a **Fila** da sessão no `redemoinho backlog`: decisão,
  comando e diff para avaliar vão para a Fila, nunca soltos no chat. O backlog é o banco de tarefas; a
  Fila é a sessão.
- As regras são o conjunto estruturado de decisões em `redemoinho decisions`, com fonte canônica em
  `decisions/data/*.jsonl`.
- Antes de analisar ou alterar, leia o estado vigente inteiro com `redemoinho decisions context`
  (todos os domínios de `decisions/data/*.jsonl`, sem as decisões reprovadas) e rode
  `redemoinho decisions summary`;
  antes de alterar um arquivo, rode `redemoinho decisions context --paths <arquivos>`; antes de concluir, rode `redemoinho decisions check`.
- Decisão cuja última revisão em `instance/decisions/reviews.jsonl` é reprovação não é regra, mesmo
  editada depois; a nota dela é requisito para quem a reescrever.
- Só vira decisão no JSONL o que a pessoa disser que é regra (`har-060`).

Este arquivo só direciona o agente: não carrega regra própria.
