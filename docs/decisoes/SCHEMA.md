# Esquema do estado de decisões

Uma linha JSON por nó, num arquivo `.jsonl`, em `docs/decisoes/data/`. Todos os campos são
obrigatórios; use `null` quando não se aplica.

| campo | valor |
|---|---|
| `id` | `<prefixo>-<NNN>`, três dígitos, sequencial no arquivo (ex.: `arq-001`) |
| `topic` | slug kebab-case **estável** do assunto; é a chave de detecção de conflito. Duas decisões sobre o mesmo assunto, mesmo em documentos diferentes, usam o mesmo `topic` |
| `scope` | `manifesto`, `readme`, `arch`, `seguranca`, `harness`, `outro` ou `camada:<nome>` |
| `kind` | `principle` (valor/porquê), `rule` (regra operacional), `constraint` (proibição/limite duro), `fact` (descreve o estado, não decide), `question` (pergunta em aberto) |
| `status` | `decided` ou `open`; `question` é sempre `open` e `open` é sempre `question` |
| `strength` | `hard` (deve/nunca/proibido/único), `soft` (recomenda/prefere/padrão); `null` para `fact` e `question` |
| `text` | a decisão em uma frase própria, afirmativa e autocontida, em pt-BR |
| `quote` | trecho literal curto (até 200 caracteres) que sustenta a decisão, ou `null` |
| `source` | `{"file": caminho relativo ao repo, "lines": "inicio-fim"}` em linhas 1-based |
| `parent` | `id` de outro nó do mesmo arquivo mais geral do qual este decorre, ou `null` |
| `enforced_by` | caminho de teste, hook, `enforced.yaml` ou código que o texto cita como freio, ou `null` |
| `contradicts_hint` | uma frase quando o nó tensiona ou contradiz outro documento; senão `null` |

O `topic` é a chave de conflito; o `parent` amarra a árvore dentro do mesmo arquivo. A
validação determinística mora em `tools/decisoes/validar.py`; a citação literal é conferida ali
(aviso, não erro, para não reprovar trecho que o Markdown refluiu).
