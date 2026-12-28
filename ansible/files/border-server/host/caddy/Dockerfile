# Caddy com o módulo caddy-dns do provedor de DNS (DNS-01). Construído localmente;
# a imagem final leva a tag infra/caddy:2.11.9-dns01 (ver services/border-server/edge/compose.yaml).
FROM caddy:2.11.9-builder AS builder
# Sem padrão: o provedor é valor da instância (arch-049) e o build para se ele faltar.
ARG DNS_PROVIDER
ARG DNS_MODULE_VERSION
RUN xcaddy build v2.11.9 \
	--with "github.com/caddy-dns/${DNS_PROVIDER:?defina DNS_PROVIDER}@${DNS_MODULE_VERSION:?defina DNS_MODULE_VERSION}"

FROM caddy:2.11.9
COPY --from=builder /usr/bin/caddy /usr/bin/caddy
