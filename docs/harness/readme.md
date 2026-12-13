# Harness

Este diretório reúne documentação humana sobre o harness. As decisões e regras canônicas ficam em
[`../decisions/data/`](../decisions/data/), o formato dos registros está em
[`../decisions/readme.md`](../decisions/readme.md), e a entrada do repositório é o
[`ARCH.md`](../../ARCH.md).

O `HARNESS.md` não existe mais. O harness instalado guarda só a política
([`enforced.yaml`](enforced.yaml)) e o `source.json`; o `install` e o `update` removem o texto antigo
(`HARNESS.md`, `CLAUDE.md` e `rules/`) da cópia instalada. O controle determinístico é o
[`forced-harness`](../tools/forced-harness.md).

## Documentos

- [`harness.md`](harness.md): documento histórico do texto de regras aposentado. Não é instalado, não
  é gerado e não vale como regra; permanece porque registros arquivados citam suas linhas como origem.
- [`enforced.yaml`](enforced.yaml): política ativa dos mecanismos de aplicação (hooks, denies e
  listas). É o único arquivo de regra copiado para a cópia instalada.
- [`environment.json`](environment.json): fonte única das exceções do ambiente de IA (sandbox,
  credenciais e comandos permitidos).
- [`origin.md`](origin.md): contexto histórico de origem dos registros; os destinos citados nele
  (`HARNESS.md`, `rules/` e `CLAUDE.md`) estão aposentados.
- [`arch-format.md`](arch-format.md): formato do mapa descritivo em `docs/architecture.md`.
- [`choke-point.md`](choke-point.md): descrição dos donos de efeitos.
- [`rules/`](rules/): material histórico de referência por assunto. As menções ao `HARNESS.md` ali
  apontam para o texto aposentado; a regra vigente é a decisão no JSONL.
- [`session.example.json`](session.example.json): exemplo do formato de sessão do backlog.
