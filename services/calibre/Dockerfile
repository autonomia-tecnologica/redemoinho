# calibre-server do NAS: o binário oficial do Calibre (não há imagem oficial só do servidor).
# Mesma versão do desktop (9.14), para o banco da biblioteca não ser aberto por um Calibre mais velho.
# Construída no NAS com `docker compose build` nesta pasta; a tag final é infra/calibre:9.14.0.
FROM debian:13.8-slim

ARG CALIBRE_VERSION=9.14.0

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl xz-utils \
      libegl1 libopengl0 libglx0 libxcb-cursor0 libxkbcommon0 libfontconfig1 libnss3 libxdamage1 \
      libxrandr2 libxcomposite1 libxtst6 libasound2t64 \
 && mkdir -p /opt/calibre \
 && curl -fsSL "https://download.calibre-ebook.com/${CALIBRE_VERSION}/calibre-${CALIBRE_VERSION}-x86_64.txz" \
      | tar xJ -C /opt/calibre \
 && apt-get purge -y curl xz-utils && apt-get autoremove -y \
 && rm -rf /var/lib/apt/lists/*

ENV QTWEBENGINE_CHROMIUM_FLAGS=--no-sandbox \
    QT_QPA_PLATFORM=offscreen \
    CALIBRE_CONFIG_DIRECTORY=/config

EXPOSE 8080
ENTRYPOINT ["/opt/calibre/calibre-server"]
