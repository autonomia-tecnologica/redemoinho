# Backlog: mecânica

Detalhe do que o `HARNESS.md` resume em uma linha. O formato e as decisões de rotina estão lá; aqui
fica a mecânica que precisa de contexto.

## Formato

- Título do item: `### N. Título curto`, em pt-BR.
- Depois do título, `- Descrição: <uma linha>` e `- Categoria: <Segurança|HARNESS.md|Arquitetura>` são
  obrigatórios em item novo; `redemoinho backlog check` reprova a falta de qualquer um.
- Item antigo sem `Descrição:` usa `Pedido`, `Escopo`, `Contexto`, `Aceite` ou o título, sem quebrar.
- Exemplo: `### 12. Tarefa curta` + `- Descrição: o que falta.` + `- Categoria: Arquitetura`.
- Em `A refinar`, o item pode trazer `Contexto (data)` e `Falta decidir:`.
- `Suposições:` (item refinado): o que a sessão assumiu no refinamento e por quê, uma linha por
  suposição; `nenhuma` se não assumiu nada. A pessoa veta por exceção; o veto vira `Decidido` do item.

## Prioridade

- Campo `Prioridade: P0|P1|P2|P3`; item sem o campo, ou com valor inválido, vale `P2`.
- `P0`: bloqueia o objetivo atual ou é risco de segurança/dado. `P1`: próximo passo do plano. `P2`:
  melhoria ou dívida sem bloquear. `P3`: ideia, algum dia.
- Prioridade e ordem são da IA: ela define, reordena quando o plano muda e não pergunta prioridade.
- Quando a pessoa pede só para cadastrar no backlog, a sessão sugere a prioridade; a pessoa veta.
- A pessoa pode priorizar algo por cima; o `Decidido` dela vence a prioridade e a ordem da IA.
- A ordem é estável: `P0` antes de `P1`, `P2`, `P3`; dentro da mesma prioridade vale a ordem atual
  (impacto e posição no arquivo).
- Prioridade não vence dependência: item bloqueado continua bloqueado, mesmo em `P0`.

## Questionário único do refinamento

- Entra só o que a pessoa sabe e a sessão não sabe (fato do domínio, não escolha de desenho). Escolha
  que a sessão pode tomar vai para `Suposições:`.
- Uma enquete só, na abertura do refinamento, com até 4 perguntas; cada uma com opções objetivas,
  recomendada primeiro.
- Nunca gotejado: nenhuma pergunta depois da abertura, nem em lote posterior.
- Mais de 4 fatos: as 4 de maior custo de errar vão na enquete; o resto vai para `Suposições:` com o
  padrão recomendado.
- A resposta vai para o `Decidido` do item antes do próximo passo; o item não espera a enquete para
  ser salvo com o que se sabe.

## Arquivo de decisões da pessoa

- Decisão da pessoa mora no `ARCH.md` do repo, seção `## Decisões do arquiteto`: é versionada e vale
  como regra do repo. Fora dele fica só atalho: `decisions` no `config.yaml` aponta para o `ARCH.md`,
  ou um symlink para ele.
- Uma linha por decisão, nesta ordem: `- <regra> · <AAAA-MM-DD> · <escopo>`, em que o escopo é `geral`
  ou o nome do repo. Exemplo: `- Usar o padrão recomendado em nome de branch · 2026-11-23 · geral`.
- Só entra decisão da pessoa que valha além do item; o que vale só para o item fica no `Decidido` dele.
- Pedido novo do arquiteto que conflite com seção do `ARCH.md` é avisado antes de executar.

## Ciclo

- `A refinar` → `Refinadas` → despacho → `Estado` → conferência e fecho.
- Refinar fecha o escopo; despachar implementa. São passos separados.

## Decisão grande ou pequena

- Pela divisão arquiteta × IA: grande é da pessoa (arquiteta); implementação é da IA.
- Grande (pergunta à pessoa, em enquete): o que toca `ARCH.md` (regra dura de desenho, que mora lá) ou
  quebra o harness; irreversível ou externo: push, apagar dado, ação em repo alheio.
- `a lista de pendencias` é controle do agente: não é lugar de regra dura. Decisão que não conflita com `ARCH.md`
  nem com o harness é da sessão.
- Pequena: a sessão escolhe o padrão recomendado e registra no item ou no commit:
  `Decidido (pela sessão, por padrão): <decisão>, <motivo curto>`. A pessoa veta no PR.

## Status

- Campo `Status` do item: `ready`, `blocked` ou `done`. Só `ready` despacha.
- `blocked: decisão X` quando depende de decisão grande; a sessão pergunta em enquete. Respondida a
  decisão, o item vai para `ready` (o `Decidido` registra a resposta).
- `done` é transitório: o item sai do `a lista de pendencias` na hora de fechar.

## Refinamento em lote

- Refinamento vale para tudo de `A refinar`, numa rodada só.
- Cada item sai com `Caminhos`, `Depende de`, `Aceite`, `Validação` e `Suposições:`, decidindo pelo padrão.
- Só o item com decisão grande fica em `A refinar`, com `Falta decidir:` e as perguntas no questionário
  único da abertura (ver acima).

## Só a pessoa edita

- Repo que a sessão não é dona e o cofre de segredos não viram item de backlog.
- A sessão entrega o comando ou patch numa pendência (`/tmp/pendencia-<sessao>.sh`, ver `pendencias.md`)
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
