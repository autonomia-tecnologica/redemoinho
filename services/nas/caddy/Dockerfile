# Caddy com o módulo DNS da Cloudflare (DNS-01 do curinga *.<dominio>). Construída
# localmente com `docker compose build` nesta pasta; a tag final é infra/caddy:2.11.9-cf0.2.4.
# Cópia de ansible/files/vps/host/caddy/Dockerfile (a da VPS continua lá, intocada).
FROM caddy:2.11.9-builder AS builder
RUN xcaddy build v2.11.9 \
	--with github.com/caddy-dns/cloudflare@v0.2.4

FROM caddy:2.11.9
COPY --from=builder /usr/bin/caddy /usr/bin/caddy
