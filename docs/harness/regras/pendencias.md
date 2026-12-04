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
  checkout: `pending/pendencia-<slug>.json`. Arquivo presente significa pendência aberta; a sessão apaga
  quando termina.
- Log único ao lado do arquivo da pendência: `pending/pendencia.log`, com a sessão em cada linha. Decisões:
  `pending/pendencia.decisoes`.
- Nunca `/tmp`: é público, e quem invadisse a máquina poderia injetar uma pendência. `pending/` é
  gitignorada (`/pending/`), criada sob demanda pela sessão com `mkdir -m 0700 pending`; o arquivo, o log
  e as decisões têm modo 0600 (o código da tela cria log e decisões assim; a sessão grava o arquivo
  com `umask 077` ou `chmod 600`). O arquivo é temporário e sai na validação.
- A tela só lista e roda o que estiver direto dentro de `pending/` e recusa: pasta com modo diferente
  de 0700 ou de outro dono, symlink em qualquer ponto do caminho, arquivo que não seja comum, de outro
  dono ou gravável por grupo ou outros. Pasta errada aparece com o comando para corrigir.
- Para ver as pendências abertas: `redemoinho pending` (ou `redemoinho pending --plain`, só texto).

## Ação pontual

- Quando uma ação precisa do acesso da pessoa (root, remoto, externo), a sessão não executa. Escreve
  `pending/pendencia-<slug>.json` e para.
- Gatilho: a pessoa pede "salva as pendências" (ou equivalente), ou a sessão tem decisão ou comando
  para ela. A sessão escreve o arquivo e nunca executa os comandos dele.
- Cada tarefa é idempotente: rodar de novo não duplica efeito.
- Sem segredo no script, sem elevação pela sessão, sem rede escondida.

## Formato do arquivo

- A pendência é **dado**, não código: um JSON em `pending/pendencia-<slug>.json`. A sessão só preenche
  textos e dependências; a lógica (validação, travas, log, respostas, execução) é do código da tela
  (`src/pending_core.py`). A tela nunca roda script. Arquivo `.sh` antigo aparece como problema e não
  é executado. Campo desconhecido ou erro de formato recusa o arquivo inteiro e diz onde está o erro.
- Antes de mandar a pessoa abrir a tela, a sessão valida: `redemoinho pending --check <arquivo>`.
- Exemplo completo em `pendencia.example.json` (ao lado do `HARNESS.md`).

```json
{
  "schema": 2,
  "title": "Assunto da sessão",
  "session": "assunto-20261202",
  "summary": ["Uma ou duas frases: o que a conversa decidiu e o que falta."],
  "done": [{"text": "o que a sessão já fez", "ref": "abc1234 ou caminho do arquivo"}],
  "decisions": [
    {"key": "revisao", "question": "O resultado do scan está limpo?",
     "options": ["revisei, pode seguir", "parar"], "recommended": "revisei, pode seguir",
     "risk": "seguranca", "consequence": "O que muda e o risco, em até duas linhas.",
     "after": ["tarefa"]}
  ],
  "tasks": [
    {"name": "tarefa", "label": "Roda a tarefa", "description": "o que faz, em linguagem simples",
     "argv": ["comando", "idempotente"], "cwd": "~/Repos/repo"},
    {"name": "aplica", "label": "Aplica a mudança", "description": "aplica (pede senha)",
     "argv": ["comando", "admin"], "admin": true, "needs": "revisao=revisei, pode seguir"},
    {"name": "apagar", "label": "Apaga o original", "description": "irreversível",
     "argv": ["comando", "destrutivo"], "danger": true, "needs": "revisao=revisei, pode seguir"}
  ]
}
```

- Topo: `schema` (2), `title`, `session` (minúsculas, dígitos, `.` `_` `-`, sem espaço),
  `summary` (texto ou lista de parágrafos), `done`, `decisions`, `tasks`.
- `done[]`: `text`, `ref`.
- `decisions[]`: `key`, `question`, `options`, `recommended` (uma das opções), `risk`
  (`normal`|`seguranca`), `consequence`, `after`. Sem `options`, a resposta é texto livre.
  `after` trava a decisão até as tarefas citadas terem resultado ok no log.
- `tasks[]`: `name` (id estável, `a-z0-9_`), `label` (texto da tela, verbo primeiro, curto),
  `description`, `argv` (lista, sem shell; para pipe ou `&&`, `["sh","-c","..."]`), `cwd`, `admin`,
  `tolerate_failure`, `needs` (`"key=valor"`, trava até a decisão ter aquela resposta; resposta
  diferente descarta a tarefa da tela), `danger`. A tela também marca sozinha um programa de
  elevação no argv.
- `danger: true` (destrutivo, irreversível): a tela abre antes um popup vermelho com o comando inteiro
  e só roda depois de a pessoa digitar `confirmar`. A tarefa de perigo não fecha a pendência sozinha.
- Cor só com TTY e sem `NO_COLOR`; o log é sempre puro. A cor não substitui a palavra.
- O arquivo é dado da pessoa: a sessão não o apaga antes do "pronto".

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
  `pendencia-<slug>.json`, apaga também os `saida-<sessão>-*.txt`.

## Decisões

- A resposta, pela tela ou por `responder`, vira uma linha `<sessão> key=valor<TAB><timestamp>` em
  `pending/pendencia.decisoes`; vale a última de cada key.
- Decisão que julga um resultado declara `after: ["tarefa", ...]`: fica travada (a tela mostra
  `espera: <tarefa>`, a resposta é recusada) até todas essas tarefas terem resultado ok no log, e a
  resposta só vale se foi gravada depois desse resultado. Sem `after`, a decisão não trava.
- A sessão lê esse arquivo e registra no `ARCH.md`, no arquivo de decisões ou no backlog, conforme o
  caso.

## Ciclo

1. A sessão cria `pending/` se faltar (`mkdir -m 0700 pending`), escreve
   `pending/pendencia-<slug>.json` com modo 0600 (resumo, feito, decisões, comandos), diz numa linha
   "abra `redemoinho pending`" e para.
2. A pessoa abre a tela, lê o resumo, responde as decisões (segurança primeiro) e roda os comandos
   que quiser, com confirmação.
3. Quando a tela mostra que tudo foi respondido e rodou, a pessoa diz "pronto".
4. A sessão lê `pending/pendencia.log` e `pending/pendencia.decisoes`, valida o que rodou e
   registra as decisões. Sem resposta para toda decisão, a pendência não fecha.
5. A sessão apaga `pending/pendencia-<slug>.json` depois da validação. O log fica como histórico; a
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
  arquivo de cada uma, na mensagem à pessoa e no próprio arquivo.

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
