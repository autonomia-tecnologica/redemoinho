# Decisões como estado

As decisões do arquiteto e as regras do harness hoje estão em Markdown (`MANIFESTO.md`,
`ARCH.md`, `SECURITY.md`, `README.md`, `docs/harness/HARNESS.md`, `docs/DECISIONS.md` e os
documentos de camada). Esta pasta guarda a **extração estruturada** delas: um nó JSONL por
decisão, regra, restrição, fato de estado ou pergunta em aberto.

A extração é o primeiro passo do item 450 do backlog. Até o resolvedor e a projeção dos
documentos existirem, o Markdown continua sendo a fonte; o JSONL é o candidato que o arquiteto
revisa. O `topic` é a chave de conflito: duas decisões sobre o mesmo assunto, em documentos
diferentes, usam o mesmo `topic`.

## Peças

| caminho | o que é |
|---|---|
| `data/*.jsonl` | o estado, um arquivo por origem (raiz, regras, camadas, ARCH, SECURITY, HARNESS, etc.) |
| `SCHEMA.md` | o contrato de cada nó |
| `tools/decisoes/validar.py` | o freio: schema, ids, pai, fonte e citação; e o relatório de leitura |
| `tools/decisoes/importar.py` | copia a extração privada (`backlog/estrutura-450/`) para `data/`, normalizando a fonte |
| `tests/test_decisoes.py` | o teste que roda a validação no estado versionado |

## Como usar

```sh
python3 tools/decisoes/validar.py --check                 # sai 1 se o estado tiver erro
python3 tools/decisoes/validar.py --open                  # abertas prontas para o arquiteto decidir
python3 tools/decisoes/validar.py --topic quem-roda-sudo  # o que está vigente sobre um assunto
python3 tools/decisoes/validar.py --summary               # contagens, conflitos, contradições e freios
```

O relatório completo (com a árvore por documento) sai com `--report`. Os avisos de citação não
literal não reprovam: o Markdown reflui linha e muda backtick, então a conferência normaliza o
texto.

## Limites

- Nó cuja fonte não está no git fica fora: `NOTAS-DO-DONO.md` e `ROADMAP.md` são locais do dono.
  Eles continuam na extração privada e no relatório da sessão, mas não no estado público.
- O `source.lines` acompanha o documento no momento da extração; mudança no Markdown pede nova
  extração daquele arquivo.
