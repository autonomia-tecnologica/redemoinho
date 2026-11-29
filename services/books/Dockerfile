# books-server do NAS: o binário oficial do Books (não há imagem oficial só do servidor).
# Mesma versão do desktop (9.14), para o banco da biblioteca não ser aberto por um Books mais velho.
# Construída no NAS com `docker compose build` nesta pasta; a tag final é infra/books:9.14.0.
FROM debian:13.8-slim

ARG BOOKS_VERSION=9.14.0

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl xz-utils \
      libegl1 libopengl0 libglx0 libxcb-cursor0 libxkbcommon0 libfontconfig1 libnss3 libxdamage1 \
      libxrandr2 libxcomposite1 libxtst6 libasound2t64 \
 && mkdir -p /opt/books \
 && curl -fsSL "https://download.books-ebook.com/${BOOKS_VERSION}/books-${BOOKS_VERSION}-x86_64.txz" \
      | tar xJ -C /opt/books \
 && apt-get purge -y curl xz-utils && apt-get autoremove -y \
 && rm -rf /var/lib/apt/lists/*

ENV QTWEBENGINE_CHROMIUM_FLAGS=--no-sandbox \
    QT_QPA_PLATFORM=offscreen \
    BOOKS_CONFIG_DIRECTORY=/config

EXPOSE 8080
ENTRYPOINT ["/opt/books/books-server"]
