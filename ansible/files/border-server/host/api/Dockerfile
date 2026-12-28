# Redemoinho API: fixed base image, unprivileged user, standard library only.
FROM python:3.13.5-slim-bookworm

RUN groupadd --system --gid 10002 api \
    && useradd --system --uid 10002 --gid 10002 --no-create-home api
WORKDIR /opt/redemoinho-api
# Alternativa manual: copie apps/redemoinho/backend/ para host/api/backend/ ao lado
# deste Dockerfile antes do build; o deploy da VPS não faz mais esse passo.
COPY backend/ ./
ENV PYTHONDONTWRITEBYTECODE=1
USER api
ENTRYPOINT ["python3", "-B", "/opt/redemoinho-api/api.py"]
