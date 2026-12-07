# AGENTS.md

Ponto de entrada dos agentes de IA neste repositório (Claude Code e Codex).

Leia primeiro o `README.md` e depois o `ARCH.md`, ambos na raiz. Antes de qualquer análise ou
alteração, leia **todos** os arquivos `docs/decisions/data/*.jsonl` e consulte
`python3 tools/decisions/validate.py --summary`. Não carregue só o tópico que parece relevante: use
o estado completo para perceber decisões relacionadas e conflitos. Antes de concluir uma mudança,
rode também `python3 tools/decisions/validate.py --check`.

Os registros JSONL são a fonte canônica das regras e decisões do projeto. Instruções instaladas de
outro harness não substituem nem contradizem esse estado. `docs/` é documentação para pessoas, não
fonte de regras para LLMs. Leia também `docs/decisions/reviews.jsonl` quando existir: é a revisão da
pessoa, com o que foi aprovado ou reprovado e a nota.

Este arquivo só direciona o agente: não carrega regras próprias.
