# forced-harness

App de controle determinístico do agente e superfície única de conversa. Não é um harness novo: é a
camada que orquestra o que já existe e despacha as ferramentas de sessão como subagentes.

## Papel

- Gerente de projeto e de segurança: lê o backlog, propõe plano, abre tarefa e confere a entrega.
- Orquestra backlog e branch, e chama Claude, Codex e OpenCode como subagentes por ACP.
- No Redemoinho o desenvolvimento é só branch e nunca worktree (decisão canônica); worktree só em
  repositório que permitir.
- Usa DeepSeek como modelo padrão; pedido explícito da pessoa troca o subagente.
- Uma conversa só. Sem sessões paralelas na mesma tela.

## Fronteira

- O controle determinístico (gate, política, allowlist e settings) fica no repositório, não na TUI.
- A TUI lê e escreve o backlog só pela CLI `redemoinho backlog`.
- O contrato com a pessoa continua arquivo e CLI, igual para toda ferramenta.
- Nada de socket, servidor ou API própria: ACP é a fronteira.

## ACP

ACP é JSON-RPC sobre stdio (ou HTTP/WebSocket). O cliente inicia o processo do agente, cria a sessão,
recebe eventos e pede permissão; o agente executa as ferramentas.

| agente | como fala ACP |
|---|---|
| Goose | `goose acp`; o ACP é o protocolo primário do Goose 2.0 |
| Claude Code | `claude-agent-acp` |
| Codex | `codex-acp` |
| OpenCode | `opencode acp` |

## Candidatos prontos

- Goose 2.0: TUI e ACP, com agente próprio; serve de base para o modelo padrão e para o servidor ACP.
- `opencode-acp-client`: TUI do OpenCode v2 dirigindo qualquer agente ACP; só entra se o OpenCode voltar.
- SDK ACP do Zed: base para um cliente próprio fino, se nenhuma TUI pronta servir.

A decisão é spike curto antes de escrever TUI: adotar o que já fala ACP e escrever só a cola do
backlog.

## Ordem de entrega

- 347: renomear `ai-workspace` para `forced-harness` na config e na cópia instalada.
- 487: entregar a TUI e o despacho de subagentes por ACP.
- 488: tirar o `HARNESS.md` da projeção e da instalação.

## Depois

- Cada ferramenta com o sandbox nativo, e a camada da frente injetando hooks e contexto e chamando o
  agente como sandbox (modelo do ai-jail). O controle de regra fica só nesta camada, não replicado em
  Claude, Codex e OpenCode.
- Enquanto o sandbox nativo não chega, esta camada segura o backlog e a política.

## Não é

- Não é editor, IDE nem servidor.
- Não substitui o backlog, as decisões em JSONL nem os freios em código.
