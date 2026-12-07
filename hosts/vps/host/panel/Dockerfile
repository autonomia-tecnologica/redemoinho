# Panel API: fixed base image, unprivileged user, standard library only.
FROM python:3.13.5-slim-bookworm

RUN groupadd --system --gid 10002 panel \
    && useradd --system --uid 10002 --gid 10002 --no-create-home panel
WORKDIR /opt/panel
COPY panel.py csr.py limit.py store.py upstream.py ./
ENV PYTHONDONTWRITEBYTECODE=1
USER panel
ENTRYPOINT ["python3", "-B", "/opt/panel/panel.py"]
