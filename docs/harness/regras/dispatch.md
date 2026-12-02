# Despacho e worktrees

Como a sessão principal executa as fatias `ready`. **Paralelo é o padrão.** Papéis em `agentes.md`;
mecânica do backlog em `backlog.md`.

## Fluxo

1. Refinar: `A refinar` vira `ready` numa rodada só; para só no item com decisão grande (pergunta).
2. Despachar: para cada item `ready` sem `Depende de`, a sessão cria uma worktree (branch por fatia,
   nome do item) e manda um subagente `implementador-<id>`.
3. Conferir: entrega = código + testes + validação rodada, com números; não aceita entrega sem testes.
4. Fechar: mescla a branch da fatia na `main` (fast-forward; rebase se a `main` andou), roda a
   `Validação` a cada merge, tira o item do `a lista de pendencias` e commita.
5. Limpar: remove as worktrees e branches que criou. Não mexe em worktree de outra sessão.

## Regras

- **Paralelo é o padrão.** Todos os `ready` sem `Depende de` despacham de uma vez, cada um na sua
  worktree. Não há fila item a item. `Caminhos` que se cruzam podem ir em paralelo: worktrees isolam e
  a mescla resolve o conflito. Sequencial só o que tem `Depende de`.
- Worktree não é sandbox; só remover o que o próprio agente criou.
- O subagente não commita e não fecha: devolve `SubagentHandback` (arquivos, validação, resultado).
- Ambiguidade leve: decide o padrão e registra `Decidido (pela sessão, por padrão)`.
- Devolve pergunta só se toca `ARCH.md`, quebra o harness, ou é irreversível/externa (push, apagar dado).
- `Faz o N`: uma fatia, fecha e para; não entra no fluxo paralelo.
- `Validação` roda headless; nada abre no desktop da pessoa.
