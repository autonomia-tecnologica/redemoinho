# Decisões como estado

As decisões do arquiteto e as regras do harness têm fonte canônica nos arquivos JSONL desta pasta:
um nó por decisão, em três níveis (constituição, regra geral e lei). O que não é decisão fica no
arquivo morto, com o motivo e o destino. O critério do corte está em [`calibration.md`](calibration.md).
Os arquivos Markdown são documentação para pessoas, não fontes de
regras para LLMs. O `topic` é a chave de conflito: decisões sobre o mesmo assunto usam o mesmo `topic`.

## Peças

| caminho | o que é |
|---|---|
| `data/*.jsonl` | o estado canônico ativo, enxuto: princípio, regra e restrição |
| `archive/*.jsonl` | o que saiu do estado ativo; não é lido pelo validador nem pela tela |
| `endorsements.jsonl` | o selo do idealizador: os textos que ele aprovou; informa e não decide |
| `instance/decisions/reviews.jsonl` | a revisão do arquiteto, na instância: aprovação ou reprovação com nota |
| `../../ARCH.md` | entrada de arquitetura e segurança; o formato dos registros está neste documento |
| `tools/desktop/redemoinho-cli/redemoinho_cli/features/decisions/validate.py` | o freio: schema, ids, pai, fonte e citação; e o relatório de leitura |
| `tools/desktop/redemoinho-cli/redemoinho_cli/features/decisions/importer.py` | ferramenta de importação das extrações para `data/` |
| `tests/test_decisions.py` | o teste que roda a validação no estado versionado |

## Domínios

O estado ativo tem seis arquivos. O arquivo é o domínio: é a unidade que se lê, revisa e injeta
numa sessão. Cada nó mora em um domínio só; na dúvida entre dois, vale o primeiro da lista que o
aceita, na ordem da tabela.

| arquivo | o que pertence | o que não pertence |
|---|---|---|
| `constitution.jsonl` | a constituição: princípio que vale para o projeto inteiro, raramente muda e continua valendo se amanhã não existir IA; só `principle`, sempre raiz | caminho, ferramenta, comando, versão, número ou orientação de IA |
| `security.jsonl` | segredo e chave, privilégio (sudo e root), acesso e identidade, permissão da sessão, exposição de rede, modelo de ameaça, procedência e validação de entrada | organização de pastas, estilo ou fluxo da sessão, mesmo que citem segurança como motivo |
| `architecture.jsonl` | o desenho do repo e da rede que cruza pastas: dependência, dono único por efeito, definição e instância, deploy, CLI e extensões, linguagens, código, documentação e escrita | como a sessão de IA trabalha, regra de uma pasta só e aparência |
| `harness.jsonl` | a parte de IA, separada do projeto: os princípios de IA (custo, abstração delegada, código pela IA, acesso, interação estruturada, viés) e como a sessão trabalha com a pessoa (Fila e backlog, modelos, teste e validação pela IA, commit e contexto) | o desenho do código (arquitetura) e o que é privilégio ou segredo (segurança) |
| `layers.jsonl` | regra que vale dentro de uma pasta de topo só (`apps`, `services`, `ansible`, `tools`, `dotfiles`, a oficina em `docs/workshop`), com `scope` `folder:<pasta>` | regra que cruza pastas e a marca |
| `brand.jsonl` | marca e tema: identidade visual, tokens, cor, tipografia, logos e o tema das superfícies (inclusive as cores da CLI) | validação de SVG e procedência de logo como defesa, que são segurança |

O prefixo do id é a origem do registro (`arch-`, `har-`, `sec-`, `layer-`, `svc-`), não o domínio:
um nó movido de arquivo mantém o id, e a revisão continua valendo se o texto não mudou. Nó novo usa
o prefixo do domínio em que nasce. O `topic` é a chave de conflito.

O `scope` diz onde a regra se aplica e acompanha o domínio (`manifesto` na constituição,
`security`, `arch`, `harness`, `folder:<pasta>` e `folder:brand`). Os valores `readme` e `outro`
são origem antiga e só aparecem em nó já aprovado; mudam quando a pessoa editar o nó.

## Níveis

O nível sai do `kind` e do arquivo, do mais alto para o mais baixo:

1. **Constituição**: `principle` em `constitution.jsonl`. Um princípio do projeto inteiro, sem citar
   arquivo, ferramenta, comando ou número.
2. **Regra geral**: `principle` num domínio. Mais explícita que o princípio, sem dizer com o quê.
3. **Lei**: `rule` ou `constraint`. A escolha concreta, que poderia ter sido outra; aqui se citam
   nomes. `constraint` é a lei que é um limite, de preferência com freio em código (`enforced_by`).

Na parte de IA (`harness.jsonl`), o `principle` sem pai é um **princípio de IA**, a raiz da parte
separada; o resto segue os mesmos níveis.

O `parent` liga cada linha à de cima, e a linha precisa sair logicamente dela. Ele pode cruzar
arquivos (uma lei de um domínio pende de uma regra geral de outro ou da constituição), com duas
travas no validador: a constituição só tem raízes, e nenhum nó fora de `harness.jsonl` pende de um
nó da parte de IA, para o projeto continuar de pé se ela for apagada. Todo nó ativo sobe até um
princípio da constituição ou da parte de IA (o teste `tests/test_decisions.py` confere).

## Estado enxuto

O estado ativo guarda só decisão. O que não é decisão (como foi feito, a lista que é código, a
descrição que é documentação), a duplicata e o que outra decisão tornou obsoleto vão para
`archive/`; o plano futuro vai para o backlog. Nada sai sem rastro: o nó arquivado leva o campo `archived` com `reason`,
`merged_into` (o id que o absorveu, quando é duplicata) e `reviewed` (a última revisão dele). O nó
que absorveu outros lista os ids antigos em `merged_from`, que não entra no `fingerprint`. A tela
de revisão lê só `data/`; o arquivo morto serve para consulta e restauração.

## Revisão como legislador

`redemoinho decisions review` revisa de cima para baixo, um nível por vez: primeiro a constituição
inteira, depois as regras gerais, depois as leis do projeto; a parte de IA vem depois, marcada como
separada do projeto, com os mesmos três níveis. A primeira tela lista os níveis, cada um com
quantas linhas faltam; Enter abre o nível, com o texto de cada linha em primeiro lugar, o nível, o
estado nas cores da CLI e o id discreto no fim. Enter abre o item: acima dele aparecem, só como
contexto, as linhas de onde ele descende (princípio, regra geral), cada uma com o seu estado, e um
aviso quando a linha de cima está pendente, alterada ou reprovada. `a` aprova e `r` reprova com
nota, um item por vez; ←→ anda no mesmo nível. `--plain` imprime a mesma ordem e a mesma hierarquia.

No item, ↑↓ escolhe o campo e Enter edita; o JSONL canônico é gravado só se o estado inteiro passar
no validador, e a linha volta se não passar. A revisão (aprovar/reprovar) continua no ledger.

A revisão fica na instância porque cada arquiteto aprova as próprias regras. Ao lado dela,
`instance/decisions/config.json` tem duas chaves, desligadas quando o arquivo não existe:
`idealizer` (aprovar também grava o selo público) e `require_approval` (a IA só recebe o que foi
aprovado; desligada enquanto a revisão está no começo).

`reviews.jsonl` fica fora de `data/` porque `data/` é lido como decisão. Cada linha é um objeto só
com `decision`, `verdict` (`approved` ou `rejected`), `note` e `fingerprint`; a última linha de uma
decisão vale, e o `fingerprint` guarda a decisão que foi revista: se o texto mudar, a revisão fica
desatualizada e a tela pede de novo. O `fingerprint` cobre o sentido (`id`, `topic`, `kind`,
`status`, `strength`, `text`, `enforced_by` e `contradicts_hint`), não o lugar: mudar só o `parent`
ou o arquivo (e com ele o `scope`) não desatualiza a revisão. O hash antigo também cobria pai e
escopo; o ledger foi migrado uma vez, reescrevendo só o `fingerprint` de cada linha a partir da versão
do registro que a pessoa viu (`decisions.migrate_review_rows`), sem veredito novo nem perdido. Reprovar exige nota; aprovar não. A tela e o comando são
`redemoinho decisions review`.

## O que entra no contexto do agente

`redemoinho decisions context` não entrega o estado inteiro. Dois campos opcionais do nó controlam
isso, e nenhum deles muda o `fingerprint` da revisão:

- `inject: false`: um freio em código já garante a regra inteira, e ela não é injetada.
- `paths`: lista de padrões de arquivo. A regra só entra com `context --paths <arquivos>` quando um
  dos arquivos casa com um padrão.

`context --all` entrega tudo o que vale. Princípio é sempre injetado. Regra de segurança só sai do contexto com freio completo conferido, ou\nfica presa à pasta quando trata de um processo dela.

## Reprovada não é regra

Decisão cuja última revisão é `rejected` continua no estado, inerte: ela não vale como regra para
agente, mesmo depois de editada, até a pessoa aprovar de novo. O contexto para agente
(`redemoinho decisions context`), `topic` e `open` deixam a
reprovada de fora, e `summary` só lista o id dela. A nota da reprovação é requisito para quem
reescrever o nó.

## Como usar

```sh
redemoinho decisions check                 # sai 1 se o estado tiver erro
redemoinho decisions context               # o estado vigente para agente, sem as reprovadas
redemoinho decisions context security      # só um domínio
redemoinho decisions open                  # abertas prontas para o arquiteto decidir
redemoinho decisions topic quem-roda-sudo  # o que está vigente sobre um assunto
redemoinho decisions summary               # contagens, conflitos, contradições e freios
redemoinho decisions review                # a tela de revisão
redemoinho decisions review --plain --all  # o mesmo estado em texto
```

Agentes leem o estado vigente com `redemoinho decisions context` antes de trabalhar, não os arquivos
JSONL crus, porque o JSONL cru ainda traz as reprovadas; `topic` é uma consulta pontual, não um
substituto do estado completo. `summary` agrupa tópicos repetidos para revisão de possíveis
conflitos. O relatório completo sai com `redemoinho decisions report`. Decisão nova entra primeiro no
JSONL; documentos em Markdown são atualizados só para facilitar a leitura humana.

## Limites

- `source.lines` identifica o registro canônico quando `source.file` aponta para o próprio JSONL.
