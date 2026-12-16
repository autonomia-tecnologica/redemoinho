# API do Redemoinho no NAS: Python fixo, usuario sem privilegio e o pacote copiado do
# clone. `cryptography` entra so para reconferir o certificado que o Caddy do NAS
# repassa em loopback (o modo direto continua sem dependencia).
FROM python:3.13.5-slim-bookworm

RUN pip install --no-cache-dir --only-binary=:all: "cryptography==50.0.2" \
    && groupadd --system --gid 10002 api \
    && useradd --system --uid 10002 --gid 10002 --no-create-home api
WORKDIR /opt/redemoinho-api
# O role copia apps/redemoinho/backend/ para /srv/redemoinho-api/backend; o contexto de build
# e /srv/redemoinho-api e este Dockerfile importa a pasta `backend`.
COPY backend/ ./
ENV PYTHONDONTWRITEBYTECODE=1
USER api
ENTRYPOINT ["python3", "-B", "/opt/redemoinho-api/api.py"]
