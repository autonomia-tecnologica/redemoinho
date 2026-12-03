# Pendências e acesso

Detalhe do que o `HARNESS.md` resume na seção **Conversa** e na seção **Operação**.

## Interface com a pessoa

- A pendência é a interface formal entre a sessão e a pessoa. Decisão, comando e risco nunca vão
  soltos no meio do texto do chat: vão para a pendência estruturada, e o chat leva só uma linha
  apontando `redemoinho pending` (ex.: "Deixei 2 decisões e 3 comandos: abra `redemoinho pending`.").
- A pessoa abre `redemoinho pending`: uma tela de terminal com a lista das pendências e, em cada uma,
  as abas Summary (resumo), Done (feito), Decisions (decisões) e Commands (comandos). Ali ela decide
  e roda; a tela roda como ela, depois de confirmar, e a sessão nunca executa. A tela se atualiza
  sozinha enquanto está aberta; quando uma tarefa falha, volta para a lista e avisa qual.
- Toda decisão com risco de segurança vira `decision(..., risk="seguranca")`, com a consequência e a
  recomendação: a tela mostra essas primeiro, em destaque.

## Estrutura

- A home é da pessoa e não recebe nada. A pendência é um arquivo na pasta `pending/` da raiz do
  checkout: `pending/pendencia-<slug>.sh`. Arquivo presente significa pendência aberta; a sessão apaga
  quando termina.
- Log único ao lado do script: `pending/pendencia.log`, com a sessão em cada linha. Decisões:
  `pending/pendencia.decisoes`.
- Nunca `/tmp`: é público, e quem invadisse a máquina poderia injetar uma pendência. `pending/` é
  gitignorada (`/pending/`), criada sob demanda pela sessão com `mkdir -m 0700 pending`; script, log
  e decisões têm modo 0600 (o template cria log e decisões assim; a sessão grava o script com
  `umask 077` ou `chmod 600`). O script é temporário e sai na validação.
- A tela só lista e roda o que estiver direto dentro de `pending/` e recusa: pasta com modo diferente
  de 0700 ou de outro dono, symlink em qualquer ponto do caminho, arquivo que não seja comum, de outro
  dono ou gravável por grupo ou outros. Pasta errada aparece com o comando para corrigir.
- Para ver as pendências abertas: `redemoinho pending` (ou `redemoinho pending --plain`, só texto).

## Ação pontual

- Quando uma ação precisa do acesso da pessoa (root, remoto, externo), a sessão não executa. Escreve
  `pending/pendencia-<slug>.sh` e para.
- Gatilho: a pessoa pede "salva as pendências" (ou equivalente), ou a sessão tem decisão ou comando
  para ela. A sessão escreve o script e nunca o executa.
- Cada tarefa é idempotente: rodar de novo não duplica efeito.
- Sem segredo no script, sem elevação pela sessão, sem rede escondida.

## Formato do script

- O script é fino: um invólucro `bash` que passa para o template Python padrão `pendencia.py`
  (instalado junto do `HARNESS.md`, só biblioteca padrão). Script bash à mão, fora do template, não
  vale: a tela não o lê. O invólucro exporta `PENDING_DIR` (a pasta do script), onde o template grava
  log e decisões; sem ela, o script recusa.

```bash
#!/usr/bin/env bash
export PENDING_DIR=$(cd "$(dirname "$0")" && pwd)
exec python3 - "$@" <<'PY'
import os, sys
sys.path.insert(0, os.path.expanduser("~/.local/share/ai-workspace/harness"))
from pendencia import Pending

p = Pending("Assunto da sessão", "assunto-20261202")
p.summary("Uma ou duas frases: o que a conversa decidiu e o que falta.")
p.done("o que a sessão já fez", ref="abc1234 ou caminho do arquivo")
p.decision("revisao", "O resultado do scan está limpo?", ["revisei, pode seguir", "parar"],
           recommended="revisei, pode seguir", risk="seguranca",
           consequence="O que muda e o risco, em até duas linhas.")
p.task("tarefa", "o que faz, em linguagem simples", ["comando", "idempotente"], cwd="~/Repos/repo")
p.task("aplica", "aplica (pede senha)", ["comando", "admin"], admin=True,
       needs="revisao=revisei, pode seguir")
p.task("apagar", "apaga o original (irreversível)", ["comando", "destrutivo"], danger=True,
       needs="revisao=revisei, pode seguir")
p.main()
PY
```

- `summary(texto)`: resumo curto da conversa que gerou a pendência.
- `done(texto, ref=...)`: o que a sessão já fez, com o commit ou o arquivo.
- `decision(key, pergunta, opções, recommended=..., risk="normal"|"seguranca", consequence=...)`:
  recomendada entre as opções; sem opções, a resposta é texto livre. Os apelidos `recomendada`,
  `risco` e `consequencia` também valem.
- `task(nome, descrição, argv, cwd=..., admin=..., tolerate_failure=..., needs="key=valor",
  danger=...)`: argv sem shell. `admin=True` marca comando administrativo (a tela também marca
  sozinha um programa de elevação no argv). `needs` trava a tarefa até a decisão ter aquela
  resposta. `danger=True` marca comando perigoso (destrutivo, irreversível): a tela abre antes um
  popup vermelho com o comando inteiro e o aviso de irreversível, e só roda depois de a pessoa
  digitar `confirmar` (Enter sozinho não roda); pelo terminal, o script pede a mesma palavra, e
  `todas` não roda tarefa de perigo. `needs` e `after` continuam valendo. `manual=True` é o apelido
  antigo e vale como `danger=True`; a sessão não pede mais para a pessoa copiar comando.
- Pelo terminal, sem a tela: sem argumento lista; `<tarefa>` roda uma; `todas` roda na ordem e para na
  primeira falha (a menos de `tolerate_failure=True`); `decisoes` lista; `responder` pergunta e grava
  (`responder <key> <valor>` grava direto); `--json` imprime o estado e não roda nada. Script antigo
  (sem `summary`, `done`, `risk`) continua funcionando.
- Cor só com TTY e sem `NO_COLOR`; o log é sempre puro. A cor não substitui a palavra.
- O script é dado da pessoa: a sessão não o executa nem o apaga antes do "pronto".

## Log

- Cada tarefa anexa em `pending/pendencia.log` uma linha com timestamp ISO-8601 UTC, nível, sessão,
  tarefa, mensagem e `exit=N`.
- Sucesso: só diz que deu certo. Exemplo: `2026-12-02T14:03:11Z info revamp-20261202 tarefa_exemplo ok exit=0`.
- Falha: a linha é `error` e traz `saida=<arquivo>`, e a saída inteira da tarefa (stdout e stderr, em
  texto puro, sem cor nem barra de progresso repetida) fica em `pending/saida-<sessão>-<tarefa>.txt`
  (0600). Exemplo: `... error revamp-20261202 tarefa_exemplo falhou saida=saida-revamp-20261202-tarefa_exemplo.txt exit=2`.
  A pessoa nunca precisa colar o erro: a sessão lê esse arquivo. A saída é o que o comando imprimiu,
  então pode ter dado da casa; por isso fica 0600 em `pending/` e sai junto com a pendência. Rodar de
  novo com sucesso apaga o arquivo da falha antiga.
- Depois do "pronto", a sessão lê o log e valida o que rodou. Não presume sucesso. Ao apagar o
  `pendencia-<slug>.sh`, apaga também os `saida-<sessão>-*.txt`.

## Decisões

- A resposta, pela tela ou por `responder`, vira uma linha `<sessão> key=valor<TAB><timestamp>` em
  `pending/pendencia.decisoes`; vale a última de cada key.
- Decisão que julga um resultado declara `after=["tarefa", ...]`: fica travada (a tela mostra
  `espera: <tarefa>`, `responder` recusa) até todas essas tarefas terem resultado ok no log, e a
  resposta só vale se foi gravada depois desse resultado. Sem `after`, a decisão não trava.
- A sessão lê esse arquivo e registra no `ARCH.md`, no arquivo de decisões ou no backlog, conforme o
  caso.

## Ciclo

1. A sessão cria `pending/` se faltar (`mkdir -m 0700 pending`), escreve
   `pending/pendencia-<slug>.sh` com modo 0600 (resumo, feito, decisões, comandos), diz numa linha
   "abra `redemoinho pending`" e para.
2. A pessoa abre a tela, lê o resumo, responde as decisões (segurança primeiro) e roda os comandos
   que quiser, com confirmação.
3. Quando a tela mostra que tudo foi respondido e rodou, a pessoa diz "pronto".
4. A sessão lê `pending/pendencia.log` e `pending/pendencia.decisoes`, valida o que rodou e
   registra as decisões. Sem resposta para toda decisão, a pendência não fecha.
5. A sessão apaga `pending/pendencia-<slug>.sh` depois da validação. O log fica como histórico; a
   pessoa manda limpar quando quiser.

## Acesso

- A sessão não tem key SSH de agente nem credencial remota.
- GitHub é a CLI `gh` por HTTPS, com o login da pessoa. A sessão não faz push, deploy nem ação remota
  por conta própria, nem por `gh`.
- Deploy é manual, da pessoa.
- A sessão age só nesta máquina: repo (inclusive `pending/`, com os arquivos de pendência), `/tmp`
  e `~/.config`.

## Pendência de push e remoto

- Antes de escrever a pendência de push, a sessão roda `git remote -v` no repo. O núcleo
  (`redemoinho`) vai para o GitHub por `gh`/HTTPS; a instância (`instance/`) tem remoto próprio no NAS,
  por SSH (`ARCH.md`). Não presumir o remoto.
- A chave SSH da pessoa tem passphrase e não há ssh-agent: nunca usar `BatchMode=yes` nem teste prévio
  de SSH que proíba pedir senha. O git/ssh pede a passphrase no terminal.
- Push e qualquer comando que a pessoa precisa rodar vão para a pendência, não para o chat. Falha de
  tarefa: ler `pending/pendencia.log` e o arquivo `saida=` da linha de erro antes de diagnosticar; sem a
  saída, dizer que a causa é hipótese.
- Dependência entre pendências (ex.: `ssh_config` e `chave_nas` antes do push) vai nomeada, com o
  script de cada uma, na mensagem à pessoa e no próprio script.

## Gatilho de decisão e de erro

- Quando a sessão escreve uma pendência, ela arma um `Monitor` sobre `pending/pendencia.decisoes` e
  sobre as linhas `error` e `warn` de `pending/pendencia.log`, por exemplo:
  `{ tail -q -n0 -F pending/pendencia.decisoes & tail -q -n0 -F pending/pendencia.log | grep --line-buffered -E ' (error|warn) ' & wait; }`.
  A resposta gravada na tela e a tarefa que falha acordam a sessão na hora, sem a pessoa precisar
  dizer "pronto" nem colar o erro. O monitor expira; a sessão o rearma enquanto houver pendência
  aberta. Resposta que chega com tarefa ainda travada (`after`) não vale e a sessão avisa.
- Ao acordar por `error`, a sessão lê o arquivo `saida=` da linha do log antes de diagnosticar; sem
  ele (copiadora `script` ausente), diz que a causa é hipótese. Tarefa `admin` ela não reexecuta: o
  conserto vai para a pendência.
