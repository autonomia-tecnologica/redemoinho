# Backlog: mecânica

Detalhe do que o `HARNESS.md` resume em uma linha. O formato e as decisões de rotina estão lá; aqui
fica a mecânica que precisa de contexto.

## Formato

- Título do item: `### N. Título curto` (ou `#### N.` dentro de um grupo `### P0`), em pt-BR.
- O topo do arquivo declara `Formato: 2` e `Próximo id: N`. No formato 2, todo item leva:
  - `Descrição:` uma linha do que está pendente;
  - `Categoria:` o freio do harness (`Segurança`, `HARNESS.md` ou `Arquitetura`);
  - `Tipo:` `bug`, `feature`, `chore`, `arquitetura`, `segurança` ou `doc`;
  - `Pilar:` `segurança`, `arquitetura`, `harness`, `documentação` ou `nenhum`; item de pilar é `P0`
    e todo `P0` tem pilar;
  - `Prioridade:` `P0` a `P3`.
- Opcionais: `Tamanho:` (`P`, `M` ou `G`), `Sessão:` (o slug da sessão que está com o item; ausente é
  livre), `Épico:` (id do item que agrupa este), `Rótulos:` (lista curta separada por vírgula),
  `Status`, `Depende de`, `Caminhos`, `Aceite`, `Validação`, `Suposições`, `Decidido`, `Falta decidir`,
  `Estado`.
- Nada de data no item: quando e por quê é o commit.
- `redemoinho backlog check` reprova campo obrigatório ausente ou valor fora da lista. Backlog sem
  `Formato: 2` (o de outro repo, por exemplo) é conferido só pelo formato antigo: título, `Descrição` e
  `Categoria`; item antigo sem `Descrição:` usa `Pedido`, `Escopo`, `Contexto`, `Aceite` ou o título.
- `Suposições:` (item refinado): o que a sessão assumiu no refinamento e por quê, uma linha por
  suposição; `nenhuma` se não assumiu nada. A pessoa veta por exceção; o veto vira `Decidido` do item.

## Escrita pela CLI e coordenação entre sessões

- Várias sessões, de qualquer ferramenta, mexem no mesmo backlog ao mesmo tempo. Por isso a sessão
  não edita o `BACKLOG.md` à mão: usa `redemoinho backlog add "Título" Campo=valor ...` (o id vem do
  `Próximo id`, atribuído pelo código), `set N Campo valor`, `take N`, `release N` e `done N`.
- Cada escrita trava o arquivo (flock na pasta de sessões do repo), relê sob a trava, grava por
  troca atômica e anota uma linha em `backlog.log` na mesma pasta. Se o arquivo mudou à mão no meio,
  nada é gravado e a sessão roda de novo.
- A sessão diz quem é com `--session <slug>` (ou `REDEMOINHO_SESSION`), o mesmo slug do arquivo de sessão.
- Antes de começar um item, a sessão o reserva com `take N`; item com `Sessão:` de outra sessão não é
  pego, mudado nem fechado sem combinar (`--force` só quando a outra sessão acabou de vez). Ao parar
  sem terminar, `release N`; ao entregar, `done N`.
- Edição grande de texto (refinamento de várias linhas) segue pela CLI, campo a campo; o que não cabe
  em um campo vira item novo.

## Prioridade

- Campo `Prioridade: P0|P1|P2|P3`; item sem o campo, ou com valor inválido, vale `P2`.
- Quatro pilares, prioridade permanente do dono, nessa ordem: 1) segurança, 2) arquitetura,
  3) harness, 4) documentação. O resto vem depois, sempre.
- `P0`: o objetivo do item é um dos quatro pilares (inclusive risco de dado, que é segurança); tocar um pilar de passagem não basta. `P1`:
  próximo passo do plano ou bloqueia o objetivo atual, fora dos pilares. `P2`: melhoria ou dívida sem
  bloquear. `P3`: ideia, algum dia.
- Dentro de `P0`, a ordem segue o pilar: primeiro os itens de segurança, depois arquitetura, harness e
  documentação. Item que toca mais de um pilar fica na posição do pilar mais alto. Dentro do mesmo
  pilar vale a ordem de ataque da IA.
- Prioridade e ordem são da IA: ela define, reordena quando o plano muda e não pergunta prioridade;
  a regra dos pilares não é ela que muda.
- Quando a pessoa pede só para cadastrar no backlog, a sessão sugere a prioridade; a pessoa veta.
- A pessoa pode priorizar algo por cima; o `Decidido` dela vence a prioridade e a ordem da IA.
- A ordem é estável: `P0` antes de `P1`, `P2`, `P3`; dentro da mesma prioridade vale a ordem atual
  (impacto e posição no arquivo).
- Prioridade não vence dependência: item bloqueado continua bloqueado, mesmo em `P0`.

## Questionário único do refinamento

- Entra só o que a pessoa sabe e a sessão não sabe (fato do domínio, não escolha de desenho). Escolha
  que a sessão pode tomar vai para `Suposições:`.
- Um conjunto só de decisões na fila, na abertura do refinamento, com até 4 perguntas; cada uma com opções objetivas,
  recomendada primeiro.
- Nunca gotejado: nenhuma pergunta depois da abertura, nem em lote posterior.
- Mais de 4 fatos: as 4 de maior custo de errar vão para a fila; o resto vai para `Suposições:`
  com o padrão recomendado.
- A resposta vai para o `Decidido` do item antes do próximo passo; o item não espera a resposta para
  ser salvo com o que se sabe.

## Arquivo de decisões da pessoa

- Decisões e regras arquiteturais vivem em `docs/decisoes/data/*.jsonl`, um registro por linha; esse
  é o estado canônico versionado. `ARCH.md` explica a arquitetura e aponta para o estado, sem manter
  uma cópia de decisões.
- Cada decisão tem `topic` estável, estado, texto e evidência conforme `docs/decisoes/SCHEMA.md`.
  Alterações de decisão são registradas como novos eventos no JSONL, sem sobrescrever o histórico.
- Só entra decisão da pessoa que valha além do item; o que vale só para o item fica no `Decidido` dele.
- Antes de implementar, consulte o estado vigente com `redemoinho decisoes --topic <topic>` (ou
  `python3 tools/decisoes/validar.py --topic <topic>` enquanto a CLI não oferece o comando).

## Ciclo

- `A refinar` → `Refinadas` → despacho → `Estado` → conferência e fecho.
- Refinar fecha o escopo; despachar implementa. São passos separados.

## Decisão grande ou pequena

- Pela divisão arquiteta × IA: grande é da pessoa (arquiteta); implementação é da IA.
- Grande (pergunta à pessoa, como decisão na fila): segurança; o que toca `ARCH.md` (regra dura de
  desenho, que mora lá) ou quebra o harness; irreversível ou externo: push, apagar dado, ação em repo alheio.
- `BACKLOG.md` é controle do agente: não é lugar de regra dura. Decisão que não conflita com `ARCH.md`
  nem com o harness é da sessão.
- Pequena: a sessão escolhe o padrão recomendado e registra no item ou no commit:
  `Decidido (pela sessão, por padrão): <decisão>, <motivo curto>`. A pessoa veta no PR.

## Status

- Campo `Status` do item: `ready`, `blocked` ou `done`. Só `ready` despacha.
- `blocked: decisão X` quando depende de decisão grande; a sessão escreve a decisão na fila. Respondida a
  decisão, o item vai para `ready` (o `Decidido` registra a resposta).
- `done` é transitório: o item sai do `BACKLOG.md` na hora de fechar (`redemoinho backlog done N`).
- Em andamento não é status: é a reserva `Sessão:` (`take`), que a tela mostra como "em andamento".

## Refinamento em lote

- Refinamento vale para tudo de `A refinar`, numa rodada só.
- Cada item sai com `Caminhos`, `Depende de`, `Aceite`, `Validação` e `Suposições:`, decidindo pelo padrão.
- Só o item com decisão grande fica em `A refinar`, com `Falta decidir:` e as perguntas no questionário
  único da abertura (ver acima).

## Só a pessoa edita

- Repo que a sessão não é dona e o cofre de segredos não viram item de backlog.
- A sessão entrega o comando ou patch num arquivo de sessão (`backlog/sessao-<slug>.json`, ver `sessoes.md`)
  e segue o que não depende dele.

## Depende de

- Lista de ids separados por vírgula e espaço, ou `nenhum`.
- Bloqueado: algum id listado ainda existe no arquivo. Id ausente conta como cumprido.
- Id maior ou igual ao `Próximo id` é provável erro de digitação.
- Ciclo, inclusive autodependência, é erro de formato: os itens do ciclo ficam bloqueados até alguém
  desfazer.

## Bloqueio

- Item bloqueado não é despachado, mesmo em `Refinadas`.
- Quem despacha confere os ids no arquivo, não só o `Depende de` do item.
- Não se edita o item bloqueado quando a dependência fecha: o id entregue sai do arquivo e ele volta
  a ser despachável.

## Fio da meada

- O item é a memória da fatia: leia antes de perguntar, para não repetir o que já andou.
- O que ficou em aberto fica no item, para a próxima sessão continuar do ponto; o que fechou sai.
- Regra que virou regra mora no harness, não no item.

## Estado

- Vazio até haver entrega.
