# API do painel no NAS: Python fixo, usuario sem privilegio e o pacote copiado do
# clone. `cryptography` entra so para reconferir o certificado que o Caddy do NAS
# repassa em loopback (o modo direto continua sem dependencia).
FROM python:3.13.5-slim-bookworm

RUN pip install --no-cache-dir --only-binary=:all: "cryptography==50.0.2" \
    && groupadd --system --gid 10002 panel \
    && useradd --system --uid 10002 --gid 10002 --no-create-home panel
WORKDIR /opt/panel
# O role copia apps/panel/backend/ para /srv/painel/backend; o contexto de build
# e /srv/painel e este Dockerfile importa a pasta `backend`.
COPY backend/ ./
ENV PYTHONDONTWRITEBYTECODE=1
USER panel
ENTRYPOINT ["python3", "-B", "/opt/panel/api.py"]
