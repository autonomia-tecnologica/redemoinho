# Atchi

**Assistente de linha de comando para organizar arquivos e tabelas.**

O Atchi fica entre uma pessoa e uma pasta de trabalho. Quem pede algo digita uma
frase; o Atchi lê a frase, mostra a proposta e só age depois de confirmar. A
leitura determinística é do próprio Atchi; o Jev é o único serviço externo, e é
opcional, sem chave, sem rede ou com o assist desligado, tudo continua
funcionando.

- `atchi`: a única superfície, a CLI.
- `Arquivos/`: os arquivos da pessoa (`list`, `find`, `read`, `write`, `move`,
  `copy`, `delete`, `mkdir`).
- `Tabelas/`: tabelas JSON com schema opcional (`list`, `view`, `create`,
  `edit`, `cancel`, `delete`).
- `App/`: o estado da instância (`settings.json`, `jev.key`, `services/`).
- Jev: leitura primária da frase, opcional; o matcher determinístico é o apoio.
- Escrita sempre confirma: `atchi ask --yes "..."` aplica o que foi proposto.

Não há web, atores, permissões, auditoria, cofre, extensões nem vigia: a CLI é a
dona, e o que não serve a ela não mora aqui.

O mapa do código está em [architecture.md](../../architecture.md).

## Estado

Em redução. O Atchi cresceu além do que devia e está sendo cortado até esse
núcleo. Espere mudanças que quebram.

## Desenvolvimento

O produto é biblioteca padrão e mais nada: não há dependência de runtime.

    PYTHONPATH=tools/desktop/atchi python3 -m unittest discover -s tests/tools/desktop/atchi

Com o `.venv` do repo:

    PYTHONPATH=tools/desktop/atchi tools/desktop/atchi/.venv/bin/python -m unittest discover -s tests/tools/desktop/atchi

O `ruff` e o `mypy` são opcionais (`.[dev]`); sem eles, `test_lint` pula com o
motivo.

## Licença

Código e arte sob a [MIT](../../../tools/desktop/atchi/LICENSE). O nome e a identidade visual não: veja
[trademark.md](trademark.md).
