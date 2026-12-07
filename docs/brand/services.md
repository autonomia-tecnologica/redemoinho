# Ícones de serviço

A fonte dos 15 serviços da casa é dividida por procedência, e a classificação é a mesma do
`services.items` em `../manifest.json`:

- `own/` guarda o que é nosso na grade navy/moon: hoje só os placeholders de Subtitles e
  LanguageTool, que seguem `pendente`.
- `upstream/` guarda o logo oficial de terceiro **verbatim**, como o projeto publica. O gerador não
  recolore, não redesenha e não traça por cima; ele só compõe a placa navy e centraliza o desenho na
  caixa de 72.
- `pending` quer dizer que não existe logo oficial vetorial com licença clara: Subtitles só publica PNG
  e o LanguageTool não tem o logo no repositório. Nesses dois casos vale o placeholder nosso, nunca
  um raster.

A tabela com licença, origem e sha256 de cada logo está em `../desktop/NOTICE.md` e no manifesto.
O Streaming é CC-BY-SA-4.0: a composição na placa é obra derivada e carrega a mesma licença.

## Adicionar ou trocar um logo

1. Baixe o SVG oficial do repositório do próprio projeto (não de tema de terceiro).
2. Confira a licença do arquivo; sem licença clara, o serviço fica `pending` e não entra em
   `upstream/`.
3. Grave em `upstream/<id>.svg` com o nome do serviço e registre `id`, `label`, `kind`, `license`,
   `trademark`, `origin` e `sha256` em `../manifest.json`.
4. Rode `python3 brand/services/make_services.py --check`; ele cobra o hash, a placa, a caixa de 72 e a cópia
   do portal. Depois, `make -C brand generate` grava a composição em `brand/dist/services/svg/` e em
   `ansible/files/vps/host/apps/static/icons/`.

O pacote Android não usa os logos de `upstream/`: o conversor de VectorDrawable cobre a grade
navy/moon, não gradiente/`use`; por isso o pacote cobre a suíte e os serviços de `own/`.
