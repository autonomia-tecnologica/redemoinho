# Panel API: fixed base image, unprivileged user, standard library only.
FROM python:3.13.5-slim-bookworm

RUN groupadd --system --gid 10002 panel \
    && useradd --system --uid 10002 --gid 10002 --no-create-home panel
WORKDIR /opt/panel
# Alternativa manual: copie apps/panel/backend/ para host/panel/backend/ ao lado
# deste Dockerfile antes do build; o deploy da VPS não faz mais esse passo.
COPY backend/ ./
ENV PYTHONDONTWRITEBYTECODE=1
USER panel
ENTRYPOINT ["python3", "-B", "/opt/panel/api.py"]
