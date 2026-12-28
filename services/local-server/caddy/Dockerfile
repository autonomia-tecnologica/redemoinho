# Caddy com o módulo caddy-dns do provedor de DNS (DNS-01 do curinga *.<dominio>). Construída
# localmente pelo compose desta pasta; a tag final é infra/caddy:2.11.9-dns01.
# Cópia de ansible/files/border-server/host/caddy/Dockerfile (a da VPS continua lá, intocada).
FROM caddy:2.11.9-builder AS builder
# Sem padrão: o provedor é valor da instância (arch-049) e o build para se ele faltar.
ARG DNS_PROVIDER
ARG DNS_MODULE_VERSION
RUN xcaddy build v2.11.9 \
	--with "github.com/caddy-dns/${DNS_PROVIDER:?defina DNS_PROVIDER}@${DNS_MODULE_VERSION:?defina DNS_MODULE_VERSION}"

FROM caddy:2.11.9
COPY --from=builder /usr/bin/caddy /usr/bin/caddy
