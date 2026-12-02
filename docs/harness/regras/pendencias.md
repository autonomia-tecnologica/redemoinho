# Pendências e acesso

Detalhe do que o `HARNESS.md` resume na seção **Conversa** e na seção **Operação**.

## Estrutura central

- A pasta é de estado, não de dado que a pessoa guarda: segue o XDG.
  `PEND="${XDG_STATE_HOME:-$HOME/.local/state}/pendencias"`, criada na primeira pendência.
- Um script por sessão ou assunto, `$PEND/<slug>.sh`. Script presente na pasta significa pendência
  aberta. Quando termina, a sessão remove o script.
- `$PEND/listar.sh` mostra tudo: título e tarefas de cada sessão.
- Cada script declara no topo `TITULO="..."` e `SESSAO="<slug>"`, e imprime os dois em toda execução.
- O log é `$PEND/log`, com a sessão em cada linha. As decisões ficam em `$PEND/decisoes`.
- Fora de `$PEND/` a sessão não escreve nada da home: nada de `~/pendencias`, `~/log_pendencias.log`
  nem arquivo solto na raiz da home.

## Ação pontual

- Quando uma ação precisa do acesso da pessoa (root, remoto, externo), a sessão não executa. Escreve
  `$PEND/<slug>.sh`, com `TITULO` e `SESSAO`, e para.
- Gatilho: a pessoa pede "salva as pendências" (ou equivalente). A sessão escreve o script e nunca o
  executa.
- Sem argumento, o script lista as tarefas. `bash "$PEND/<slug>.sh" <alvo>` roda uma tarefa.
  `bash "$PEND/listar.sh"` mostra todas as sessões.
- Cada tarefa é uma função nomeada e idempotente: rodar de novo não duplica efeito.
- Sem segredo no script, sem elevação pela sessão, sem rede escondida.

## Formato do script

```bash
#!/usr/bin/env bash
set -euo pipefail

TITULO="Assunto da sessão"
SESSAO="assunto-20261202"
PEND="${XDG_STATE_HOME:-$HOME/.local/state}/pendencias"
LOG="$PEND/log"

log() {
  printf '%s %s %s %s %s exit=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$1" "$SESSAO" "$2" "$3" "$4" >>"$LOG"
}

run() {
  local tarefa="$1" status=0
  shift
  "$@" || status=$?
  if [ "$status" -eq 0 ]; then
    log info "$tarefa" ok "$status"
  else
    log error "$tarefa" falhou "$status"
  fi
  return "$status"
}

list() {
  printf '%s\n' "$TITULO"
  printf 'sessão: %s\n' "$SESSAO"
  printf '%s\n' tarefa_exemplo
}

tarefa_exemplo() {
  run tarefa_exemplo comando_idempotente_da_tarefa
}

main() {
  case "${1:-}" in
    "") list ;;
    tarefa_exemplo) tarefa_exemplo ;;
    *) printf 'alvo desconhecido: %s\n' "$1" >&2; return 2 ;;
  esac
}

main "$@"
```

- `set -euo pipefail` no topo.
- Cada tarefa é uma função; o argumento é o nome dela.
- As cores seguem `## Cores`; sem TTY ou com `NO_COLOR`, o script imprime texto puro.
- O script é dado da pessoa: a sessão não o executa nem o apaga antes do "pronto".

## Log

- Cada tarefa anexa em `$PEND/log` uma linha com timestamp ISO-8601 UTC, nível, sessão, tarefa,
  mensagem e `exit=N`.
- Exemplo: `2026-12-02T14:03:11Z info revamp-20261202 tarefa_exemplo ok exit=0`.
- Depois do "pronto", a sessão lê o log e valida o que rodou. Não presume sucesso.

## Cores

- Só quando a saída é TTY e `NO_COLOR` não está definido; fora disso, texto puro. O `$PEND/log` é
  sempre puro.
- `bold` para título e seção; `cmd` (ciano) para o comando que a pessoa vai executar; `warn`
  (amarelo) para atenção; `err` (vermelho) para falha. A cor não substitui a palavra: o texto diz o
  que é.
- O comando a executar aparece destacado e numa linha, para a pessoa ver antes de rodar.

## Decisões

- `bash "$PEND/<slug>.sh" decisoes` lista as decisões pendentes.
- `bash "$PEND/<slug>.sh" responder` pergunta e grava `chave=valor` em `$PEND/decisoes`, com a sessão.
- A sessão lê esse arquivo e registra no `ARCH.md` ou no backlog, conforme o caso.

## Ciclo

1. A pessoa pede "salva as pendências".
2. A sessão escreve `$PEND/<slug>.sh` com as tarefas e as decisões, e para.
3. A pessoa roda com o acesso dela.
4. A pessoa diz "pronto".
5. A sessão lê `$PEND/log` e `$PEND/decisoes`, valida o que rodou e registra as decisões.
6. A sessão apaga `$PEND/<slug>.sh` depois da validação. O log fica como histórico; a pessoa manda
   limpar quando quiser.

A sessão só escreve fora da caixa em `$PEND/`.

## Acesso

- A sessão não tem chave SSH de agente nem credencial remota.
- GitHub é a CLI `gh` por HTTPS, com o login da pessoa. A sessão não faz push, deploy nem ação remota
  por conta própria, nem por `gh`.
- Deploy é manual, da pessoa.
- A sessão age só nesta máquina: repo, `/tmp` e `~/.config`, mais a exceção de `$PEND/`.
