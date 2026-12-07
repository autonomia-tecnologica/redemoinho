# Decisões como estado

As decisões do arquiteto e as regras do harness têm fonte canônica nos arquivos JSONL desta pasta:
um nó por decisão, regra, restrição, fato de estado ou pergunta em aberto. Os arquivos Markdown são
documentação para pessoas, não fontes de regras para LLMs. O `topic` é a chave de conflito:
decisões sobre o mesmo assunto usam o mesmo `topic`.

## Peças

| caminho | o que é |
|---|---|
| `data/*.jsonl` | o estado canônico das decisões e regras |
| `../../ARCH.md` | explicação humana do formato e do fluxo |
| `tools/decisions/validate.py` | o freio: schema, ids, pai, fonte e citação; e o relatório de leitura |
| `tools/decisions/import.py` | ferramenta de importação das extrações para `data/` |
| `tests/test_decisions.py` | o teste que roda a validação no estado versionado |

## Como usar

```sh
python3 tools/decisions/validate.py --check                 # sai 1 se o estado tiver erro
python3 tools/decisions/validate.py --open                  # abertas prontas para o arquiteto decidir
python3 tools/decisions/validate.py --topic quem-roda-sudo  # o que está vigente sobre um assunto
python3 tools/decisions/validate.py --summary               # contagens, conflitos, contradições e freios
```

Agentes leem todos os arquivos JSONL antes de trabalhar; `--topic` é uma consulta pontual, não um
substituto do estado completo. `--summary` agrupa tópicos repetidos para revisão de possíveis
conflitos. O relatório completo sai com `--report`. Decisão nova entra primeiro no JSONL; documentos
em Markdown são atualizados só para facilitar a leitura humana.

## Limites

- `source.lines` identifica o registro canônico quando `source.file` aponta para o próprio JSONL.
