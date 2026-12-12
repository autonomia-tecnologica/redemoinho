# Harness

Este diretório reúne documentação para leitura humana sobre o harness. As decisões e regras
canônicas ficam em [`../decisions/data/`](../decisions/data/), e o formato dos registros está
explicado no [`docs/decisions/readme.md`](../decisions/readme.md).

O `HARNESS.md` está em retirada: a entrada do repositório é o [`ARCH.md`](../../ARCH.md) e o controle
determinístico é o [`forced-harness`](../tools/forced-harness.md).

## Documentos

- [`harness.md`](harness.md): documento histórico do fluxo antigo. Não é fonte: o instalador gera o
  `HARNESS.md` a partir do estado JSONL (pela função `decisions.harness_digest`) e o instala em
  `~/.local/share/ai-workspace/harness/`. O arquivo permanece porque registros canônicos ainda citam
  suas linhas como origem.
- [`enforced.yaml`](enforced.yaml): configuração de mecanismos de aplicação.
- [`origin.md`](origin.md): contexto de origem dos registros.
- [`arch-format.md`](arch-format.md): formato do mapa descritivo em `docs/architecture.md`.
- [`choke-point.md`](choke-point.md): descrição de donos de efeitos.
- [`rules/`](rules/): material de referência por assunto.
