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
| `../../ARCH.md` | explicação humana do formato e do fluxo |
| `tools/decisions/validate.py` | o freio: schema, ids, pai, fonte e citação; e o relatório de leitura |
| `tools/decisions/import.py` | ferramenta de importação das extrações para `data/` |
| `tests/test_decisions.py` | o teste que roda a validação no estado versionado |

## Arquivos e prefixos

O prefixo do id é a origem do registro, não uma regra de conflito. O `topic` é a chave de conflito.

| arquivo | prefixo | o que é |
|---|---|---|
| `architecture.jsonl` | `arch-` | desenho do repo: princípio, camada, dependência e contrato |
| `harness.jsonl` | `har-` | regras do harness e do ambiente de sessão |
| `security.jsonl` | `sec-` | segurança, identidade e modelo de ameaça |
| `services.jsonl` | `svc-` | stacks e serviços; no ativo só princípio, restrição ou freio |
| `layers.jsonl` | `layer-` | decisões das camadas; as duas extrações foram fundidas aqui |
| `documentation.jsonl` | `doc-` | documentação e desenvolvimento |
| `root.jsonl` | `root-` | projeções do `MANIFESTO.md` e do `README.md` |
| `rules.jsonl` | `rule-` | regras operacionais extraídas do `HARNESS.md` |
| `brand.jsonl` | `brand-` | identidade visual |
| `decisions.jsonl` | `dec-` | decisões narrativas antigas |

## Estado enxuto

O estado ativo guarda princípio, regra e restrição. Fato e pergunta vão para `archive/`, salvo o que
a pessoa já revisou. Fora do núcleo (`architecture`, `harness`, `security` e `brand`), só entra nó
que seja princípio ou tenha `enforced_by`. A tela de revisão lê só `data/`; o arquivo morto serve
para consulta e restauração.

Na tela, ↑↓ escolhe o campo e Enter edita; o JSONL canônico é gravado só se o estado inteiro passar
no validador, e a linha volta se não passar. A revisão (aprovar/reprovar) continua no ledger.

`reviews.jsonl` fica fora de `data/` porque `data/` é lido como decisão. Cada linha é um objeto só
com `decision`, `verdict` (`approved` ou `rejected`), `note` e `fingerprint`; a última linha de uma
decisão vale, e o `fingerprint` guarda a decisão que foi revista: se o texto mudar, a revisão fica
desatualizada e a tela pede de novo. Reprovar exige nota; aprovar não. A tela e o comando são
`redemoinho decisions review`.

## Como usar

```sh
python3 tools/decisions/validate.py --check                 # sai 1 se o estado tiver erro
python3 tools/decisions/validate.py --open                  # abertas prontas para o arquiteto decidir
python3 tools/decisions/validate.py --topic quem-roda-sudo  # o que está vigente sobre um assunto
python3 tools/decisions/validate.py --summary               # contagens, conflitos, contradições e freios
redemoinho decisions review                                 # a tela de revisão
redemoinho decisions review --plain --all                   # o mesmo estado em texto
```

Agentes leem todos os arquivos JSONL antes de trabalhar; `--topic` é uma consulta pontual, não um
substituto do estado completo. `--summary` agrupa tópicos repetidos para revisão de possíveis
conflitos. O relatório completo sai com `--report`. Decisão nova entra primeiro no JSONL; documentos
em Markdown são atualizados só para facilitar a leitura humana.

## Limites

- `source.lines` identifica o registro canônico quando `source.file` aponta para o próprio JSONL.
