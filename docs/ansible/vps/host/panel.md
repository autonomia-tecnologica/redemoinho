# painel (API da VPS)

API do painel na VPS, atrás da tailnet. É o único ponto que o
app do painel alcança: monitoramento do Beszel, histórico de alertas do ntfy e o estado
do portal saem daqui. O cliente nunca recebe endpoint, token nem payload cru de outro
serviço. Python puro (biblioteca padrão), SQLite no disco da VPS e TLS com verificação
de certificado de aparelho.

## Contrato

Todas as rotas exigem mTLS, menos o enrollment. O certificado é o de aparelho, emitido
pelo desktop com a CA de `tools/panel-enroll/` (cadeia, validade e revogação).

| rota | certificado | resposta |
|---|---|---|
| `GET /api/status` | aparelho | `{"nas":"up|down","services":[{"name","state"}],"updated_at":"ISO-8601"}` |
| `GET /api/alerts?limit=N` | aparelho | `{"alerts":[{"id","title","message","level","at"}]}` |
| `POST /api/enroll` | nenhum (nonce) | `201 {"state":"pending"}` |
| `GET /api/enroll/<nonce>` | nenhum (nonce) | `{"state":"pending|approved|denied","certificate":"PEM"|null}` |
| `POST /api/enroll/<nonce>/approve` | admin | `200 {"state":"approved|denied"}` |

- `limit` padrão 50, máximo 200. `level` vem da prioridade do ntfy: 1 `min`, 2 `low`,
  3 `default`, 4 `high`, 5 `max`. `at` é ISO-8601 UTC, com `Z`.
- `services` traz o próprio `painel` (`up`, o estado do portal desta API) e os sistemas
  do Beszel, menos o NAS, que tem campo próprio. Beszel fora do ar não derruba a API:
  `nas` vira `down`, a lista fica só com o `painel` e o histórico continua sendo servido.
- O histórico é persistido no SQLite a cada leitura e por um coletor de 60 s
  (`PAINEL_POLL_SECONDS`). O cache de 24 h do ntfy pode vencer: a API já tem o alerta.
- `POST /api/enroll` recebe `{"csr":"PEM","nonce":"...","device":"..."}`. O nonce tem
  16 a 128 caracteres (`A-Z a-z 0-9 _ -`), é de uso único e é a capacidade do pedido.
  Corpo máximo 64 KiB e teto de 10 pedidos por minuto por IP.
- `POST /api/enroll/<nonce>/approve` recebe `{"certificate":"PEM"}` (ou
  `{"denied":true}` para recusar). Só o certificado cujo CN é o de admin
  (`PAINEL_ADMIN_CN`, padrão `painel-admin`) aprova. Pedido já decidido responde 409.
- CSR cujo subject tem o CN de admin, ou que não dá para ler como PKCS#10, responde 400
  no `POST /api/enroll` e não entra na fila.

| situação | resposta |
|---|---|
| sem certificado em rota de aparelho | 401 |
| certificado sem série válida (ausente, zero ou ilegível) | 401, antes da checagem de revogação |
| certificado revogado | 401 |
| certificado de admin em rota de aparelho | aceito (todo aparelho lê) |
| certificado de aparelho na aprovação | 403 |
| cadeia de outra CA, certificado vencido ou inválido | handshake TLS recusado |
| nonce desconhecido | 404 |
| JSON, campo ou PEM inválido | 400 |

A cadeia e a validade são conferidas pelo `ssl` no handshake (`CERT_OPTIONAL`, que
deixa o enrollment passar sem certificado). A revogação é a lista `revoked.txt` da CA,
relida quando muda; arquivo ilegível recusa todo aparelho (falha fechada). A CA privada
nunca entra na VPS: só `ca.pem` e `revoked.txt`.

## Fluxo de enrollment

1. O celular gera a chave no Keystore e o CSR PKCS#10, escolhe o nonce e posta em
   `POST /api/enroll` (sem certificado). A API guarda `pending` no SQLite.
2. O desktop recebe o CSR por fora, roda `tools/panel-enroll/panel_enroll.py sign
   celular.csr` e obtém o certificado de 180 dias.
3. O desktop aprova com o certificado de admin: `POST /api/enroll/<nonce>/approve`
   com o PEM. A API guarda `approved` e devolve o certificado em
   `GET /api/enroll/<nonce>`.
4. O celular instala o certificado e passa a assinar as requisições. A revogação é
   feita no desktop (`revoke SERIE`) e a lista é copiada para a VPS.

A API não emite certificado nem guarda chave. O CSR fica na fila só para auditoria.

## Arquivos

| caminho | o que é |
|---|---|
| `panel.py` | servidor TLS, rotas, autorização e limites |
| `store.py` | SQLite do histórico de alertas e da fila de enrollment |
| `upstream.py` | leitura do ntfy e do Beszel (montagem e normalização) |
| `compose.yaml` | stack de um container, rede do host, volumes e limites |
| `Dockerfile` | `python:3.13.5-slim-bookworm`, usuário 10002, sem dependência |
| `test_*.py` | suíte local com CA, certificados e stubs temporários |

Dados e segredos ficam fora do repo:

| caminho na VPS | conteúdo |
|---|---|
| `/srv/vpn/painel/painel.sqlite3` | histórico e fila (dono 10002) |
| `/etc/infra/secrets/painel/ca.pem` | CA pública do painel (0444) |
| `/etc/infra/secrets/painel/revoked.txt` | séries revogadas (0444) |
| `/etc/infra/secrets/painel/server.pem` | certificado TLS do servidor (0444) |
| `/etc/infra/secrets/painel/server.key` | chave TLS do servidor (0440, grupo 10002) |
| `/etc/infra/secrets/painel/upstream.env` | URLs e tokens de Beszel e ntfy (0440) |

## Deploy (na VPS, a cargo do <usuario>)

Pré-requisitos no desktop: a CA já criada (`panel_enroll.py init`), um certificado de
admin (CN `painel-admin`, assinado com `--admin`) e um certificado de servidor assinado pela mesma CA, com SAN
`painel.<dominio>` e `serverAuth`. Exemplo do admin e do servidor:

```sh
umask 077
openssl ecparam -name prime256v1 -genkey -noout -out ~/.config/painel/admin.key
openssl req -new -key ~/.config/painel/admin.key -subj "/CN=painel-admin" \
  -out ~/.config/painel/admin.csr
python3 tools/panel-enroll/panel_enroll.py sign ~/.config/painel/admin.csr \
  --admin --out ~/.config/painel/admin.pem
openssl ecparam -name prime256v1 -genkey -noout -out ~/.config/painel/server.key
openssl req -new -key ~/.config/painel/server.key -subj "/CN=painel.<dominio>" \
  -out ~/.config/painel/server.csr
printf 'subjectAltName=DNS:painel.<dominio>\nbasicConstraints=CA:FALSE\nkeyUsage=digitalSignature\nextendedKeyUsage=serverAuth\n' \
  > ~/.config/painel/server.ext
openssl x509 -req -in ~/.config/painel/server.csr -CA ~/.config/painel/ca.pem \
  -CAkey ~/.config/painel/ca.key -CAcreateserial -days 365 -sha256 \
  -extfile ~/.config/painel/server.ext -out ~/.config/painel/server.pem
```

`upstream.env` (fora do repo, sem valor no chat) tem as duas fontes:

```sh
PAINEL_BESZEL_URL=            # vazio: o hub é interno (401); caminho do 398/400
PAINEL_BESZEL_TOKEN=<token de leitura do hub>
PAINEL_NTFY_URL=              # vazio: o ntfy é interno (401); caminho do 398/400
PAINEL_NTFY_TOKEN=<token de leitura de alerts*>
```

Antes do deploy, no desktop, rode o preparador (ele pede a passphrase da CA e deixa o pacote em
`instance/painel/deploy/`):

```sh
ansible/files/vps/host/panel/prepare-deploy.sh
```

Ele gera/renova o certificado do servidor com SAN `painel.<dominio>` e `serverAuth`, o certificado
de admin (CN `painel-admin`), monta o modelo do `upstream.env` e imprime os comandos de cópia.

Instalação e subida, na VPS (o `deploy.sh` já copiou `host/panel/` para
`/srv/infra/host/panel/`; envie antes a CA, a lista, os dois arquivos TLS e o
`upstream.env` por `scp`, fora do repo):

```sh
sudo install -d -m 0750 -o root -g 10002 /etc/infra/secrets/painel
sudo install -m 0444 -o root -g 10002 ca.pem revoked.txt server.pem /etc/infra/secrets/painel/
sudo install -m 0440 -o root -g 10002 server.key /etc/infra/secrets/painel/
sudo install -m 0440 -o root -g 10002 upstream.env /etc/infra/secrets/painel/
sudo install -d -m 0750 -o 10002 -g 10002 /srv/vpn/painel
docker compose -f /srv/infra/host/panel/compose.yaml up -d --build
docker logs --tail 20 painel
```

O DNS `painel.<dominio>` precisa de um registro A explícito para o IP da tailnet da VPS, tanto no
`extra-records.json` do Headscale (clientes com o DNS da tailnet) quanto na Cloudflare (o curinga
`*.<dominio>` aponta para o NAS e mandaria o celular para o host errado). O render gera o
extra-record a partir de `painel.bind` em `vps.yaml`; a Cloudflare é à mão, como os outros registros.
A porta é a mesma de `painel.port` (`8710`) e não passa pelo Caddy: o TLS e o mTLS são do serviço.

Conferir, do desktop e do celular:

```sh
getent hosts painel.<dominio>            # tem de devolver o IP da tailnet da VPS
nc -vz painel.<dominio> 8710             # tem de abrir
curl -sS --cacert ~/.config/painel/ca.pem https://painel.<dominio>:8710/api/status   # 401 sem certificado
```

Sem o container `painel` e sem o `8710` escutando, o app mostra "Sem resposta da API do painel (VPS ou
Tailscale)"; não é falha do APK.

Teste rápido, do desktop na tailnet:

```sh
# sem certificado: 401
curl -sS --cacert ~/.config/painel/ca.pem https://painel.<dominio>:8710/api/status
# com o certificado do aparelho: 200
curl -sS --cacert ~/.config/painel/ca.pem --cert celular.pem --key celular.key \
  https://painel.<dominio>:8710/api/status
```

Renovar ou revogar: rode o `panel_enroll.py` e copie `revoked.txt` de novo. O caminho
do arquivo é `PAINEL_REVOKED`; o serviço relê quando o `mtime` muda, sem restart.

## Dependência do deploy: caminho até Beszel e ntfy

O hub do Beszel (`127.0.0.1:8090`) e o ntfy (`127.0.0.1:8093`) escutam só no loopback
do NAS, e a policy não dá à VPS (`tag:proxy`) rota para `tag:homenas`. Para a API
agregar os dois, o deploy precisa escolher e aplicar um caminho de leitura estreito:
um grant só para essas portas com bind na tailnet do NAS, um túnel, ou uma rota
dedicada no Caddy do NAS com token. Enquanto isso não existe, a API sobe e responde
`nas: down` e o histórico que já estiver no SQLite; nada vaza e nada abre por conta
desta fatia. O usuário e o token de leitura estão descritos em
`docs/services/ntfy.md` e `docs/services/beszel.md`.

## Segurança

- O container roda sem root (uid 10002), `read_only`, `cap_drop: ALL`,
  `no-new-privileges` e 128 MB de teto. A CA entra somente leitura.
- Token de Beszel e ntfy só no `env_file` (0440) e na memória do processo. O log não
  imprime token, corpo, query nem PEM; registra método, rota, status e CN do aparelho.
- Certificado sem série válida (ausente, zero ou ilegível) responde 401 antes da
  checagem de revogação: falha fechado.
- CSR com CN de admin é recusado no enrollment (400). Quem lê o subject é `csr.py`, só
  com a biblioteca padrão; CN em qualquer codificação ASN.1 conta.
- Certificado revogado responde 401 e vai para o log com a série. Lista de revogação
  ilegível recusa todo mundo. Cadeia e validade são do handshake TLS.
- Retenção do histórico: 30 dias (`PAINEL_ALERT_RETENTION_DAYS`). Backup cifrado do
  `painel.sqlite3` segue a regra do NAS/VPS; o dado não sai da tailnet. Alerta que chega
  com a API e o ntfy fora no mesmo intervalo se perde: o cache do ntfy é de 24 h e a API
  não inventa evento.
- O modelo de ameaça desta superfície está em `SECURITY.md` (seção "API do painel").

## Validação

```sh
PYTHON=.venv/bin/python   # venv na raiz do repo (python3 -m venv .venv), como em deps/dev.txt
$PYTHON -m pytest -q ansible/files/vps/host/panel
$PYTHON -m pytest -q ansible/scripts/vps/tests
$PYTHON ansible/scripts/vps/render.py /tmp/saida-painel
```

A suíte local gera CA e certificados temporários (aparelho, admin, outra CA e vencido),
sobe a API em porta efêmera com stubs de ntfy e Beszel e confere: 401 sem certificado,
401 com revogado, recusa de handshake para vencido e CA estranha, enrollment e
aprovação, limites, níveis e ordem dos alertas, degradação com o Beszel fora, restart
real do processo com o mesmo SQLite e ausência de endpoint direto.
