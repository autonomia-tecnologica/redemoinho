# Pendências e acesso

Detalhe do que o `HARNESS.md` resume na seção **Conversa** e na seção **Operação**.

## Ação pontual

- Quando uma ação precisa do acesso da pessoa (root, remoto, externo), a sessão não executa. Escreve
  um script determinístico em `$HOME`, por padrão `~/pendencias.sh`, e para.
- Gatilho: a pessoa pede "salva as pendências" (ou equivalente). A sessão escreve o script e nunca o
  executa.
- Sem argumento, o script lista as tarefas. `bash ~/pendencias.sh <alvo>` roda uma tarefa.
- Cada tarefa é uma função nomeada e idempotente: rodar de novo não duplica efeito.
- Sem segredo no script, sem elevação pela sessão, sem rede escondida.

## Formato do script

```bash
#!/usr/bin/env bash
set -euo pipefail

log() {
  printf '%s %s %s %s exit=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$1" "$2" "$3" "$4" >>"$HOME/log_pendencias.log"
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

tarefa_exemplo() {
  run tarefa_exemplo comando_idempotente_da_tarefa
}

decisoes() {
  # lista as chaves pendentes, uma por linha
  printf '%s\n' chave_exemplo
}

responder() {
  # pergunta cada chave pendente e grava chave=valor em ~/log_pendencias.decisoes
  :
}

main() {
  case "${1:-}" in
    "") printf '%s\n' tarefa_exemplo ;;
    tarefa_exemplo) tarefa_exemplo ;;
    decisoes) decisoes ;;
    responder) responder ;;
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

- Cada tarefa anexa em `~/log_pendencias.log` uma linha com timestamp ISO-8601 UTC, nível, tarefa,
  mensagem e `exit=N`.
- Exemplo: `2026-12-02T14:03:11Z info tarefa_exemplo ok exit=0`.
- Depois do "pronto", a sessão lê o log e valida o que rodou. Não presume sucesso.

## Cores

- Só quando a saída é TTY e `NO_COLOR` não está definido; fora disso, texto puro. O `~/log_pendencias.log`
  é sempre puro.
- `bold` para título e seção; `cmd` (ciano) para o comando que a pessoa vai executar; `warn`
  (amarelo) para atenção; `err` (vermelho) para falha. A cor não substitui a palavra: o texto diz o
  que é.
- O comando a executar aparece destacado e numa linha, para a pessoa ver antes de rodar.

## Decisões

- `bash ~/pendencias.sh decisoes` lista as decisões pendentes.
- `bash ~/pendencias.sh responder` pergunta e grava `chave=valor` em `~/log_pendencias.decisoes`.
- A sessão lê esse arquivo e registra no `ARCH.md` ou no backlog, conforme o caso.

## Ciclo

1. A pessoa pede "salva as pendências".
2. A sessão escreve `~/pendencias.sh` com as tarefas e as decisões, e para.
3. A pessoa roda com o acesso dela.
4. A pessoa diz "pronto".
5. A sessão lê `~/log_pendencias.log` e `~/log_pendencias.decisoes`, valida o que rodou e registra as
   decisões.
6. A sessão apaga `pendencias.sh`, `log_pendencias.log` e `log_pendencias.decisoes` depois da validação.

A sessão só escreve fora da caixa esses três arquivos, e os apaga depois do "pronto" e da validação.

## Acesso

- A sessão não tem chave SSH de agente nem credencial remota.
- GitHub é a CLI `gh` por HTTPS, com o login da pessoa. A sessão não faz push, deploy nem ação remota
  por conta própria, nem por `gh`.
- Deploy é manual, da pessoa.
- A sessão age só nesta máquina: repo, `/tmp` e `~/.config`, mais a exceção dos três arquivos de
  pendência.
- A sessão nunca guarda a credencial da pessoa nem pede segredo no chat, em argv ou em variável de
  ambiente.
