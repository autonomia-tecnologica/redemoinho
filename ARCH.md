# Decisões de arquitetura

Este arquivo explica como as decisões arquiteturais são registradas e mantidas. A fonte de verdade
são os registros JSONL; este documento explica o formato e o fluxo, sem criar decisões paralelas.

## Registros canônicos

Cada registro ocupa uma linha JSON em `docs/decisions/data/*.jsonl`. Os arquivos são separados por
categoria. Cada registro tem um identificador e um tópico estáveis para permitir consultas,
validação e detecção de conflitos. Os documentos em `docs/` são escritos para pessoas e podem
explicar o estado atual; não são fonte de regras para LLMs.

## Campos dos registros

Todos os campos abaixo são obrigatórios. Use `null` quando um campo não se aplicar.

| Campo | Significado |
|---|---|
| `id` | Identificador sequencial, como `arq-001`, único dentro do arquivo. |
| `topic` | Chave estável em kebab-case para o assunto. Decisões sobre o mesmo assunto compartilham o tópico. |
| `scope` | `manifesto`, `readme`, `arch`, `seguranca`, `harness`, `outro` ou `camada:<nome>`. |
| `kind` | `principle`, `rule`, `constraint`, `fact` ou `question`. |
| `status` | `decided` ou `open`; perguntas ficam sempre abertas. |
| `strength` | `hard` ou `soft`; use `null` para fatos e perguntas. |
| `text` | Decisão afirmativa, própria e autocontida. |
| `quote` | Trecho curto que sustenta a decisão, ou `null`. |
| `source` | Arquivo relativo à raiz do repositório e intervalo de linhas começando em 1. |
| `parent` | Identificador de um registro mais geral no mesmo arquivo, ou `null`. |
| `enforced_by` | Teste, hook, configuração ou código que aplica a decisão, ou `null`. |
| `contradicts_hint` | Nota curta sobre tensão com outro registro, ou `null`. |

## Como atualizar decisões

1. Consulte o tópico antes de criar ou alterar uma decisão.
2. Altere primeiro o registro JSONL aplicável. Reutilize o tópico quando o assunto for o mesmo.
3. Mantenha os identificadores sequenciais e um objeto JSON válido por linha.
4. Atualize documentação humana quando ela ajudar a explicar o estado atual.
5. Sempre que possível, associe regras operacionais a um mecanismo de aplicação.
6. Use `--summary` para revisar todos os registros que compartilham tópico e identificar possíveis
   conflitos.
7. Use `--check` antes de concluir a alteração.

`--summary` aponta tópicos repetidos como candidatos a conflito; ele não determina se duas frases se
contradizem. Mantenha decisões relacionadas sob o mesmo tópico e preencha `contradicts_hint` quando
restar uma tensão real. O validador confere estrutura e referências; a leitura do JSONL completo
permite comparar o significado das decisões.

## Consulta e validação

O validador fica em `tools/decisions/validate.py`:

```sh
python3 tools/decisions/validate.py --check
python3 tools/decisions/validate.py --open
python3 tools/decisions/validate.py --topic <topic>
python3 tools/decisions/validate.py --summary
```

`--check` valida sintaxe JSONL, campos obrigatórios, identificadores, relações de pai e referências
às fontes. O guia para pessoas está em [`docs/decisions/readme.md`](docs/decisions/readme.md).
