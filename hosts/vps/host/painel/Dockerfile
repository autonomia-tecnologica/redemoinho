# API do painel: base fixa, usuário sem privilégio, só a biblioteca padrão.
FROM python:3.13.5-slim-bookworm

RUN groupadd --system --gid 10002 painel \
    && useradd --system --uid 10002 --gid 10002 --no-create-home painel
WORKDIR /opt/painel
COPY painel.py csr.py limite.py store.py upstream.py ./
ENV PYTHONDONTWRITEBYTECODE=1
USER painel
ENTRYPOINT ["python3", "-B", "/opt/painel/painel.py"]
