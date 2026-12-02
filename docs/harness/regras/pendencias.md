# Pendências e acesso

Detalhe do que o `HARNESS.md` resume na seção **Conversa** e na seção **Operação**.

## Estrutura

- A home é da pessoa e não recebe nada. A pendência é um arquivo em `/tmp`:
  `/tmp/pendencia-<slug>.sh`. Arquivo presente significa pendência aberta; a sessão apaga quando
  termina.
- Log único: `/tmp/pendencia.log`, com a sessão em cada linha. Decisões: `/tmp/pendencia.decisoes`.
- Tudo em `/tmp`, sem subpasta nem arquivo permanente; o script é temporário e sai na validação. `/tmp`
  é compartilhado e esvazia no reboot: a pessoa confere com `ls -l` que o arquivo é dela antes de rodar,
  e o log só vale para a validação logo após o "pronto".
- Cada script declara no topo `TITULO="..."` e `SESSAO="<slug>"`, e imprime os dois em toda execução.
- Para listar as pendências abertas:
  `for f in /tmp/pendencia-*.sh; do bash "$f"; done`

## Ação pontual

- Quando uma ação precisa do acesso da pessoa (root, remoto, externo), a sessão não executa. Escreve
  `/tmp/pendencia-<slug>.sh`, com `TITULO` e `SESSAO`, e para.
- Gatilho: a pessoa pede "salva as pendências" (ou equivalente). A sessão escreve o script e nunca o
  executa.
- Sem argumento, o script lista as tarefas. `bash /tmp/pendencia-<slug>.sh <alvo>` roda uma tarefa.
- Cada tarefa é uma função nomeada e idempotente: rodar de novo não duplica efeito.
- Sem segredo no script, sem elevação pela sessão, sem rede escondida.

## Formato do script

- O script `/tmp/pendencia-<slug>.sh` é fino: um invólucro `bash` que passa para o template Python
  padrão `pendencia.py` (instalado junto do `HARNESS.md`, só biblioteca padrão). A saída de toda
  pendência tem a cara de uma CLI: banner, tarefas numeradas, comando em ciano numa linha, `[admin]`
  em amarelo, `✔`/`✘` com tempo, resumo no fim. É temporária: o script sai no "pronto".

```bash
#!/usr/bin/env bash
exec python3 - "$@" <<'PY'
import os, sys
sys.path.insert(0, os.path.expanduser("~/.local/share/ai-workspace/harness"))
from pendencia import Pending

p = Pending("Assunto da sessão", "assunto-20261202")
p.task("tarefa_exemplo", "o que faz", ["comando", "idempotente"], cwd="~/Repos/repo", admin=False)
p.decision("key", "Pergunta objetiva?", ["recomendada", "outra"])
p.main()
PY
```

- Sem argumento lista; `<tarefa>` roda uma; `todas` roda na ordem e para na primeira falha (a menos
  de `tolerate_failure=True`); `decisoes` e `responder` cuidam das decisões.
- Cada tarefa é um argv (sem shell), idempotente; sem segredo, sem elevação pela sessão, sem rede
  escondida. O comando administrativo vai com `admin=True` e aparece inteiro antes de rodar.
- Cor só com TTY e sem `NO_COLOR`; o log é sempre puro. A cor não substitui a palavra.
- O script é dado da pessoa: a sessão não o executa nem o apaga antes do "pronto".

## Log

- Cada tarefa anexa em `/tmp/pendencia.log` uma linha com timestamp ISO-8601 UTC, nível, sessão,
  tarefa, mensagem e `exit=N`.
- Exemplo: `2026-12-02T14:03:11Z info revamp-20261202 tarefa_exemplo ok exit=0`.
- Depois do "pronto", a sessão lê o log e valida o que rodou. Não presume sucesso.

## Decisões

- `bash /tmp/pendencia-<slug>.sh decisoes` lista as decisões pendentes.
- `bash /tmp/pendencia-<slug>.sh responder` question e grava `key=valor` em `/tmp/pendencia.decisoes`,
  com a sessão.
- A sessão lê esse arquivo e registra no `ARCH.md` ou no backlog, conforme o caso.

## Ciclo

1. A pessoa pede "salva as pendências".
2. A sessão escreve `/tmp/pendencia-<slug>.sh` com as tarefas e as decisões, e para.
3. A pessoa roda com o acesso dela.
4. A pessoa diz "pronto".
5. A sessão lê `/tmp/pendencia.log` e `/tmp/pendencia.decisoes`, valida o que rodou e registra as
   decisões.
6. A sessão apaga `/tmp/pendencia-<slug>.sh` depois da validação. O log fica como histórico; a pessoa
   manda limpar quando quiser.

## Acesso

- A sessão não tem key SSH de agente nem credencial remota.
- GitHub é a CLI `gh` por HTTPS, com o login da pessoa. A sessão não faz push, deploy nem ação remota
  por conta própria, nem por `gh`.
- Deploy é manual, da pessoa.
- A sessão age só nesta máquina: repo, `/tmp` (inclusive os arquivos de pendência) e `~/.config`.

## Pendência de push e remoto

- Antes de escrever a pendência de push, a sessão roda `git remote -v` no repo. O núcleo
  (`redemoinho`) vai para o GitHub por `gh`/HTTPS; a instância (`instance/`) tem remoto próprio no NAS,
  por SSH (`ARCH.md`). Não presumir o remoto.
- A chave SSH da pessoa tem passphrase e não há ssh-agent: nunca usar `BatchMode=yes` nem teste prévio
  de SSH que proíba pedir senha. O git/ssh pede a passphrase no terminal.
- Push e qualquer comando que a pessoa precisa rodar vão para a pendência, não para o chat. Falha de
  tarefa: ler `/tmp/pendencia.log` e a saída colada antes de diagnosticar; sem a saída, dizer que a causa
  é hipótese.
- Dependência entre pendências (ex.: `ssh_config` e `chave_nas` antes do push) vai nomeada, com o
  script de cada uma, na mensagem à pessoa e no próprio script.
