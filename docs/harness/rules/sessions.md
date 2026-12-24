# Sessões e acesso

Detalhe do que o `HARNESS.md` resume na seção **Conversa** e na seção **Operação**.

## Interface com a pessoa

- A fila da sessão é a interface formal entre a sessão e a pessoa (o porquê está no `MANIFESTO.md`, item 7).
  Decisão, comando, diff para avaliar e risco nunca vão soltos no meio do texto do chat: vão para a
  sessão estruturada, e o chat leva só uma linha apontando `redemoinho backlog` (ex.: "Deixei uma
  fila com 5 itens: abra `redemoinho backlog`.").
- O contrato entre sessão e pessoa é só arquivo e linha de comando: `backlog/*.json`, o log, as
  decisões, o backlog (escrito pela CLI), `redemoinho backlog --check` e `--wait`. Nada dele
  depende de uma ferramenta de sessão; como cada uma arma a espera está em "Por ferramenta", no fim.
- A sessão é uma **fila única**: decisões, comandos e revisões de diff no mesmo lugar, já na ordem
  que a sessão recomenda. A sessão escolhe a ordem (o que faz sentido fazer primeiro) e diz o porquê em
  `why`; a tela respeita as ligações (`requires`, `needs`, `after`) e só move um item para depois do que
  ele espera, nunca para antes.
- A pessoa deixa `redemoinho backlog` aberto. A tela tem três níveis, Enter desce e Esc sobe: os repos
  próprios (com tarefas, sessões, falhas e sessões paradas de cada um); o menu do repo, sempre o
  início mesmo com uma sessão só, com Sessões (o que falta decidir e rodar, falhas, tempo sem
  atividade) e as tarefas em duas abas, Refinadas e Não refinadas (itens do backlog por
  prioridade e pilar, com tipo, tamanho, quem está com o item e o que o bloqueia); e a sessão ou o
  detalhe da tarefa. Com um repo só, ou com `--repo`,
  a tela começa no menu do repo. Dentro da sessão, a primeira aba é Resumo: primeiro o que precisa da
  pessoa, com a conta e a ordem de leitura, depois o que já foi feito. Depois vêm Fila e Feito.
- A Fila é uma lista com uma linha por item (posição, tipo, pergunta curta e estado), em três grupos:
  o que precisa da pessoa, o que espera outro item e o que já foi respondido ou rodado. O item em que ela
  pode agir leva `▶ agora`; os outros abrem depois dele. O item escolhido aparece inteiro ao lado da lista
  (embaixo dela no terminal estreito), sempre na mesma ordem: a pergunta, "O que foi feito" (numa revisão,
  "Por que mudou", seguido do diff em "O que mudou"), "O que está em jogo", a resposta recomendada e as opções. O que é apoio (posição, ligações,
  fundamento, comando inteiro, caminhos e referência) fica no fim, em "Detalhes". Enter responde ou roda,
  depois de confirmar; `d` mostra o diff de uma revisão; PgDn e PgUp rolam o texto. A sessão nunca
  executa. A tela se atualiza sozinha enquanto está aberta; quando uma tarefa falha,
  avisa qual em vermelho e marca a sessão no menu, sem tirar a pessoa da tela em que está.
- Toda decisão com risco de segurança vira `decision(..., risk="seguranca")`, com a consequência e a
  recomendação: a tela as destaca, e a sessão as põe cedo na fila, salvo quando dependem de um
  comando antes.

## Estrutura

- A home é da pessoa e não recebe nada. A sessão é um arquivo na pasta `backlog/` da raiz do
  checkout: `backlog/sessao-<slug>.json`. Arquivo presente significa sessão aberta; a sessão apaga
  quando termina.
- Log único ao lado do arquivo da sessão: `backlog/sessoes.log`, com a sessão em cada linha. Decisões:
  `backlog/decisoes`.
- Nunca `/tmp`: é público, e quem invadisse a máquina poderia injetar uma sessão. `backlog/` é
  gitignorada (`/backlog/`), criada sob demanda pela sessão com `mkdir -m 0700 backlog`; o arquivo, o log
  e as decisões têm modo 0600 (o código da tela cria log e decisões assim; a sessão grava o arquivo
  com `umask 077` ou `chmod 600`). O arquivo é temporário e sai na validação.
- A tela só lista e roda o que estiver direto dentro de `backlog/` e recusa: pasta com modo diferente
  de 0700 ou de outro dono, symlink em qualquer ponto do caminho, arquivo que não seja comum, de outro
  dono ou gravável por grupo ou outros. Pasta errada aparece com o comando para corrigir.
- Para ver as sessões abertas: `redemoinho backlog` (ou `redemoinho backlog --plain`, só texto).

## Repos próprios (spaces)

- Cada repo próprio é um espaço com backlog e sessões: o núcleo (este checkout) e cada repo em
  `instance/repos/<nome>/`. Só repo próprio entra: pasta real (sem link), da pessoa, checkout git,
  direto em `instance/repos/`. Clone de terceiro mora fora dali e nunca é lido, para que texto alheio
  não chegue à sessão como se fosse tarefa.
- O backlog de cada repo é o backlog da raiz dele (gitignorado). A pasta de sessões do núcleo é
  `backlog/`; a de outro repo é `backlog/repos/<nome>/`, dentro do checkout do núcleo, para nunca criar
  pasta privada dentro de outro repo nem arriscar commit dela. Toda pasta da cadeia é 0700 e da pessoa.
- A sessão descobre onde escrever com `redemoinho backlog --repo <nome> dir` (cria a pasta 0700 se
  faltar e imprime os dois caminhos). Sem `--repo`, todo comando vale para o repo da pasta atual (ou o
  núcleo, fora de qualquer repo próprio). `--wait <sessão>` sem `--repo` também procura a sessão nos
  outros repos, então quem já espera continua achando o arquivo.
- O primeiro nível (a lista de repos da tela, e `redemoinho backlog spaces`) mostra só o que merece olhar:
  repo com tarefa aberta ou com sessão que não está finalizada (aberta, com decisão ou comando pendente,
  com falha, com decisão em `bad`, parada ou ilegível). Sessão finalizada não conta; ela só aparece em
  Sessões. Repo sem nada fica oculto, e a tela diz quantos estão ocultos; `a` (ou `--all`) mostra todos.
  A regra é uma função só, `backlog_view.merits_attention`; núcleo e repo próprio seguem a mesma regra.

## Ação pontual

- Quando uma ação precisa do acesso da pessoa (root, remoto, externo), a sessão não executa. Escreve
  `backlog/sessao-<slug>.json` e para.
- Gatilho: a pessoa pede "salva as sessões" (ou equivalente), ou a sessão tem decisão ou comando
  para ela. A sessão escreve o arquivo e nunca executa os comandos dele.
- Cada tarefa é idempotente: rodar de novo não duplica efeito.
- Sem segredo no script, sem elevação pela sessão, sem rede escondida.

## Formato do arquivo

- A sessão é **dado**, não código: um JSON em `backlog/sessao-<slug>.json`. A sessão só preenche
  textos e dependências; a lógica (validação, travas, log, respostas, execução) é do código da tela
  (`redemoinho_cli/features/backlog/runner.py`). A tela nunca roda script. Arquivo `.sh` antigo aparece como problema e não
  é executado. Campo desconhecido ou erro de formato recusa o arquivo inteiro e diz onde está o erro.
- Antes de mandar a pessoa abrir a tela, a sessão valida: `redemoinho backlog --check <arquivo>`.
- Exemplo completo em `session.example.json` (ao lado do `HARNESS.md`).

```json
{
  "schema": 3,
  "title": "Assunto da sessão",
  "session": "assunto-20261202",
  "summary": ["Uma ou duas frases: o que a conversa decidiu e o que falta."],
  "done": [{"text": "o que a sessão já fez", "ref": "abc1234 ou caminho do arquivo"}],
  "queue": [
    {"kind": "review", "key": "diff_role", "question": "O role novo está como você quer?",
     "paths": ["ansible/roles/exemplo/"], "recommended": "aprovar", "risk": "seguranca",
     "basis": "ARCH.md: o trecho que sustenta a recomendação.",
     "done": "O que a sessão mudou.", "see": "Por onde começar a ler.",
     "consequence": "O risco que só você aceita.", "why": "o resto depende do que você aprovar"},
    {"kind": "command", "name": "tarefa", "label": "Roda a tarefa",
     "description": "o que faz, em linguagem simples", "argv": ["comando", "idempotente"],
     "done": "O que já está pronto.", "see": "Onde olhar o resultado.",
     "consequence": "Por que é você que roda.", "cwd": "~/Repos/repo"},
    {"kind": "decision", "key": "revisao", "question": "O resultado do scan está limpo?",
     "options": ["revisei, pode seguir", "parar"], "recommended": "revisei, pode seguir",
     "basis": "ARCH.md: o trecho que sustenta a recomendação.",
     "done": "O que foi feito até aqui.", "see": "Onde olhar.",
     "risk": "seguranca", "consequence": "O que muda e o risco, em até duas linhas.",
     "after": ["tarefa"]},
    {"kind": "command", "name": "aplica", "label": "Aplica a mudança", "description": "pede senha",
     "done": "...", "see": "...", "consequence": "...",
     "argv": ["comando", "admin"], "admin": true, "needs": "revisao=revisei, pode seguir"},
    {"kind": "command", "name": "apagar", "label": "Apaga o original", "description": "irreversível",
     "done": "...", "see": "...", "consequence": "...",
     "argv": ["comando", "destrutivo"], "danger": true, "needs": "diff_role=aprovar"}
  ]
}
```

- Topo: `schema` (3), `title`, `session` (minúsculas, dígitos, `.` `_` `-`, sem espaço),
  `summary` (texto ou lista de parágrafos), `done`, `queue`.
- `queue[]`: a fila, na ordem que a sessão recomenda. Todo item tem `kind` (`decision`, `command` ou
  `review`) e pode ter `why` (por que está nesta posição, em uma frase). Os ids (`key` de decisão e
  revisão, `name` de comando) são únicos na fila inteira.
- Todo item diz à pessoa só o que ela precisa para responder, em linguagem simples e curta: `done` (o que
  foi feito e, na revisão de diff, por que mudou) e `consequence` (o que está em jogo: na decisão, os prós e
  contras de cada opção). A revisão de diff só exige `done`: o diff aparece na própria entrada da Fila, e o
  que não tem diff a pessoa não precisa olhar. `see` ainda é aceito, mas não é exigido nem mostrado.
  `redemoinho backlog --check` recusa item sem o que é exigido, salvo o que já foi respondido ou rodado.
  Arquivo antigo, sem eles, ainda abre na tela, que diz "A sessão não disse.".
- Tamanho máximo, também conferido pelo `--check`, em caracteres: `question` e `label` 90, `done` 280,
  `see` 200, `consequence` 300, `why` 120, `description` 200, cada opção 100, `summary` 400 no total e
  cada `done[].text` 200. O que passa disso vai para o fundamento (`basis`) ou para um documento.
- Ordem: a tela mantém a ordem escrita e só move um item para depois do que ele espera (`requires`,
  `needs`, `after`); ciclo entre qualquer uma das três ligações recusa o arquivo. `redemoinho backlog
  --check` mostra a ordem final; a sessão confere se é a que ela queria.
- Schema 2 (listas separadas `decisions` e `tasks`, sem `kind` nem `why`) ainda é lido, para a
  sessão escrita antes da fila continuar válida: a fila começa pelas decisões de segurança, depois
  as outras decisões, depois os comandos, e as ligações movem o que precisa esperar. Sessão nova
  usa o schema 3.
- `done[]`: `text`, `ref`.
- `decision`: `key`, `question`, `options`, `recommended` (uma das opções), `basis` (opcional: o
  documento fundador e o trecho que sustentam a recomendação), `risk`
  (`normal`|`seguranca`), `consequence`, `after`, `bad` (opcional: as opções que significam falha, subconjunto
  de `options`; sem ele tudo segue como antes). Sem `options`, a resposta é texto livre e não há `bad`.
  `after` trava a decisão até as tarefas citadas terem resultado ok no log.
- `review` (diff relevante para a pessoa avaliar): `key`, `question` (o que avaliar), `paths` (lista de
  caminhos relativos ao repo, sem `..`), `ref` (opcional: revisão ou intervalo do git, como
  `HEAD~1..HEAD`; sem ele, compara o que não foi commitado com o `HEAD`, mais os arquivos novos), `cwd`
  (opcional; padrão: a raiz do checkout), `recommended`, `basis`, `risk`, `consequence`, `after`. As opções são
  fixas: `aprovar` e `pedir mudança`; a resposta vai para `decisoes` como a de uma decisão, e
  um comando espera a aprovação com `"needs": "<key>=aprovar"`. Na tela, `d` mostra o diff
  inteiro em uma tela contínua, separado por arquivo, na ordem de `paths`; arquivo `.jsonl` aparece
  registro por registro, com o texto antigo e o novo. O
  diff é montado pelo código da tela a partir de `paths` e `ref` (git só de leitura, sem diff externo,
  textconv nem fsmonitor); o arquivo nunca traz o comando do diff. Só vale revisão de diff relevante
  (segurança, arquitetura, o que muda a máquina ou o que a pessoa pediu para ver), não de toda mudança.
- `command`: `name` (id estável, `a-z0-9_`), `label` (texto da tela, verbo primeiro, curto),
  `description`, `argv` (lista, sem shell; para pipe ou `&&`, `["sh","-c","..."]`), `cwd`, `admin`,
  `tolerate_failure`, `requires` (lista de tarefas: a tarefa só roda depois de todas darem ok, e a tela
  a mostra depois delas com "vem depois de" e "destrava"; ciclo recusa o arquivo; declare sempre que uma
  tarefa depende do efeito de outra), `needs` (`"key=valor"`, trava até a decisão ter aquela resposta; resposta
  diferente descarta a tarefa da tela; vale também para revisão), `danger`.
  `verify` (lista argv, sem shell): checagem só de leitura que roda depois de a tarefa sair com 0, na
  mesma pasta. Ela não aceita programa de elevação nem `redemoinho`, e `--check` recusa. Se falha, a
  tarefa conta como falha: o log diz `verify falhou`, a saída da checagem vai ao arquivo `saida=` da
  linha dela, e as decisões que esperam a tarefa seguem travadas. A tela também marca sozinha um programa
  de elevação no argv.
- Tarefa `admin: true`: o `argv` leva só o comando (`["pacman", "-S", "pacote"]`), sem programa de
  elevação. A tela o acrescenta na hora de rodar (se a pessoa não for root e o argv ainda não tiver
  um) e mostra o comando inteiro na confirmação; a senha é digitada pela pessoa. A sessão nunca
  escreve o programa de elevação.
- `admin: true` é só para comando que já precisa de root (pacote, serviço). A CLI `redemoinho` nunca roda
  como root: o privilégio fica dentro do Ansible (`become`), e `redemoinho backlog --check` recusa a combinação.
- `danger: true` (destrutivo, irreversível): a tela abre antes um popup vermelho com o comando inteiro
  e só roda depois de a pessoa digitar `confirmar`. A tarefa de perigo não fecha o arquivo sozinha.
- Cor só com TTY e sem `NO_COLOR`; o log é sempre puro. A cor não substitui a palavra.
- O arquivo é dado da pessoa: a sessão não o apaga antes do aviso de tudo fechado (`--wait`).

## Log

- Cada tarefa anexa em `backlog/sessoes.log` uma linha com timestamp ISO-8601 UTC, nível, sessão,
  tarefa, mensagem e `exit=N`.
- Toda execução capturada grava a saída inteira (stdout e stderr, em texto puro, sem cor nem barra de
  progresso repetida) em `backlog/saida-<sessão>-<tarefa>.txt` (0600), com sucesso ou falha, e a linha
  traz `saida=<arquivo>`. Exemplo: `2026-12-02T14:03:11Z info revamp-20261202 tarefa_exemplo ok
  saida=saida-revamp-20261202-tarefa_exemplo.txt exit=0` e
  `... error revamp-20261202 tarefa_exemplo falhou saida=saida-revamp-20261202-tarefa_exemplo.txt exit=2`.
  Rodar de novo substitui o arquivo. Sem a copiadora `script` não há captura e a linha fica sem `saida=`.
  A pessoa nunca precisa colar a saída: a sessão lê esse arquivo. A saída é o que o comando imprimiu,
  então pode ter dado da casa; por isso fica 0600 em `backlog/` e sai junto com o arquivo da sessão.
- Com `verify`, a tarefa que sai com 0 ganha duas linhas: `info <sessão> <tarefa> ok saida=<arquivo> exit=0`
  e, se a checagem passa, `info <sessão> <tarefa> verify ok exit=0`, e um `-verify.txt` antigo é
  removido. Se a checagem falha, a linha é
  `error <sessão> <tarefa> verify falhou saida=saida-<sessão>-<tarefa>-verify.txt exit=N`, e esse arquivo
  traz a saída da checagem, sem sobrescrever a saída do comando.
- Depois do aviso de tudo fechado, a sessão lê o log e valida o que rodou. Não presume sucesso. Ao apagar o
  `sessao-<slug>.json`, apaga também os `saida-<sessão>-*.txt`.

## Decisões

- A resposta, pela tela ou por `responder`, vira uma linha `<sessão> key=valor<TAB><timestamp>` em
  `backlog/decisoes`; vale a última de cada key.
- Toda decisão com opções aceita também resposta aberta: a tela mostra, depois das opções, um campo para
  digitar outro texto (até 20000 caracteres). O texto digitado vale como a decisão; a linha ganha uma
  terceira coluna `<TAB>aberta`, e o `--wait` e o log mostram a resposta como aberta. Sem `options`, a
  resposta já é texto livre e não muda.
- Decisão que julga um resultado declara `after: ["tarefa", ...]`: fica travada (a tela mostra
  `espera: <tarefa>`, a resposta é recusada) até todas essas tarefas terem resultado ok no log, e a
  resposta só vale se foi gravada depois desse resultado. Sem `after`, a decisão não trava.
- Toda decisão de conferência (a pessoa confere um resultado e pode reprovar) marca a opção negativa em
  `bad`. Resposta em `bad` é falha, não conclusão: a decisão aparece como "✘ falhou" em vermelho (na tela e no
  `--plain`), não conta como feita, impede "Tudo concluído com sucesso" e o `ready_to_close`, e o `--wait` sai
  com `20` enquanto ela estiver assim. Responder de novo com outra opção limpa a falha.
- A sessão lê esse arquivo e registra decisões arquiteturais no JSONL canônico ou detalhes locais no
  backlog, conforme o caso.

## Ciclo

1. A sessão cria `backlog/` se faltar (`mkdir -m 0700 backlog`), escreve
   `backlog/sessao-<slug>.json` com modo 0600 (resumo, feito e a fila na ordem recomendada), confere
   a ordem com `--check`, diz numa linha "abra `redemoinho backlog`" e para.
2. A pessoa abre a tela, lê o resumo e segue a fila: responde as decisões, avalia os diffs e roda os
   comandos que quiser, com confirmação.
3. Quando tudo foi respondido e rodou, a tela mostra o aviso e o `--wait` acorda a sessão; a pessoa
   não precisa dizer nada.
4. A sessão lê `backlog/sessoes.log` e `backlog/decisoes`, valida o que rodou e
   registra as decisões. Revisão com `pedir mudança` volta para a sessão como trabalho. Sem resposta
   para toda decisão e revisão, a sessão não fecha.
5. A sessão apaga `backlog/sessao-<slug>.json` depois da validação. O log fica como histórico; a
   pessoa manda limpar quando quiser.

## Higiene da sessão

- Antes de escrever uma sessão nova, a sessão confere os próprios arquivos abertos
  (`redemoinho backlog --plain`) e apaga as suas que já terminaram (com os `saida-<sessão>-*.txt`).
- Ao encerrar o trabalho, a sessão apaga o arquivo concluído, ou diz numa linha que o deixou aberto
  e por quê. O arquivo de outra sessão de IA ela não apaga.

## Troca de ferramenta

- Quem troca de ferramenta de sessão no meio do trabalho não depende do histórico de conversa da
  anterior: a ferramenta nova começa rodando `redemoinho backlog handoff` (ou `--repo <nome> handoff`),
  que imprime em texto puro, só a partir dos arquivos do repo, as sessões abertas com o resumo de cada,
  o item que cada sessão reservou, o próximo item da fila, as falhas e as decisões já respondidas.
- Depois lê a sessão, o log e o item do backlog citados, e segue com o mesmo slug de sessão.

## Descarte e sessão parada

- A pessoa descarta uma sessão que não faz mais sentido: na tela (`x` no menu ou dentro da sessão) ou
  com `redemoinho backlog discard <sessão>`. Um aviso vermelho lista o que sai (o JSON e os
  `saida-<sessão>-*.txt`) e só apaga depois de ela digitar `confirmar`. O log e as decisões ficam como
  histórico, e o log ganha a linha `<UTC> info <sessão> - descartada exit=0`.
- A tela separa as sessões em Abertas e Finalizadas (tudo fechado e nada falhou, `session_state.finished`).
  Em Finalizadas, Del apaga a sessão escolhida pelo mesmo descarte (a palavra digitada, o aviso do que sai).
  Del em sessão aberta ou com falha não apaga: vale o `x`. Decisão com opção de `bad` conta como falha e a
  sessão aparece em vermelho, nunca em Finalizadas. O `--plain` lista as duas seções, Finalizadas por último.
- Descartar é da pessoa: sem terminal (o shell de um agente), o comando recusa.
- Cada sessão mostra "sem atividade há X", medido na hora pelo mtime do arquivo e pela última linha do
  log ou das decisões (nada de data gravada). Passado o limite (`--stale-hours`, padrão 72), a sessão
  aparece como parada e a tela sugere descartar. `redemoinho backlog discard --stale` lista as paradas
  e pede a mesma confirmação; nada é apagado sozinho.

## Acesso

- No modo normal, a sessão não tem chave SSH de agente nem credencial remota. A pessoa pode ativar o
  acesso emergencial por comando explícito; a sessão não ativa nem revoga esse acesso por conta própria.
- GitHub é a CLI `gh` por HTTPS, com o login da pessoa. A sessão não faz push, deploy nem ação remota
  por conta própria, nem por `gh`.
- Deploy é manual, da pessoa: a sessão prepara e a pessoa roda, pela fila.
- Os repos próprios da pessoa em `instance/repos/` (o site do Autonomia Tecnológica, por exemplo) são
  projetos dela, que o ambiente só envolve com suas regras e pontos de controle. Pedido dela sobre um
  deles autoriza a sessão a trabalhar no repo (código, teste, build local), seguindo as regras do próprio
  repo; o que sai da máquina (push, deploy) ou precisa de acesso dela vira comando da fila.
- Recomendada (`recommended`) exige `basis`: o documento fundador (`MANIFESTO.md`, `ARCH.md` ou
  `README.md`) e o trecho que a sustentam. Sem isso, a decisão não traz recomendada; o `--check` avisa
  até as sessões abertas migrarem, e depois passa a recusar.
- A pessoa responde sempre pela fila; a sessão não usa a enquete nem o questionário da própria
  ferramenta de IA.
- Pergunta à pessoa é decisão da fila: se a sessão precisa de uma resposta, é na fila que ela
  responde. A sessão não pergunta no chat se deve levar algo para a sessão.
- A sessão age só nesta máquina: repo (inclusive `backlog/`, com os arquivos de sessão), `/tmp`
  e `~/.config`.

## Sessão de push e remoto

- Antes de escrever o arquivo da sessão de push, a sessão roda `git remote -v` no repo. O núcleo
  (`redemoinho`) vai para o GitHub por `gh`/HTTPS; a instância (`instance/`) tem remoto próprio no NAS,
  por SSH (`ARCH.md`). Não presumir o remoto.
- A chave SSH da pessoa tem passphrase e não há ssh-agent: nunca usar `BatchMode=yes` nem teste prévio
  de SSH que proíba pedir senha. O git/ssh pede a passphrase no terminal.
- Push e qualquer comando que a pessoa precisa rodar vão para a fila, não para o chat. Falha de
  tarefa: ler `backlog/sessoes.log` e o arquivo `saida=` da linha de erro antes de diagnosticar; sem a
  saída, dizer que a causa é hipótese.
- Dependência entre sessões (ex.: `ssh_config` e `chave_nas` antes do push) vai nomeada, com o
  arquivo de cada uma, na mensagem à pessoa e no próprio arquivo.

## Gatilho de decisão e de erro

- Quando a sessão escreve uma sessão, ela roda `redemoinho backlog --wait <sessão>` e é acordada
  quando ele termina. É um comando de shell comum: qualquer ferramenta o roda em segundo plano (ou em
  primeiro plano com `--timeout`, rearmando no `30`) e lê o código de saída. O comando não executa nada: lê a pasta da sessão a cada
  segundo e para no primeiro evento, imprimindo uma linha com a sessão e o motivo. A resposta gravada
  na tela e a tarefa que falha acordam a sessão na hora, sem a pessoa precisar dizer "pronto" nem
  colar o erro.
- Códigos de saída: `20` uma tarefa falhou depois do início da espera, inclusive a mesma tarefa falhando
  de novo (cada resultado novo no log é um evento; a falha que já existia ao armar é conhecida da sessão e
  não conta) (a linha traz o nome e o `saida=` do log), ou uma decisão respondida com uma opção de `bad`,
  enquanto ela estiver assim (a linha traz `key=valor`); `10` uma decisão
  foi respondida depois do início da espera (a linha traz `key=valor`); `0` tudo fechado: toda decisão
  respondida e toda tarefa não descartada com ok mais recente no log, verify incluído (tarefa
  `danger` não entra, como na tela); `30` o `--timeout` acabou (só existe se a sessão passou
  `--timeout`; sem ele a espera não expira); `40` a pessoa descartou a sessão (a linha diz "sessão
  descartada pela pessoa": a sessão para de esperar, não recria a sessão e diz isso numa linha);
  `2` uso errado (nenhuma sessão aberta, ou várias sem
  dizer a sessão); `1` o arquivo não pôde mais ser lido (a linha diz por quê).
- A sessão trata o aviso e rearma `--wait` enquanto houver sessão aberta. Resposta que chega com
  tarefa ainda travada (`after`) não vale e a sessão avisa.
- Ao acordar por `20`, a sessão lê o arquivo `saida=` da linha do log antes de diagnosticar; sem ele
  (copiadora `script` ausente), diz que a causa é hipótese. Tarefa `admin` ela não reexecuta: o
  conserto vai para a sessão.

## Por ferramenta

O contrato acima vale igual para toda ferramenta de sessão; aqui fica só como cada uma arma a espera e
lê o resultado. O texto de regra não cita ferramenta fora desta seção (`test_backlog_contract.py`).

- Claude Code: roda `redemoinho backlog --wait <sessão>` como comando de shell em segundo plano e é
  avisado quando ele termina; lê a linha impressa, o código de saída, `backlog/sessoes.log` e o
  arquivo `saida=` com a ferramenta de leitura de arquivo.
  `30`, rearma; nos outros códigos, lê o log e o arquivo `saida=` como qualquer arquivo do repo.
- Codex: primeiro plano com `--timeout`, rearma no `30`; lê o log e as decisões
  pelo shell, só leitura.
