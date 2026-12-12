# Decisões como estado

As decisões do arquiteto e as regras do harness têm fonte canônica nos arquivos JSONL desta pasta:
um nó por decisão, regra ou restrição. Fato de estado e pergunta em aberto ficam no arquivo morto,
salvo o que a pessoa já revisou. Os arquivos Markdown são documentação para pessoas, não fontes de
regras para LLMs. O `topic` é a chave de conflito: decisões sobre o mesmo assunto usam o mesmo `topic`.

## Peças

| caminho | o que é |
|---|---|
| `data/*.jsonl` | o estado canônico ativo, enxuto: princípio, regra e restrição |
| `archive/*.jsonl` | o que saiu do estado ativo; não é lido pelo validador nem pela tela |
| `reviews.jsonl` | a revisão da pessoa: aprovação ou reprovação com nota, uma linha por revisão |
| `../../ARCH.md` | entrada de arquitetura e segurança; o formato dos registros está neste documento |
| `tools/desktop/redemoinho-cli/src/decisions_validate.py` | o freio: schema, ids, pai, fonte e citação; e o relatório de leitura |
| `tools/desktop/redemoinho-cli/src/decisions_import.py` | ferramenta de importação das extrações para `data/` |
| `tests/test_decisions.py` | o teste que roda a validação no estado versionado |

## Domínios

O estado ativo tem seis arquivos. O arquivo é o domínio: é a unidade que se lê, revisa e injeta
numa sessão. Cada nó mora em um domínio só; na dúvida entre dois, vale o primeiro da lista que o
aceita, na ordem da tabela.

| arquivo | o que pertence | o que não pertence |
|---|---|---|
| `constitution.jsonl` | a constituição: princípio que vale para o projeto inteiro e raramente muda (a visão do MANIFESTO em forma de regra); só `principle` | caminho, ferramenta, comando, versão ou número: isso é lei ordinária de um domínio |
| `security.jsonl` | segredo e chave, privilégio (sudo e root), acesso e identidade, permissão da sessão, exposição de rede, modelo de ameaça, procedência e validação de entrada | organização de pastas, estilo ou fluxo da sessão, mesmo que citem segurança como motivo |
| `architecture.jsonl` | o desenho do repo e da rede que cruza camadas: dependência, dono único por efeito, definição e instância, deploy, CLI e extensões, linguagens, código, documentação e escrita | como a sessão de IA trabalha, regra de uma pasta só e aparência |
| `harness.jsonl` | como a sessão de IA trabalha com a pessoa: autonomia e quando perguntar, Fila e backlog, modelos, teste e validação pela IA, commit e contexto | o desenho do código (arquitetura) e o que é privilégio ou segredo (segurança) |
| `layers.jsonl` | regra que vale dentro de uma pasta de topo só (`apps`, `services`, `ansible`, `tools`, `dotfiles`, a oficina em `docs/workshop`), com `scope` `camada:<pasta>` | regra que cruza camadas e a marca |
| `brand.jsonl` | marca e tema: identidade visual, tokens, cor, tipografia, logos e o tema das superfícies (inclusive as cores da CLI) | validação de SVG e procedência de logo como defesa, que são segurança |

O prefixo do id é a origem do registro (`arch-`, `har-`, `sec-`, `layer-`, `svc-`), não o domínio:
um nó movido de arquivo mantém o id, e a revisão continua valendo se o texto não mudou. Nó novo usa
o prefixo do domínio em que nasce. O `topic` é a chave de conflito.

O `scope` diz onde a regra se aplica e acompanha o domínio (`manifesto` na constituição,
`seguranca`, `arch`, `harness`, `camada:<pasta>` e `camada:brand`). Os valores `readme` e `outro`
são origem antiga e só aparecem em nó já aprovado; mudam quando a pessoa editar o nó.

## Níveis

O nível é o `kind`, do mais alto para o mais baixo:

1. `principle` na constituição: o porquê, sem caso concreto. Poucos e estáveis.
2. `principle` num domínio: a forma do princípio naquele assunto.
3. `rule`: o que se faz, já com nome de pasta, comando ou ferramenta.
4. `constraint`: o limite concreto, de preferência com freio em código (`enforced_by`).

O `parent` liga o nível de baixo ao de cima e pode cruzar arquivos: uma regra de domínio pode
pender de um princípio da constituição. Casuística (um caso, um disco, um número de contexto) não é
decisão; se ela se repete, sobe como regra ou princípio e o caso vai para `archive/`.

## Estado enxuto

O estado ativo guarda princípio, regra e restrição. Fato, pergunta, duplicata, casuística e o que
outra decisão tornou obsoleto vão para `archive/`, salvo o que a pessoa já revisou ou o que tem
freio em código. Nada sai sem rastro: o nó arquivado leva o campo `archived` com `reason`,
`merged_into` (o id que o absorveu, quando é duplicata) e `reviewed` (a última revisão dele). O nó
que absorveu outros lista os ids antigos em `merged_from`, que não entra no `fingerprint`. A tela
de revisão lê só `data/`; o arquivo morto serve para consulta e restauração.

Na tela, ↑↓ escolhe o campo e Enter edita; o JSONL canônico é gravado só se o estado inteiro passar
no validador, e a linha volta se não passar. A revisão (aprovar/reprovar) continua no ledger.

`reviews.jsonl` fica fora de `data/` porque `data/` é lido como decisão. Cada linha é um objeto só
com `decision`, `verdict` (`approved` ou `rejected`), `note` e `fingerprint`; a última linha de uma
decisão vale, e o `fingerprint` guarda a decisão que foi revista: se o texto mudar, a revisão fica
desatualizada e a tela pede de novo. O `fingerprint` cobre o sentido (`id`, `topic`, `kind`,
`status`, `strength`, `text`, `enforced_by` e `contradicts_hint`), não o lugar: mudar só o `parent`
ou o arquivo (e com ele o `scope`) não desatualiza a revisão. O hash antigo também cobria pai e
escopo; o ledger foi migrado uma vez, reescrevendo só o `fingerprint` de cada linha a partir da versão
do registro que a pessoa viu (`decisions.migrate_review_rows`), sem veredito novo nem perdido. Reprovar exige nota; aprovar não. A tela e o comando são
`redemoinho decisions review`.

## Reprovada não é regra

Decisão cuja última revisão é `rejected` continua no estado, inerte: ela não vale como regra para
agente, mesmo depois de editada, até a pessoa aprovar de novo. O contexto para agente
(`redemoinho decisions context`), o resumo do harness (`digest`), `topic` e `open` deixam a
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
