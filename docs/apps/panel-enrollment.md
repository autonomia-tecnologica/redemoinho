# Enrollment do painel

Caminho entre o APK instalado e a API do painel: o que o app pede, o que a API espera, o que
existe sem certificado e em que etapa o fluxo para. O plano de correção separa o que não depende de
deploy do que é da pessoa aplicar.

## Conclusão

O app não obriga ninguém a fazer enrollment: sem certificado, a aba Início mostra um cartão com o
botão **Inscrever aparelho** e não chama a API. O registro `arch-135` fechou o alvo: a API roda no
NAS, o Caddy do NAS atende `painel.<dominio>` na 443 e termina o mTLS de aparelho; a API recebe o
certificado em loopback e reconfere cadeia, validade e revogação. O A de `painel.<dominio>` aponta
para o IP da tailnet do NAS. O que falta é a pessoa aplicar (`redemoinho deploy nas --tags panel`) e
concluir o enrollment no aparelho.

## Primeira abertura

1. O app abre o Keystore, cria o canal de notificação, agenda o vigia e calcula o estado da entrada
   em `EntryState`. Nenhum `BiometricPrompt` abre antes de o estado estar claro.
2. Sem certificado (`Identity.enrolled()` falso), a tela de entrada explica a inscrição e oferece
   **Inscrever este aparelho**; não há chamada de rede nesse caminho. O secundário **Abrir Apps**
   entra na aba Apps.
3. Com certificado e sem biometria, a tela explica que a biometria destrava o app e que a chave do
   aparelho só assina depois dela; **Ativar biometria** abre o `BiometricPrompt` com título próprio.
   Sem cadastro, o botão vai às configurações; sem leitor, o app não abre e o vigia continua.
4. A aba Apps carrega o portal configurado numa WebView. Ela não usa o certificado de aparelho e
   funciona sem enrollment, desde que a tailnet e o portal respondam.
5. A aba Alertas, aberta sem certificado, explica a dependência do certificado e leva ao enrollment;
   o vigia em segundo plano lê só quando o certificado existe.

## O que cada aba mostra sem certificado

| aba | sem certificado | com certificado |
|---|---|---|
| Início | cartão "Aparelho não inscrito" e o botão de enrollment; nenhuma chamada | `GET /api/status` em mTLS |
| Alertas | mensagem de enrollment; nenhuma chamada | `GET /api/alerts?limit=50` em mTLS |
| Apps | WebView do portal, sem mTLS de aparelho | igual |
| Enrollment | gera a chave e o CSR, faz `POST /api/enroll` e consulta a aprovação | não aparece |

## O que o usuário vê quando a API não responde

- Início sem certificado: não vê erro de rede, porque a API nem é consultada. Vê o convite ao
  enrollment.
- Tela de enrollment: "Não deu para falar com a API do painel." para DNS, timeout, conexão
  recusada, TLS recusado e resposta HTTP. A mensagem não diz a etapa.
- Apps: "Sem conexão com a VPN" quando o portal não carrega.
- Início com certificado e API fora: "Sem resposta da API do painel (NAS ou Tailscale)."

## Sequência real do enrollment

| etapa | quem faz | o que acontece |
|---|---|---|
| 1 | aparelho | gera a chave `painel-device` no Keystore e o CSR PKCS#10 com o CN do aparelho |
| 2 | app | `POST /api/enroll` com `{"csr","nonce","device"}`, sem certificado; o nonce é a capacidade |
| 3 | API | grava o pedido como `pending` no SQLite e responde 201 |
| 4 | app | mostra CSR e nonce e consulta `GET /api/enroll/<nonce>` a cada 10 s |
| 5 | desktop | `apps/panel/backend/admin.py approve <nonce> --csr celular.csr` confere o CSR, emite o certificado de 180 dias com `clientAuth` e envia o PEM em `POST /api/enroll/<nonce>/approve` com o certificado de admin |
| 6 | API | grava `approved` e devolve o PEM no `GET` |
| 7 | app | instala o certificado na entrada `painel-device` do Keystore e passa a assinar as requisições |
| 8 | app | a aba Início chama `GET /api/status` em mTLS e mostra NAS, serviços e a hora |

O `sign` sozinho não entrega o certificado ao aparelho. O aparelho só recebe o PEM pela etapa 5, que
usa o certificado de admin. O comando de aprovação e os demais estão em
[`panel-pki`](panel-pki.md).

## Endpoints

| rota | certificado | resposta |
|---|---|---|
| `GET /api/status` | aparelho | 200 com `nas`, `services` e `updated_at`; 401 sem certificado |
| `GET /api/alerts?limit=N` | aparelho | 200 com o histórico; 401 sem certificado |
| `POST /api/enroll` | nenhum, o nonce é a capacidade | 201 `pending`, 400 inválido, 409 nonce repetido, 429 limite |
| `GET /api/enroll/<nonce>` | nenhum | 200 com `state` e `certificate`, 404 nonce desconhecido |
| `POST /api/enroll/<nonce>/approve` | admin (`painel-admin`) | 200 `approved` ou `denied`, 403 sem admin, 409 já decidido |

O Caddy do NAS usa `client_auth` com `require_and_verify` e a CA do painel. A API recebe o
certificado do aparelho em `X-Painel-Client-Cert` (base64 DER), só aceita o cabeçalho vindo de
127.0.0.1 e reconfere cadeia, validade e revogação; a revogação é a lista `revoked.txt`. No modo
direto (teste/local) o serviço fala TLS na 8710. Um certificado de outra CA ou vencido não passa
no Caddy, então o app vê falha de TLS, não 401.

## Pré-requisitos no servidor

| item | valor esperado | sem ele |
|---|---|---|
| CA pública em `/srv/painel/certs/ca.pem` | `ca.pem` da CA local do desktop | o Caddy não confia no aparelho e o app não completa o enrollment |
| certificado do servidor | SAN `painel.<dominio>`, `serverAuth`, assinado pela mesma CA | o app recusa o TLS por nome ou cadeia |
| chave do servidor | `server.key` em `/srv/painel/certs` e no site do Caddy | o Caddy não sobe a rota |
| certificado de admin | CN `painel-admin`, `clientAuth`, na mesma CA | a aprovação responde 403 |
| `revoked.txt` | lista da CA, mesmo que vazia com cabeçalho | a API trata como lista ausente, não como erro |
| `upstream.env` | URLs de Beszel/ntfy no loopback e tokens, fora do repo | a API sobe, mas `nas` fica `down` e o histórico fica vazio |
| container `painel` | escutando em `127.0.0.1:8711` no NAS | o Caddy responde 502 e o app não completa o enrollment |
| Caddy do NAS | `painel.<dominio>` na 443 com `client_auth` | o app não alcança a API |
| DNS | A de `painel.<dominio>` para o IP da tailnet do NAS | o pedido vai para o host errado |
| CA embarcada no APK | `res/raw/ca.pem` com a mesma CA do servidor | o app usa a confiança do sistema e recusa a CA privada |

## Onde o fluxo quebra

Causa provável, medida no ambiente:

- o role `panel` ainda não foi aplicado no NAS (`redemoinho deploy nas --tags panel`), então não há
  container em `127.0.0.1:8711`;
- o Caddy do NAS ainda não regerou `desktop-nas.caddy` com a rota `painel.<dominio>` e o
  `client_auth` (`systemctl --user start caddy-sync.service`);
- o A de `painel.<dominio>` ainda aponta para a VPS, não para o IP da tailnet do NAS;
- o pacote `instance/painel/deploy/` não existe ou está incompleto: falta `ca.pem`, `revoked.txt`,
  `server.pem`, `server.key` ou `upstream.env`.

Causa provável, de documentação:

- o caminho do enrollment depende de um passo manual: `sign` emite o certificado no desktop e
  `POST /api/enroll/<nonce>/approve` o entrega. O app só diz para aprovar com o certificado de
  admin; o comando completo fica no documento da API e neste roteiro. Quem para no `sign` vê o
  aparelho seguir sem certificado.

Hipóteses, que os comandos abaixo separam:

- o APK instalado foi gerado antes do `admin.py init`, sem a CA embarcada;
- o certificado do servidor tem SAN de outro nome ou não foi copiado para o site do Caddy;
- firewall ou tailnet bloqueiam a 443 do NAS;
- o certificado do aparelho foi emitido por outra CA, expirou ou foi revogado;
- a biometria do aparelho não é forte o bastante para o gate (não é o caso quando Apps abre).

## Conferir, do desktop

Os comandos de conferência são de leitura. A aprovação, no fim, é a única escrita, e só quando a
pessoa quiser aprovar o pedido.

```sh
# 1. VPN: o aparelho e o desktop precisam estar na tailnet.
tailscale status

# 2. CA e certificados do desktop.
ls -l ~/.config/painel/ca.pem ~/.config/painel/server.pem \
      ~/.config/painel/admin.pem ~/.config/painel/revoked.txt
openssl x509 -in ~/.config/painel/server.pem -noout -subject -ext subjectAltName
# esperado: CN painel.<dominio> e SAN DNS:painel.<dominio>

# 3. DNS: o A precisa apontar para o IP da tailnet do NAS.
getent hosts painel.<dominio>
# esperado: o IP da tailnet do NAS (o mesmo NAS_TAILNET_IP da instância)

# 4. Porta e TLS no Caddy do NAS.
nc -vz painel.<dominio> 443
# esperado: succeeded
curl -sS -o /dev/null -w '%{http_code}\n' --cacert ~/.config/painel/ca.pem \
  https://painel.<dominio>/api/status
# esperado: 401 (a API está de pé e exige certificado de aparelho)

# 5. mTLS de admin (o admin pode ler rota de aparelho).
curl -sS --cacert ~/.config/painel/ca.pem \
  --cert ~/.config/painel/admin.pem --key ~/.config/painel/admin.key \
  https://painel.<dominio>/api/status
# esperado: 200 com {"nas":...,"services":...,"updated_at":...}
```

Se a etapa 3 falhar, o enrollment nunca começa. Se a 4 falhar, o Caddy ou o container não existem.
Se a 4 responder 401 e a 5 falhar no handshake, o certificado de admin ou a CA não batem. Se a 5
responder 403, o CN do admin não é o `PAINEL_ADMIN_CN`.

No aparelho, o enrollment só avança quando a etapa 2 do app recebe 201. A tela mostra o nonce; a
aprovação é a etapa 6. Para conferir a fila sem banco:

```sh
# no desktop, com o nonce e o CSR que o app mostra
python3 apps/panel/backend/admin.py approve <nonce> --csr celular.csr \
  --url https://painel.<dominio>
```

O comando assina o CSR e envia `{"certificate":"<PEM emitido>"}` para
`POST /api/enroll/<nonce>/approve` com `admin.pem` e `admin.key`. A resposta
`{"state":"approved"}` libera o `GET` do app.

## Plano de correção

Sem deploy, nesta fatia:

- o backend em `apps/panel/backend/` ganhou o modo proxy (`PAINEL_TRUST_PROXY`) e o teste de forja
  do cabeçalho;
- o role `ansible/roles/panel/` prepara o NAS;
- este documento e o contrato em `docs/ansible/vps/host/panel.md` foram alinhados ao `arch-135`.

Depende da pessoa:

1. Ajustar o `api_url` do app em `instance/apps/panel/config.json` para `https://painel.<dominio>`
   (sem `:8710`) e gerar o APK de novo.
2. Rodar `ansible/roles/panel/files/prepare-deploy.sh` no desktop e preencher os tokens do
   `instance/painel/deploy/upstream.env`.
3. Aplicar `redemoinho deploy nas --tags panel` e iniciar o `caddy-sync.service`.
4. Corrigir o A de `painel.<dominio>` para o IP da tailnet do NAS, se houver um A explícito na
   Cloudflare apontando para a VPS.
5. Rodar a conferência acima, fazer o enrollment no aparelho e aprovar com o admin.

No app, depois desta fatia:

- separar as mensagens de falha por etapa (DNS, porta, TLS do servidor, 401 de aparelho, HTTP);
- permitir levar o CSR para o desktop sem depender da área de transferência, por exemplo com um
  arquivo compartilhado na tailnet.

A mensagem de erro e a tela do enrollment ficam fora desta fatia para não disputar o fluxo de
biometria e a linguagem visual, que têm dono próprio.
