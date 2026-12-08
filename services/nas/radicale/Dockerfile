# Radicale do NAS (agenda, contatos e tarefas por CalDAV/CardDAV). Não há imagem oficial mantida
# para isto, então a imagem é montada aqui com o pacote oficial do PyPI, na versão fixa abaixo.
# Construída no NAS com `docker compose build` nesta pasta; a tag final é infra/radicale:3.9.2.
FROM python:3.13.18-slim-trixie

ARG RADICALE_VERSION=3.9.2

RUN pip install --no-cache-dir "radicale==${RADICALE_VERSION}"

EXPOSE 5232
ENTRYPOINT ["radicale"]
CMD ["--config", "/etc/radicale/config"]
