# Decisões como estado

As decisões do arquiteto e as regras do harness têm fonte canônica nos arquivos JSONL desta pasta:
um nó por decisão, regra, restrição, fato de estado ou pergunta em aberto. Markdown pode explicar
o funcionamento do projeto, mas não duplica nem substitui uma decisão. O `topic` é a chave de
conflito: decisões sobre o mesmo assunto usam o mesmo `topic`.

## Peças

| caminho | o que é |
|---|---|
| `data/*.jsonl` | o estado canônico das decisões e regras |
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

O relatório completo sai com `--report`. As fontes legadas continuam como referência histórica;
decisões novas apontam para o próprio registro JSONL.

## Limites

- Nó cuja fonte não está no git fica fora: `NOTAS-DO-DONO.md` e `ROADMAP.md` são locais do dono.
  Eles continuam na extração privada e no relatório da sessão, mas não no estado público.
- O `source.lines` identifica o registro canônico quando `source.file` aponta para o próprio JSONL.
