# Lute v3 (Learning Using Texts): leitura e revisão espaçada de idiomas. Não há imagem oficial do
# projeto que sirva ao NAS (a do Docker Hub é `latest`), então a imagem é montada aqui com o pacote
# oficial do PyPI (`lute3`), na versão fixa abaixo. Tag final: infra/lute:3.10.3.
FROM python:3.13.18-slim-trixie

ARG LUTE_VERSION=3.10.3

RUN pip install --no-cache-dir "lute3==${LUTE_VERSION}"

EXPOSE 5001
ENTRYPOINT ["python", "-m", "lute.main"]
CMD ["--config", "/etc/lute/config.yml"]
