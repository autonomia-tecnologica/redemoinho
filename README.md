# AT

**Camada de produtividade para controle de LLMs.**

O AT fica entre um assistente (o Jev, ou uma LLM) e uma pasta de trabalho. Quem
pede algo pede ao AT; o AT interpreta, confere a permissão do ator e só então
age. A LLM propõe; quem decide é o núcleo, de forma determinística.

- `at-cli`: a superfície principal.
- Jev: o assistente; frase vira proposta, e a proposta passa pelas permissões.
- Atores e permissões `objeto:ação`: quem pode o quê.
- Cofre: segredos e arquivos selados (libsodium).
- `audit`: uma linha por ação feita pelo AT, e só isso.
- WebApp: administração.

O mapa do código está em [ARCH.md](ARCH.md).

## Estado

Em redução. O AT cresceu além do que devia e está sendo cortado até esse núcleo.
Espere mudanças que quebram.

## Desenvolvimento

    .venv/bin/pip install -e . --no-deps
    .venv/bin/python -m unittest discover -t .

## Licença

Código e arte sob a [MIT](LICENSE.md). O nome e a identidade visual não: veja
[TRADEMARK.md](TRADEMARK.md).
