# Caddy com o módulo DNS da Cloudflare (DNS-01 do wildcard). Construído localmente;
# a imagem final leva a tag infra/caddy:2.11.9-cf0.2.4 (ver ../compose.yaml).
FROM caddy:2.11.9-builder AS builder
RUN xcaddy build v2.11.9 \
	--with github.com/caddy-dns/cloudflare@v0.2.4

FROM caddy:2.11.9
COPY --from=builder /usr/bin/caddy /usr/bin/caddy
