# Redemoinho (API do Redemoinho)

API do Redemoinho no NAS (registro `arch-135`), atrás do Caddy do NAS, com a VPS só
como alternativa de leitura. É o único ponto que o aplicativo Redemoinho alcança:
monitoramento do Beszel, histórico de alertas do ntfy e o estado do portal saem
daqui. O cliente nunca recebe endpoint, token nem payload cru de outro serviço.
Python com biblioteca padrão no modo direto; o modo atrás do Caddy usa
`cryptography` para reconferir o certificado repassado.

O deploy principal é `redemoinho deploy nas` com o role `api`; a VPS não é mais
o alvo. O container da VPS em `ansible/files/vps/host/api/` fica como
alternativa histórica e não é mais copiado pelo deploy.

## Contrato

Todas as rotas exigem mTLS, menos o enrollment. O certificado é o de aparelho (ou o de agente, só no
heartbeat), emitido
pelo desktop com a CA de `apps/redemoinho/backend/` (cadeia, validade e revogação). No NAS o
Caddy termina o mTLS em `https://api.<dominio>` (443) e repassa o certificado à API
em loopback; no modo direto (teste/local) o serviço fala TLS na porta `8710`.

| rota | certificado | resposta |
|---|---|---|
| `GET /api/status` | aparelho | `{"nas":"up|down","services":[{"name","state"}],"hosts":[{"name","state","declared","last_seen"}],"updated_at":"ISO-8601"}` |
| `GET /api/netmap` | aparelho | `{"version":1,"source":"netmap.json","nodes":[...],"edges":[...]}`; estado `ok|warn|bad|unknown|off|maintenance`, `since`, `click` e `source` por nó, sem token |
| `POST /api/heartbeat` | agente (CN `redemoinho-agent-<máquina>`) | `200 {"host":"<máquina>","state":"ok"}` |
| `GET /api/alerts?limit=N` | aparelho | `{"bus":"ok|stale|unknown","alerts":[{"schema","id","dedup_key","source","asset","kind","severity","title","message","since","observed_at","state","acknowledged_at","resolved_at","silenced_until","silence_reason","freshness","level","at"}]}` |
| `POST /api/enroll` | nenhum (nonce) | `201 {"state":"pending"}` |
| `GET /api/enroll/<nonce>` | nenhum (nonce) | `{"state":"pending|approved|denied","certificate":"PEM"|null}` |
| `POST /api/enroll/<nonce>/approve` | admin | `200 {"state":"approved|denied"}` |

- Heartbeat dos agentes (`sec-094`, `sec-096`, `apps/redemoinho/backend/heartbeat.py`): a máquina vem do CN
  do certificado, nunca do corpo. O corpo aceita só `agent` (versão curta) e `state` com `uptime_s`,
  `load1`, `disk_root_pct` e `failed_units` numéricos; campo desconhecido responde 400. Certificado de
  agente em rota de leitura responde 403; certificado de aparelho ou de admin no heartbeat, 403; CSR com
  CN de agente no enrollment, 400. `hosts` em `/api/status` traz `up`, `down` (sem heartbeat há mais de
  `REDEMOINHO_API_HEARTBEAT_MAX_S`, padrão 900) ou `unknown` (nunca publicou), sem ecoar o estado.
- O vigia roda no coletor: para cada máquina de `REDEMOINHO_API_AGENTS` (vazio desliga), publica "Agente
  <máquina> sem sinal" e "Agente <máquina> voltou" no tópico `alerts` do ntfy com
  `REDEMOINHO_API_NTFY_PUBLISH_TOKEN` (só escrita), uma vez por transição; o estado fica no SQLite e o restart
  não repete nem inventa aviso. Detalhe e tokens em `docs/services/ntfy.md`, seção "Agentes e vigia central".
- `bus` em `/api/alerts`: `stale` quando a leitura do ntfy falha há mais de 5 min; o cliente trata como
  fonte indisponível, não como máquina fora do ar (`sec-097`).
- `limit` padrão 50, máximo 200. O alerta segue o padrão operacional de
  `docs/alerts/standard.md`: `severity` é `info|warning|critical`, `state` é
  `open|acknowledged|resolved` e `freshness` é `current|stale|closed`. Uma fonte muda fica
  `stale` e nunca vira `resolved`. `level` e `at` continuam na resposta para o cliente
  antigo: `level` deriva da severidade (`critical` = `max`, `warning` = `high`, `info` =
  `default`) e `at` é o `since` em ISO-8601 UTC, com `Z`.
- `services` traz o próprio `redemoinho` (`up`, o estado do portal desta API) e os sistemas
  do Beszel, menos o NAS, que tem campo próprio. Beszel fora do ar não derruba a API:
  `nas` vira `down`, a lista fica só com o `redemoinho` e o histórico continua sendo servido.
- O histórico é persistido no SQLite a cada leitura e por um coletor de 60 s
  (`REDEMOINHO_API_POLL_SECONDS`). O cache de 24 h do ntfy pode vencer: a API já tem o alerta.
- `POST /api/enroll` recebe `{"csr":"PEM","nonce":"...","device":"..."}`. O nonce tem
  16 a 128 caracteres (`A-Z a-z 0-9 _ -`), é de uso único e é a capacidade do pedido.
  Corpo máximo 64 KiB e teto de 10 pedidos por minuto por IP.
- `POST /api/enroll/<nonce>/approve` recebe `{"certificate":"PEM"}` (ou
  `{"denied":true}` para recusar). Só o certificado cujo CN é o de admin
  (`REDEMOINHO_API_ADMIN_CN`, padrão `redemoinho-admin`) aprova. Pedido já decidido responde 409.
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
relida quando muda; arquivo ilegível recusa todo aparelho (falha fechada). No modo
atrás do Caddy, o Caddy usa `verify_if_given` com a CA do Redemoinho (o enrollment acontece sem
certificado) e a API reconfere o certificado recebido em `X-Redemoinho-Client-Cert` contra a mesma CA. A CA privada
nunca sai do desktop: no NAS ficam só `ca.pem`, `revoked.txt`, o certificado do
servidor e a chave do servidor.

## Fluxo de enrollment

1. O celular gera a chave no Keystore e o CSR PKCS#10, escolhe o nonce e posta em
   `POST /api/enroll` (sem certificado). A API guarda `pending` no SQLite.
2. O desktop recebe o CSR por fora e roda `apps/redemoinho/backend/admin.py approve
   <nonce> --csr celular.csr --url https://api.<dominio>`: valida, assina
   o certificado de 180 dias e envia o PEM em `POST /api/enroll/<nonce>/approve`
   com `~/.config/redemoinho-api/admin.pem` e `admin.key`. A API guarda `approved` e
   devolve o certificado em `GET /api/enroll/<nonce>`.
3. O celular instala o certificado e passa a assinar as requisições. A revogação é
   feita no desktop (`admin.py revoke SERIE`) e a lista é reaplicada no NAS.

A API não emite certificado nem guarda chave. O CSR fica na fila só para auditoria.
O diagnóstico do caminho completo, com a conferência de DNS, porta, TLS e aprovação, está em
[`docs/apps/redemoinho-enrollment.md`](../../../apps/redemoinho-enrollment.md).

## Arquivos

| caminho | o que é |
|---|---|
| `ansible/roles/api/` | role do NAS: pacote, compose, certificados, `upstream.env` e TLS do Caddy |
| `ansible/roles/api/files/Dockerfile` | `python:3.13.5-slim-bookworm`, `cryptography` pinado, usuário 10002 |
| `ansible/roles/api/templates/compose.yaml.j2` | container em loopback, `read_only`, `cap_drop: ALL`, `REDEMOINHO_API_TRUST_PROXY=1` |
| `ansible/roles/api/files/prepare-deploy.sh` | gera os certificados com `admin.py`, monta o `upstream.env` e o pacote |
| `ansible/files/vps/host/api/` | alternativa histórica da VPS; não é mais copiada pelo deploy |
| `apps/redemoinho/backend/api.py` | entrada do processo da API |
| `apps/redemoinho/backend/http_api.py` | servidor, rotas, autorização, limites e os dois modos (TLS direto e proxy) |
| `apps/redemoinho/backend/proxy.py` | confere o certificado repassado pelo Caddy (cadeia, validade, `clientAuth`) |
| `apps/redemoinho/backend/revocation.py` | lista `revoked.txt` relida quando muda |
| `apps/redemoinho/backend/store.py` | SQLite do histórico de alertas e da fila de enrollment |
| `apps/redemoinho/backend/upstream.py` | leitura do ntfy e do Beszel (montagem e normalização) |
| `apps/redemoinho/backend/config.py` | configuração lida do ambiente (`Config`) |
| `apps/redemoinho/backend/heartbeat.py` | identidade do agente, validação do corpo, vigia central e publicador do ntfy |
| `apps/redemoinho/agent/agent.py` | agente de máquina: heartbeat com certificado próprio, sem SSH |
| `apps/redemoinho/backend/pki.py`, `hostcert.py`, `csr.py`, `admin.py` | CA local de enrollment, certificado de admin, parser único de CSR e CLI do desktop |
| `tests/apps/redemoinho/backend/` | suíte com CA, certificados, stubs, a API real e o teste de forja |

Dados e segredos no NAS ficam fora do repo:

| caminho no NAS | conteúdo |
|---|---|
| `/srv/redemoinho-api/data/redemoinho.sqlite3` | histórico e fila (dono 10002) |
| `/srv/redemoinho-api/certs/ca.pem` | CA pública do Redemoinho (0444) |
| `/srv/redemoinho-api/certs/revoked.txt` | séries revogadas (0444) |
| `/srv/redemoinho-api/etc/upstream.env` | URLs e tokens de Beszel e ntfy (leitura e, para o vigia, `REDEMOINHO_API_NTFY_PUBLISH_TOKEN` só escrita), `REDEMOINHO_API_AGENTS` (0440) |
| `~/.config/caddy/site/redemoinho-ca.pem` | CA do enrollment que o Caddy do NAS usa no `client_auth` |

## Deploy no NAS (aplicação da pessoa)

Pré-requisitos no desktop: a CA já criada (`apps/redemoinho/backend/admin.py init`),
um certificado de admin (CN `redemoinho-admin`) e um certificado de servidor assinado
pela mesma CA, com SAN `api.<dominio>` e `serverAuth`. O preparador gera os dois
e deixa o pacote em `instance/api/deploy/`:

```sh
ansible/roles/api/files/prepare-deploy.sh
```

Ele grava `ca.pem`, `revoked.txt` e o modelo de
`upstream.env`. O `upstream.env` aponta para os serviços no loopback do NAS
(`REDEMOINHO_API_BESZEL_URL=http://127.0.0.1:8090` e
`REDEMOINHO_API_NTFY_URL=http://127.0.0.1:8093`); preencha só os tokens, fora do chat.

No NAS, o role `api` instala `/srv/redemoinho-api/` e sobe o container em
`127.0.0.1:8711` (proxy mode). O Caddy do NAS atende `api.<dominio>` na
tailnet, termina o mTLS com a CA do Redemoinho e repassa o certificado à API:

```sh
redemoinho deploy nas --tags api
systemctl --user start caddy-sync.service   # como o dono do Caddy; o timer também o faz
```

O pacote fica em `instance/` (privado) e não vai para o git. O role copia os
a CA para `~/.config/caddy/site/redemoinho-ca.pem`; o `caddy-sync` valida o Caddyfile com ela
antes de recarregar. O certificado do servidor é o curinga Let's Encrypt do Caddy.

O DNS `api.<dominio>` aponta para o IP da tailnet do NAS, gerado no
`extra-records.json` a partir de `nodes.nas` (`NAS_TAILNET_IP` na instância). O
curinga `*.<dominio>` já aponta para o NAS; se existir um A explícito de `redemoinho`
na Cloudflare apontando para a VPS, a pessoa o remove. Sem `NAS_TAILNET_IP` na
instância, o render não inventa valor: o registro fica como passo da pessoa.

Conferir, do desktop e do celular:

```sh
getent hosts api.<dominio>            # tem de devolver o IP da tailnet do NAS
nc -vz api.<dominio> 443              # o Caddy do NAS atende a 443
curl -sS --cacert ~/.config/redemoinho-api/ca.pem https://api.<dominio>/api/status   # 401 sem certificado
```

Sem o container `redemoinho-api` e sem a 443 do Caddy, o app mostra "Sem resposta da API do
Redemoinho (NAS ou Tailscale)"; não é falha do APK.

Teste rápido, do desktop na tailnet:

```sh
# sem certificado de aparelho: 401
curl -sS --cacert ~/.config/redemoinho-api/ca.pem https://api.<dominio>/api/status
# com o certificado do aparelho: 200
curl -sS --cacert ~/.config/redemoinho-api/ca.pem --cert celular.pem --key celular.key \
  https://api.<dominio>/api/status
```

Renovar ou revogar: rode o `admin.py` e reaplique o role `api` (ou copie
`revoked.txt` para `/srv/redemoinho-api/certs/`). O caminho do arquivo é `REDEMOINHO_API_REVOKED`;
o serviço relê quando o `mtime` muda, sem restart.

### Alternativa na VPS

`ansible/files/vps/host/api/` continua no repo como alternativa histórica, mas
O deploy não copia mais essa pasta para a VPS e o catálogo
`stacks` não sobe o container. O modo direto (TLS no próprio serviço, porta 8710)
continua testado em `tests/apps/redemoinho/backend/test_proxy.py` e pode ser usado em
bancada.

## Beszel e ntfy no loopback do NAS

No NAS a API lê o hub do Beszel (`127.0.0.1:8090`) e o ntfy (`127.0.0.1:8093`)
no próprio loopback, com os tokens de leitura do `upstream.env`. A aresta
`r-api-data` do modelo deixa de atravessar a tailnet: a VPS não alcança essas
portas e não precisa de grant. Se o Beszel estiver fora, a API responde `nas: down`
e continua servindo o histórico que já está no SQLite.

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
  ilegível recusa todo mundo. No modo direto a cadeia e a validade são do handshake TLS;
  no modo proxy a API reconfere o certificado repassado contra a CA.
- Retenção do histórico: 30 dias (`REDEMOINHO_API_ALERT_RETENTION_DAYS`). Backup cifrado do
  `redemoinho.sqlite3` segue a regra do NAS/VPS; o dado não sai da tailnet. Alerta que chega
  com a API e o ntfy fora no mesmo intervalo se perde: o cache do ntfy é de 24 h e a API
  não inventa evento.
- O modelo de ameaça desta superfície está em `SECURITY.md` (seção "API do Redemoinho").

## Validação

```sh
PYTHON=.venv/bin/python   # venv na raiz do repo (python3 -m venv .venv), como em deps/arch/dev.txt
$PYTHON -m pytest -q apps/redemoinho/backend
$PYTHON -m pytest -q tests/tools/desktop/redemoinho-cli/deploy/desktop/test_render.py
$PYTHON -m pytest -q tests/tools/desktop/redemoinho-cli/deploy/vps/test_render_vps.py tests/tools/desktop/redemoinho-cli/deploy/vps/test_render_api.py
$PYTHON -m pytest -q tests/ansible/test_api.py
```

A suíte local gera CA e certificados temporários (aparelho, admin, outra CA e vencido),
sobe a API em porta efêmera com stubs de ntfy e Beszel e confere: 401 sem certificado,
401 com revogado, recusa de handshake para vencido e CA estranha, enrollment e
aprovação, limites, níveis e ordem dos alertas, degradação com o Beszel fora, restart
real do processo com o mesmo SQLite e ausência de endpoint direto. O modo proxy tem
teste próprio: cabeçalho válido em loopback, forja de fora do loopback recusada, CA
estranha, vencido, revogado e bind não-loopback recusado.
