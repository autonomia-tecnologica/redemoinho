# Modelo declarativo da rede

## Para que serve

Este documento desenha o modelo declarativo da rede do Redemoinho: entidades, relações e estado. Ele
é a base de três consumidores:

- o Redemoinho, que desenha a topologia em isométrico e responde ao clique;
- a conferência, que compara o que foi declarado com o que foi medido e aponta nó órfão, relação não
  declarada, duplicidade e divergência de ACL;
- a modelagem de ameaça determinística, que lê o estado declarativo e mede o que a definição aplicada
  entrega, como manda o registro `arch-137`.

O modelo não substitui os arquivos donos. O catálogo de serviços continua dono dos serviços, o
`people.yaml` continua dono das pessoas e tags, o `vps.yaml` continua dono da VPS e o
`policy.hujson` continua sendo o artefato gerado da ACL. O modelo é uma camada de leitura que
referencia esses donos e acrescenta o que hoje não tem casa: o caminho físico, os aparelhos sem
agente, as arestas entre nós e a evidência de estado.

O modelo também não guarda valor pessoal. Endereço, domínio, nome de pessoa e credencial continuam na
instância e entram por referência. O arquivo público descreve a forma; o valor resolve na instância.

## Princípios

1. **Fonte única por efeito.** O serviço nasce no catálogo, a identidade nasce no `people.yaml`, a
   regra de firewall nasce no `nftables` e o grant nasce no render da policy. O modelo referencia,
   não copia. Se precisar de um dado que não existe, o dono é corrigido, não duplicado.
2. **Declarado, medido, inferido e desconhecido são coisas diferentes.** O declarado é o que o repo
   afirma. O medido é o que uma sonda observou, com horário e validade. O inferido é uma conclusão a
   partir de sinal indireto, com confiança explícita. O desconhecido é ausência de sinal, não "down".
3. **Nada é instalado no Huawei e no Deco.** Modem e roteador não recebem agente, programa, pacote
   nem script. O estado deles só pode ser declarado ou inferido por sonda a partir de um host
   (ICMP, DNS, lease, UPnP, TR-064 quando existir, ARP, leitura de tabela de vizinhos). O que não for
   observável fica `unknown`.
4. **Medido não vira fonte.** Uma sonda pode dizer que uma aresta existe, mas não pode criar uma
   aresta no modelo. Aresta medida e não declarada vira aviso para a pessoa decidir; aresta
   declarada e não medida vira `stale`, não é apagada.
5. **O físico termina na provedora.** O caminho é provedora, modem Huawei, roteador Deco, ativos. A
   VPS é um nó fora de casa, ligado pela tailnet. O KVM é acesso fora de banda ao console do NAS,
   não uma rota de serviço.
6. **Sem segredo e sem valor pessoal no público.** IP, domínio, usuário, chave, token e senha não
   entram no arquivo público; entram por referência à instância. O validador recusa valor literal de
   endereço no repositório público.

## Inventário do que existe

### Arquivos que descrevem a rede

| fonte | dono | o que define | o que é só aplicado ou medido |
|---|---|---|---|
| `ansible/files/desktop/services.yaml` | `ansible/files/desktop/` | domínio, nós com Caddy, IPs da tailnet, Authelia, portas internas e cada serviço com `node`, `host`, `port`, `exposure`, `login`, `gate` | o Caddyfile de cada nó é gerado; as rotas e os containers são runtime |
| `extras/media/services.yaml` | repo `redemoinho-extras` | só a lista `services` de mídia; entra por `--extra-catalog` | os stacks de mídia são runtime |
| `ansible/files/vps/people.yaml` | `ansible/files/vps/` | pessoas, grupos `admins` e `guest`, tags `tag:homedesktop`, `tag:homenas` e `tag:proxy`, e o mapa `node_tags` | os usuários e nós reais do Headscale são runtime |
| `ansible/files/vps/vps.yaml` | `ansible/files/vps/` | IP da VPS na tailnet, apps da VPS e `suite_apps` | os containers e o portal são runtime |
| `ansible/files/vps/host/headscale/policy.hujson` | artefato gerado por `tools/desktop/redemoinho-cli/deploy/vps/render_vps.py` | grupos, donos de tag, grants e testes de ACL | o Headscale aplica a policy; a membership real é medida |
| `ansible/files/*/etc/nftables.conf` | `ansible/files/` | firewall de entrada de desktop e NAS, com `lan_net` da instância | o `nft` do host aplica; não há coleta de contador no modelo |
| `ansible/roles/ssh_lock/` e `ansible/files/nas/etc/ssh/sshd_config.d/10-sem-senha.conf` | `ansible/roles/` e `ansible/files/nas/` | SSH só por chave e só pela tailnet, com reversor e confirmação por conexão nova | `authorized_keys` real e chaves instaladas são runtime |
| `ansible/roles/vps_host/` | `ansible/roles/vps_host/` | chave do NAS no `authorized_keys` da VPS com `command=` e `from=` | a chave pública real vem da instância |
| `SECURITY.md` | raiz | invariantes, ativos, fronteiras de confiança e ameaças MITRE ATT&CK | não é fonte de máquina; é o modelo de ameaça narrativo |
| `services/nas/netmap/` | `services/nas/netmap/` | lê catálogo, `people.yaml` e `vps.yaml` e gera a página textual v1 | não tem estado em tempo real nem sonda |
| `instance/hosts/*` e `instance/ansible/inventory/` | instância | manifesto de deploy, features e variáveis de cada host | o deploy aplica; o estado dos containers e units é runtime |
| `instance/redemoinho.yaml` | instância | valor real de IP, LAN, domínio, DNS, nobreak, impressora e mídia | não é modelo; é a origem dos `ref:` |
| `tools/desktop/redemoinho-cli/deploy/vps/acl-probe.sh` | `tools/desktop/redemoinho-cli/deploy/vps/` | confere a ACL contra a policy e, ao vivo, contra a tailnet | é sonda, não fonte |

### O que está definido e o que só vive na máquina

| item | definido no repo | aplicado na máquina | estado no modelo |
|---|---|---|---|
| serviços, hosts, portas e login | sim, no catálogo | sim, Caddy e containers | declarado |
| pessoas, grupos e tags | sim, no `people.yaml` | sim, Headscale e Authelia | declarado e medido na membership |
| ACL da tailnet | sim, gerada para `policy.hujson` | sim, Headscale | declarado e conferido pelo `acl-probe.sh` |
| firewall dos hosts | sim, `nftables` | sim, `nft` | declarado |
| SSH e chave de deploy | sim, role e `sshd` | sim, `authorized_keys` | declarado; runtime desconhecido |
| caminho físico provedora, Huawei, Deco | não; só o dono declara | configuração manual | declarado pelo dono, sem arquivo ainda |
| IP da LAN, gateway, DHCP e leases | não; parcialmente na instância | sim, no roteador | desconhecido ou inferido |
| Wi-Fi e clientes associados | não | sim, no Deco | desconhecido |
| TV | não | manual | desconhecido, com uso inferido pelo Jellyfin |
| celular A17 | papel `mobile` e aplicativo Redemoinho | sim, Tailscale e app | medido pela tailnet e pelo Redemoinho |
| impressora e nobreak | documentados e com valor na instância | sim, USB no NAS | medido por CUPS e NUT |
| switch | citado no doc do NUT | manual | desconhecido |
| KVM | desenhado no doc do NAS | não instalado | desconhecido |
| VPS, containers e certificados | sim | sim, deploy | declarado e medido |
| Uptime Kuma, Beszel e AdGuard | sim, stacks | sim | medido |
| API do Redemoinho | sim, catálogo (`api`, nó `nas`) e role `api` | sim, container em loopback e Caddy do NAS | declarado; enrollment medido no aparelho |

## Entidades

### Vocabulário provisório

O registro `arch-127` e o item 355 deixam os nomes e os tipos de entidade da rede como decisão do
dono. Este desenho não renomeia role, não cria tipo definitivo e não mexe no role `nas`. Para não
travar o desenho, o modelo usa dois níveis:

- `kind`: `asset`, `service`, `identity`, `network` ou `external`;
- `role`: rótulo provisório do papel (`provider`, `modem`, `router`, `switch`, `kvm`, `server`,
  `workstation`, `mobile`, `tv`, `printer`, `ups`, `caddy`, `dns`, `auth`, `overlay` e afins).

Quando o dono decidir os tipos no item 355, a lista de `role` é fixada e vira validação. Até lá, o
`role` é documental e não pode ser usado para gerar código que dependa do nome.

O mapa isométrico usa o enum de `type` de
[`docs/network/isometric.md`](isometric.md) (`provider`, `modem`, `router`, `switch`, `ap`, `nas`,
`desktop`, `vps`, `kvm`, `phone`, `printer`, `generic`). Enquanto o item 355 não fixa os papéis, a
API deriva `type` de `role` por um mapa declarado: `server` + `id: nas` vira `nas`, `server` + `id:
vps` vira `vps`, `workstation` vira `desktop`, `mobile` vira `phone`, e o resto cai no nome do
próprio `role` ou em `generic`. O mapa é dado, não código espalhado, e some quando os tipos forem
decididos.

### Pessoas, grupos e tags

As pessoas reais ficam no `people.yaml` da instância ou no público com placeholder. O modelo usa
papéis, não nomes.

| entidade | kind | papel | grupos | observação |
|---|---|---|---|---|
| `group:admins` | identity | grupo | `admins` | controle total; o dono responde pelo risco |
| `group:guest` | identity | grupo | `guest` | credencial única; acesso restrito a 443 e mídia |
| `person:admin` | identity | pessoa | `admins` | uma pessoa no papel de administrador |
| `person:guest-1` | identity | pessoa | `guest` | visitante |
| `person:guest-2` | identity | pessoa | `guest` | visitante |
| `tag:homedesktop` | identity | tag | `admins` | desktop; vale como identidade na ACL |
| `tag:homenas` | identity | tag | `admins` | NAS; vale como identidade na ACL |
| `tag:proxy` | identity | tag | `admins` | VPS; vale como identidade na ACL |

`suite_apps` não é nó de rede. É catálogo de APK que o portal de aplicações lista. No modelo, cada
APK entra como metadado de clique do `mobile` ou do portal, sem aresta de rede, e os nomes reais
ficam na instância.

### Ativos

| entidade | papel | camada | dono | endereço | como o estado é sabido |
|---|---|---|---|---|---|
| `provider` | provedora | wan | externo | `ref:WAN_PUBLIC_IP`, desconhecido | só declarado; ICMP de borda no máximo |
| `modem-huawei` | modem | wan e físico | admin | `ref:MODEM_MGMT_IP`, desconhecido | declarado ou inferido; sem agente |
| `router-deco` | roteador | lan e físico | admin | `ref:LAN_GATEWAY`, desconhecido | inferido por ICMP, DNS e lease; sem agente |
| `switch` | switch | físico | admin | nenhum | desconhecido; link LED ou ARP no máximo |
| `desktop` | workstation | lan e tailnet | admin | `ref:DESKTOP_LAN_IP`, `ref:TAILNET_IP_PC` | medido por Tailscale, Beszel e Kuma |
| `nas` | server | lan e tailnet | admin | `ref:NAS_LAN_IP`, `ref:TAILNET_IP_NAS` | medido por Tailscale, Beszel, Kuma, AdGuard e Caddy |
| `vps` | server | wan e tailnet | admin | `ref:VPS_PUBLIC_IP`, `ref:VPS_TAILNET_IP` | medido por Tailscale, Beszel, Caddy e Headscale |
| `mobile-a17` | mobile | lan, celular e tailnet | admin | `ref:MOBILE_TAILNET_IP`, medido | medido por Headscale e pelo Redemoinho |
| `tv` | tv | lan | admin | `ref:TV_LAN_IP`, desconhecido | inferido pelo acesso ao Jellyfin; sem agente |
| `printer` | printer | físico | admin | nenhum, USB | medido por CUPS |
| `ups` | ups | físico e energia | admin | nenhum, USB | medido por NUT |
| `kvm` | kvm | fora de banda e tailnet | admin | `ref:KVM_TAILNET_IP`, desconhecido | não instalado; tudo desconhecido |
| `net:wan` | rede | wan | admin e externo | `ref:WAN_PUBLIC_IP`, desconhecido | declarado |
| `net:lan` | rede | lan | admin | `ref:LAN_NET` | declarado e medido por ARP e lease |
| `net:tailnet` | rede | overlay | admin | `100.64.0.0/10` e `fd7a:115c:a1e0::/48` | medido por Headscale e `tailscale status` |

O modem Huawei e o roteador Deco são equipamento de rede sem agente. O modelo não presume que sejam
bridge, roteador, ONU ou access point; o papel exato de cada um é `unknown` até a pessoa declarar.
A responsabilidade da provedora sobre o Huawei também é `unknown`.

### Serviços

Serviços do catálogo núcleo, todos declarados em `ansible/files/desktop/services.yaml`:

| serviço | nó | host | porta | exposição | login | observação |
|---|---|---|---|---|---|---|
| `caddy-nas` | nas | entrada única | 80 e 443 | admin e guest | conforme rota | dono das rotas do NAS |
| `vaultwarden` | nas | `vault` | 8222 | admin | oidc | cofre de senhas |
| `adguard` | nas | `adguard` | 3000 e 53 | admin e local | authelia | DNS da casa |
| `uptime-kuma` | nas | nenhum | 3001 | internal | app | monitor de disponibilidade |
| `beszel` | nas | nenhum | 8090 | internal | app | hub de métricas |
| `ntfy` | nas | nenhum | 8093 | internal | token | notificação push |
| `radicale` | nas | `radicale` | 5232 | admin | authelia | agenda e contatos |
| `syncthing` | nas | nenhum | 8384 | internal | app | GUI de sincronização |
| `syncthing-sync` | nas | nenhum | 22000 | local | nenhum | protocolo de sincronização |
| `languagetool` | nas | `languagetool` | 8081 | admin | none | corretor de texto |
| `netmap` | nas | nenhum | 8094 | internal | nenhum | mapa em v1; vira tela do Redemoinho, sem rota |
| `cups` | nas | nenhum | 631 | local | none | impressora por USB |
| `nut` | nas | nenhum | 3493 | local | none | nobreak por USB |
| `ssh` | desktop, nas e vps | nenhum | 22 | tailnet | chave | deploy e backup |

Serviços do catálogo extra de mídia:

| serviço | nó | host | porta | exposição | login |
|---|---|---|---|---|---|
| `jellyfin` | nas | `jellyfin` | 8096 | guest | authelia |
| `calibre` | nas | `calibre` | 8080 | guest | authelia |
| `immich` | nas | `immich` | 2283 | admin | oidc |
| `sonarr` | nas | `sonarr` | 8989 | admin | authelia |
| `radarr` | nas | `radarr` | 7878 | admin | oidc |
| `prowlarr` | nas | `prowlarr` | 9696 | admin | authelia |
| `bazarr` | nas | `bazarr` | 6767 | admin | authelia |

Serviços da VPS e serviços internos de apoio:

| serviço | nó | host | porta | exposição | login | observação |
|---|---|---|---|---|---|---|
| `caddy-vps` | vps | `vpn` e `auth` | 443 | público | conforme rota | borda pública; `auth` só repassa ao NAS (arch-328) |
| `authelia` | nas | `auth` | 9092 | tailnet | próprio | login e OIDC; público só pelo repasse do Caddy da VPS |
| `headscale` | vps | `vpn` | 8080 local e 443 via Caddy | público e local | oidc | plano de controle da tailnet |
| `apps-portal` | nas | `apps` | 8700 | guest | authelia | portal de aplicações |
| `api` | nas | `api` | 8711 loopback e 443 no Caddy | guest | mtls | API nativa do Redemoinho; o Caddy do NAS termina o mTLS |
| `redis` | nas | nenhum | 6379 | loopback | senha | sessão do Authelia |

O `api` roda no NAS (registro `arch-135`), com a VPS só como alternativa de leitura. O Caddy
do NAS termina o mTLS de aparelho e a API recebe o certificado em loopback; o A de
`api.<dominio>` aponta para o NAS.

### O que é declarado, medido e desconhecido

| entidade | declarado | medido | desconhecido |
|---|---|---|---|
| provedora, Huawei e Deco | caminho físico e papéis declarados pelo dono | ICMP, DNS, lease e UPnP, se a sonda alcançar | contrato, link, bridge ou NAT, firmware, portas de gerência, UPnP, TR-064, SNMP |
| switch | existência citada no doc do NUT | link e ARP no máximo | modelo, gerenciamento, mapa de portas, VLAN |
| desktop, NAS e VPS | papel, serviços, tailnet, firewall e deploy | Tailscale, Beszel, Kuma, Caddy, log e FS | estado interno de cada app, uso por pessoa, saúde física do disco |
| celular A17 | papel `mobile`, aplicativo Redemoinho e enrollment | nó na tailnet, certificado e acesso à API | associação Wi-Fi, bateria, apps de terceiro |
| TV | existência e uso do Jellyfin | requisição ao Jellyfin e lease, quando houver | IP, modelo, firmware, Wi-Fi, telemetria |
| impressora e nobreak | USB no NAS, fila CUPS e NUT | estado da fila, carga e bateria | vida útil e saúde do hardware |
| KVM | desenho fora de banda e tailnet | nada | instalação, modelo, IP, firmware e se está no nobreak |
| serviços | catálogo, rota, login e ACL | Kuma, Beszel, log do Caddy e teste do app | saúde interna de cada aplicação |

## Relações

### Caminho físico

```text
provedora
  |  enlace WAN, meio desconhecido
modem Huawei          sem agente, sem instalação
  |  ethernet, porta desconhecida
roteador Deco         sem agente, sem instalação
  |  ethernet
switch                estado desconhecido
  |-- desktop         ethernet
  |-- NAS             ethernet
  |     |-- impressora   USB
  |     \-- nobreak      USB
  |-- TV              ethernet ou Wi-Fi, desconhecido
  \-- KVM             planejado, fora de banda, HDMI e USB HID no NAS

Wi-Fi do Deco
  |-- celular A17
  |-- visitantes
  \-- TV, se estiver no Wi-Fi

nobreak
  |-- energia do NAS
  |-- energia do desktop
  |-- energia do switch, opcional e desconhecido
  \-- energia do modem e do Deco, opcional e desconhecido

VPS, fora de casa
  \-- tailnet
        |-- desktop
        |-- NAS
        |-- celular A17
        \-- KVM, quando existir
```

O caminho acima é declarado pelo dono. Nenhum dos aparelhos do caminho físico, exceto desktop, NAS e
VPS, tem agente instalado pelo Redemoinho. O modelo não pode afirmar que o Huawei é só modem, que o
Deco é só roteador ou que o switch é gerenciável.

### Plano lógico

```text
LAN ref:LAN_NET
  gateway ref:LAN_GATEWAY       DHCP e NAT no Deco
  DNS ref:NAS_LAN_IP            AdGuard no NAS, porta 53
  desktop, NAS, TV e impressora
  TV acessa NAS:8096 direto na LAN
  desktop acessa NAS:22, :3493, :631 e :22000 na LAN
  clientes Windows acessam NAS:631 na LAN

tailnet 100.64.0.0/10
  desktop  -> NAS   443, 22, 22000
  desktop  -> VPS   443, 22
  NAS      -> VPS   443, 22
  VPS      -> NAS   9092, repasse do auth. ao Authelia (só isso)
  NAS      -> desktop e VPS  45876, agente Beszel
  guest    -> NAS e VPS  443
  admin    -> todos
  mobile   -> NAS  443, mTLS do Redemoinho (o Caddy do NAS termina)

serviço
  cliente -> Caddy do nó  443
  Caddy   -> Authelia     9092 do NAS, forward_auth quando a rota é authelia
  Caddy   -> serviço      loopback do nó
  app     -> Authelia     OIDC ou login próprio, quando a rota é oidc ou app
```

O DNS `*.<dominio>` aponta para o NAS (inclusive `apps`), e `vpn` e `auth` apontam para a VPS. A
`api.<dominio>` também aponta para o NAS. A tailnet é o plano de controle; o tráfego de serviço
vai ponto a ponto entre o cliente e o nó dono, não passa pela VPS.

### Arestas declaradas

A tabela usa `evidência` com os valores `declarado`, `medido` e `inferido`. O exemplo completo está
em `model.example.json`.

| id | origem | destino | transporte | protocolo e porta | autenticação | evidência |
|---|---|---|---|---|---|---|
| `r-provider-modem` | provider | modem-huawei | físico | WAN, desconhecido | nenhuma | declarado pelo dono |
| `r-modem-router` | modem-huawei | router-deco | ethernet | IP, desconhecido | nenhuma | declarado pelo dono |
| `r-router-switch` | router-deco | switch | ethernet | ethernet | nenhuma | declarado e inferido |
| `r-switch-desktop` | switch | desktop | ethernet | ethernet | nenhuma | declarado e medido |
| `r-switch-nas` | switch | nas | ethernet | ethernet | nenhuma | declarado e medido |
| `r-router-tv` | router-deco | tv | ethernet ou wifi | ethernet ou wifi | nenhuma | desconhecido |
| `r-wifi-mobile` | router-deco | mobile-a17 | wifi | wifi | WPA, desconhecido | inferido |
| `r-router-kvm` | router-deco | kvm | ethernet | ethernet | nenhuma | planejado |
| `r-nas-printer` | nas | printer | usb | USB | nenhuma | medido por CUPS |
| `r-nas-ups` | nas | ups | usb | USB HID | nenhuma | medido por NUT |
| `r-ups-nas` | ups | nas | energia | energia | nenhuma | declarado |
| `r-ups-desktop` | ups | desktop | energia | energia | nenhuma | declarado |
| `r-kvm-nas` | kvm | nas | hdmi e usb | HDMI e USB HID | console | planejado |
| `r-nas-desktop-nut` | nas | desktop | lan | TCP 3493 | nenhuma | declarado e medido |
| `r-tv-nas-jellyfin` | tv | nas | lan | TCP 8096 | login do Jellyfin | declarado e medido |
| `r-desktop-nas-ssh` | desktop | nas | tailnet | TCP 22 | chave SSH | declarado e medido |
| `r-desktop-nas-sync` | desktop | nas | tailnet | TCP 22000 | chave do Syncthing | declarado e medido |
| `r-desktop-nas-web` | desktop | nas | tailnet | TCP 443 | Authelia ou app | declarado |
| `r-desktop-vps` | desktop | vps | tailnet | TCP 443 e 22 | chave | declarado |
| `r-nas-vps` | nas | vps | tailnet | TCP 443 e 22 | chave forçada | declarado |
| `r-mobile-api` | mobile-a17 | caddy-nas | tailnet | TCP 443 | mTLS de aparelho | declarado |
| `r-guest-proxy` | group:guest | caddy-nas e caddy-vps | tailnet | TCP 443 | Authelia ou app | declarado e testado pela ACL |
| `r-admin-all` | group:admins | todos | tailnet | todas | Authelia e chave | declarado e testado pela ACL |
| `r-caddy-nas-authelia` | caddy-nas | authelia | loopback do nó (IP da tailnet do NAS) | TCP 9092 | sessão | declarado |
| `r-caddy-nas-service` | caddy-nas | cada serviço com rota | loopback | TCP da porta do serviço | login do serviço | declarado |
| `r-caddy-nas-api` | caddy-nas | api | loopback | TCP 8711 | certificado repassado (mTLS no Caddy) | declarado |
| `r-caddy-vps-authelia` | caddy-vps | authelia | tailnet | TCP 9092 | sessão (repasse do `auth.`, sec-208) | declarado |
| `r-caddy-nas-apps` | caddy-nas | apps-portal | loopback | TCP 8700 | Authelia | declarado |
| `r-caddy-vps-headscale` | caddy-vps | headscale | loopback | TCP 8080 | oidc | declarado |
| `r-headscale-authelia` | headscale | authelia | Caddy local da VPS, depois tailnet até o NAS | HTTPS 443 | OIDC | declarado |
| `r-authelia-redis` | authelia | redis | loopback | TCP 6379 | senha | declarado |
| `r-beszel-desktop` | beszel | desktop | tailnet | TCP 45876 | chave do agente | declarado e medido |
| `r-beszel-vps` | beszel | vps | tailnet | TCP 45876 | chave do agente | declarado e medido |
| `r-kuma-ntfy` | uptime-kuma | ntfy | loopback | HTTP 8093 | token | declarado |
| `r-kuma-servico` | uptime-kuma | serviços monitorados | loopback e lan | HTTP, TCP e ICMP | token quando houver | declarado e medido |
| `r-adguard-upstream` | adguard | DNS externo | wan | DoT 853 | nenhuma | declarado |
| `r-caddy-acme` | caddy-nas e caddy-vps | provedor de DNS | wan | HTTPS 443 | token de DNS-01 | declarado |
| `r-lan-dhcp` | clientes da LAN | router-deco | lan | UDP 67 e 68 | nenhuma | declarado e desconhecido |
| `r-lan-dns` | clientes da LAN | nas | lan | UDP e TCP 53 | nenhuma | declarado e medido |
| `r-lan-cups` | clientes da LAN | nas | lan | TCP 631 | nenhuma | declarado e medido |
| `r-wan-vps` | vps | provider | wan | TCP 443, UDP 3478 e 41641 | nenhuma | declarado |
| `r-api-data` | api | beszel e ntfy | loopback | HTTP 8090 e 8093 | token | declarado e medido |

A aresta `r-api-data` é local ao NAS: a API lê Beszel e ntfy em loopback, e a VPS não recebe
grant para essas portas. O `api` é o `api` do catálogo, no nó `nas`, com o Caddy como
entrada e o certificado como credencial.

### Fronteiras de confiança

| fronteira | travessia | controle declarado | o que o modelo precisa medir |
|---|---|---|---|
| internet para VPS | 443, 3478/udp e 41641/udp públicos | Caddy, Headscale, fail2ban, nftables | portas abertas e certificado |
| provedora para casa | WAN do Huawei | nenhum controle do Redemoinho | link, IP público e latência |
| LAN para NAS | SSH, DNS, CUPS, Jellyfin e NUT | firewall com drop e allowlist por porta | origem e porta observadas |
| tailnet para serviço | Caddy, forward_auth, gate de IP e ACL | Authelia, policy e firewall | grant e conexão real |
| container para host | bind, volume, socket e rede | loopback, socket só leitura e firewall | porta publicada e volume |
| usuário para root | sudo, polkit e unit | sudoers estreito, polkit e unit de usuário | arquivo aplicado |
| mobile para Redemoinho | tailnet, mTLS, Keystore e revogação | certificado de aparelho e biometria | enrollment e revogação |

## Esquema proposto

### Estrutura do arquivo

O modelo é serializável em JSON ou YAML e tem as raízes `version`, `values`, `entities`, `relations`
e `apps`. O exemplo preenchido está em `model.example.json`, que é JSON válido e também é lido por
um parser YAML 1.2; a instância pode manter a mesma forma em YAML. As chaves são em inglês, como
manda o registro `arch-057`; os textos de exibição são em pt-BR. O bloco abaixo mostra a forma em
YAML por ser mais legível.

```yaml
version: 1
values:
  NAS_LAN_IP:
    source: instance/redemoinho.yaml:NAS_LAN_IP
    value: null
entities:
  - id: nas
    kind: asset
    role: server
    name: NAS
    layer: [lan, tailnet]
    owner: admin
    addresses:
      - family: ipv4
        scope: lan
        value: "ref:NAS_LAN_IP"
      - family: ipv4
        scope: tailnet
        value: "ref:TAILNET_IP_NAS"
    agents:
      - kind: tailscale
        installed: true
      - kind: beszel-agent
        installed: true
    state:
      value: unknown
      source: none
      measured_by: [tailscale, beszel, uptime-kuma]
      last_seen: null
      ttl_seconds: 300
    evidence:
      declared: [ansible/files/desktop/services.yaml]
      measured: []
      inferred: []
      unknown: []
    click:
      label: NAS
      summary: Servidor da casa
      docs: [docs/ansible/nas.md]
      icon: nas
      threats: [E-07, E-17, E-24, E-26]
relations:
  - id: r-desktop-nas-ssh
    from: desktop
    to: nas
    layer: overlay
    transport: tunnel
    protocol: tcp
    port: 22
    auth: key
    direction: one-way
    state:
      value: unknown
      source: none
      measured_by: [tailscale, ssh]
      last_seen: null
      ttl_seconds: 300
    evidence:
      declared: [ansible/files/desktop/services.yaml]
      measured: []
      inferred: []
      unknown: []
    click:
      label: SSH do deploy
      docs: [docs/ansible/desktop.md]
```

### Campos de entidade

| campo | obrigatório | significado |
|---|---|---|
| `id` | sim | identificador estável, em inglês, `^[a-z][a-z0-9:-]*$` |
| `kind` | sim | `asset`, `service`, `identity`, `network` ou `external` |
| `role` | sim | papel provisório; a lista final depende do item 355 |
| `name` | sim | rótulo de exibição em pt-BR |
| `layer` | sim | lista de `physical`, `wan`, `lan`, `overlay`, `service`, `identity`, `out-of-band` |
| `owner` | sim | `admin`, `guest` ou `external` |
| `addresses` | não | lista de endereço por família e escopo, sempre por `ref:` no público |
| `groups` | não | grupos de pessoa, quando `kind` é `identity` |
| `tags` | não | tags de tailnet, quando existirem |
| `agents` | não | agente instalado (`tailscale`, `beszel-agent`, `caddy`, `kuma`, `nut`, `none`, `unknown`) |
| `service` | não | bloco de serviço com `node` ou `nodes`, `host`, `port`, `exposure`, `login`, `gate` |
| `state` | sim | estado efetivo com origem, evidência e validade |
| `expected` | sim | `up`, `off` ou `maintenance`; ausência é erro do modelo, não silêncio |
| `evidence` | sim | listas de fontes declaradas, medidas, inferidas e desconhecidas |
| `click` | sim | rótulo, resumo, docs, ícone, ameaças e modelo de URL |
| `isolated` | não | motivo explícito para entidade sem aresta, como a impressora USB |

### Campos de relação

| campo | obrigatório | significado |
|---|---|---|
| `id` | sim | identificador estável da aresta |
| `from`, `to` | sim | ids de entidade existentes |
| `layer` | sim | camada da aresta: `physical`, `wan`, `lan`, `overlay`, `service` ou `identity` |
| `transport` | sim | `ethernet`, `wifi`, `usb`, `power`, `hdmi`, `tunnel`, `loopback`, `internal` ou `unknown` |
| `protocol` | não | `tcp`, `udp`, `icmp`, `http`, `https`, `ssh`, `dns`, `ntp`, `none` ou `unknown` |
| `port` | não | inteiro, lista de inteiros ou `null` |
| `auth` | sim | `none`, `key`, `password`, `session`, `oidc`, `mtls`, `token`, `app` ou `unknown` |
| `direction` | não | `one-way`, `bidirectional` ou `unknown` |
| `state` | sim | estado da aresta, com a mesma forma da entidade |
| `evidence` | sim | origem declarada, medida, inferida ou desconhecida |
| `click` | sim | rótulo, resumo, docs e ameaças |

### Campos de app

A lista `apps` cobre o `suite_apps`, que é catálogo de APK e não nó de rede. Cada item tem `id`,
`name`, `node`, `groups`, `label`, `description` e `click`. O APK não ganha aresta de rede; a aresta
de rede é do aparelho que o executa.

### Endereço por referência

O valor de endereço no público é uma destas formas:

- `ref:NOME`: resolve em `instance/redemoinho.yaml`, no inventário da instância ou em variável de
  host. É a forma normal.
- `derived:LAN_NET.gateway`: valor calculado a partir de outro, quando o dado ainda não existe.
- `null`: desconhecido.
- `placeholder:NOME`: exemplo público, sem valor real.

O validador do repositório público recusa `value` de ativo que seja IPv4, IPv6, domínio ou MAC
literal. Constante de protocolo, como `100.64.0.0/10` e `fd7a:115c:a1e0::/48` da tailnet, é
permitida porque não é valor da casa. A resolução para o Redemoinho acontece na instância, nunca no
arquivo versionado.

### Estado e evidência

`state.value` aceita `up`, `down`, `unknown` e `stale`.

- `up` e `down` só vêm de medição com `last_seen` dentro de `ttl_seconds`.
- `unknown` é ausência de medição ou de declaração.
- `stale` é medição vencida; não é o mesmo que `down`.
- `source` aceita `none`, `declared`, `measured` e `inferred`.
- `evidence.measured` guarda o id da sonda e o caminho do arquivo de evidência, nunca o valor
  completo no arquivo público.
- O arquivo declarativo não é reescrito pela sonda. A sonda grava um arquivo de evidência separado,
  e o render combina os dois em memória.

O modelo guarda o estado bruto em `up`, `down`, `unknown` e `stale`. O Redemoinho não lê esse campo
direto: a API deriva os estados de tela `ok`, `warn`, `bad`, `unknown`, `off` e `maintenance` a partir do
estado bruto, do `expected` da entidade e da idade da leitura, como em
[`docs/network/isometric.md`](isometric.md). `stale` não vira `down`; vira `unknown` ou `warn`
conforme o TTL, e o motivo acompanha o selo. A distinção entre "não sei", "está desligado de
propósito" e "está ruim" é do modelo e da API, nunca do app.

### Metadados de clique

O `click` é o que o Redemoinho mostra ao abrir uma entidade ou aresta:

```yaml
click:
  label: Vaultwarden
  summary: Cofre de senhas
  docs: [docs/services/vaultwarden.md]
  icon: vaultwarden
  threats: [E-07, E-17, E-19, E-20]
  url_template: "https://{host}.{domain}"
  url_params:
    host: vault
```

O `url_template` não carrega domínio real; o Redemoinho resolve `domain` pela instância. O `icon` aponta
para o nome do ícone da marca ou do serviço. `threats` usa os ids da seção MITRE ATT&CK do
`SECURITY.md`, para o Redemoinho ligar o nó ao modelo de ameaça.

### Validação

O validador do modelo precisa reprovar, no mínimo:

1. **Id duplicado**: entidade ou aresta com id repetido.
2. **Referência quebrada**: `from`, `to`, `service.node`, grupo, tag ou `ref:` inexistente.
3. **Nó órfão**: ativo sem nenhuma aresta e sem `isolated` com motivo.
4. **Serviço sem dono**: serviço sem nó, sem porta ou sem rota declarada quando a exposição exige.
5. **Duplicidade de endereço**: dois ativos com o mesmo IP no mesmo escopo.
6. **Duplicidade de serviço**: mesmo `host` ou mesma porta no mesmo nó.
7. **Aresta duplicada**: mesmo `from`, `to`, `protocol`, `porta` e `transport`.
8. **Relação não declarada**: aresta medida que não existe no conjunto declarado. É aviso, não
   remoção automática.
9. **Relação declarada e não medida**: vira `stale` depois do TTL, com aviso.
10. **ACL inconsistente**: serviço com rota em 443 sem grant correspondente, ou grant sem serviço ou
    aresta de plataforma que o justifique.
11. **Ciclo físico inesperado**: o grafo físico tem a provedora como raiz e é árvore, salvo link
    redundante declarado. A tailnet pode ser malha; ciclo nela não é erro.
12. **Segredo ou valor pessoal**: chave, token, senha, IP literal, domínio real, MAC ou nome de
    pessoa no arquivo público.
13. **Tipo não decidido**: `role` fora da lista aprovada depois do item 355.

O `--check` do modelo deve ser determinístico: mesma declaração mais mesma evidência produz o mesmo
resultado e o mesmo relatório.

### Como estender o netmap em vez de reescrever

O netmap atual já tem o essencial: `build.py` lê três caminhos, `load.py` valida e cruza as fontes, e
`render.py` gera a página textual. A extensão preserva esse desenho:

1. **Quarta entrada opcional.** `load.py` ganha um caminho opcional para `topology.yaml`, passado por
   argumento como os outros. Sem o arquivo, a página v1 continua idêntica e o `--check` atual não
   quebra.
2. **Modelo separado.** Um módulo novo, `netmap/topology.py`, lê e valida entidades e relações. Um
   segundo módulo, `netmap/graph.py`, junta os nós e serviços que já vêm de `load.py` com os ativos e
   arestas do `topology.yaml`. O `model.py` atual não precisa perder `Node` e `Service`; ele ganha
   `Asset` e `Relation`.
3. **Renderizador por consumidor.** O `render.py` v1 continua dono da página textual. O render
   isométrico v2 consome o mesmo grafo, sem duplicar validação. O Redemoinho pode pedir o grafo em JSON
   por um comando `build.py --graph`, sem abrir socket nem servidor próprio.
4. **Evidência separada.** Um módulo `netmap/evidence.py` lê o JSON das sondas (Tailscale, Headscale,
   Kuma, Beszel, AdGuard, `acl-probe.sh`, `nmap`, UPnP) e devolve estado com `last_seen`. O arquivo de
   evidência não é versionado e não substitui a declaração.
5. **Sem importar `ansible/`.** O netmap continua recebendo caminho por parâmetro, como hoje. A
   validação da ACL recebe o `policy.hujson` e o catálogo por caminho, sem importar o render da VPS.
6. **Validação incremental.** O `load.py` já cruza nó, tag, host, porta e Authelia. A validação nova
   entra por cima, sem reescrever as mensagens existentes. O `--check` antigo continua sendo o
   contrato do v1.

### Localização futura

O modelo não deve nascer em `ansible/files/network/`, porque a regra `layer-032` limita
`ansible/files/` a desktop, nas e vps. Também não deve nascer dentro de `ansible/roles/`, porque não
é role. A casa natural do arquivo é o stack que o consome: `services/nas/netmap/topology.example.yaml`
como template público e o valor real na instância. A localização definitiva é decisão de arquitetura
e vira item próprio; até lá, este documento e o exemplo são a referência.

## Avaliação de programas existentes

A restrição principal é não instalar nada no Huawei e no Deco. A segunda é o princípio de menos
código próprio: uma plataforma nova só entra se substituir, com vantagem clara, o que o repo já tem.
As afirmações de capacidade abaixo vêm da documentação oficial citada; o que não foi confirmado no
equipamento real fica marcado como hipótese.

| programa | o que faz | encaixe no Redemoinho | restrição | veredito |
|---|---|---|---|---|
| NetBox | fonte de verdade de rede, IPAM e DCIM; modela o estado desejado, não o operacional | inspiraria o esquema de entidades e relações | é um segundo banco de dados, com Django e Postgres, e não substitui o catálogo nem a ACL | não adotar como fonte; usar as ideias de modelo |
| LibreNMS | descoberta e monitoramento por SNMP, com ARP e ICMP como apoio | poderia medir hosts e portas | depende de SNMP ou de ping; o Huawei e o Deco podem não expor SNMP, e não modelam serviço nem ACL | não adotar; no máximo inspiração de sonda |
| Zabbix | monitoramento com agente, SNMP e descoberta de rede | mediria disponibilidade | agente ou SNMP, instalação pesada e sobreposição com Kuma e Beszel | não adotar |
| Uptime Kuma | monitor HTTP, TCP, DNS, ICMP e push | já roda no NAS e é a fonte de "está de pé" | não desenha topologia; o mapa de rede é manual, como a própria issue do projeto mostra | manter como evidência, não como modelo |
| Home Assistant | integração UPnP/IGD lê estado do roteador se UPnP estiver ligado | poderia ler WAN e uptime do Deco | exige UPnP ligado no roteador e uma plataforma inteira para uma integração; não garante o Deco | não adotar; sonda UPnP própria é mais barata |
| nmap | descoberta de hosts por ARP, ICMP e TCP; enumera portas | sonda de LAN a partir do NAS ou do desktop | não instala nada no alvo, mas não descobre dono, serviço ou ACL; scan agressivo é desnecessário | adotar como sonda de evidência, com `-sn` e allowlist |
| draw.io | diagrama manual | desenho bonito para pessoa | não é fonte de máquina e divergiria do YAML | não adotar |
| Graphviz ou Mermaid | renderiza grafo a partir de texto | útil para depurar o grafo e gerar DOT | não é fonte e não resolve o isométrico | opcional como saída de depuração |
| Beszel | métricas de CPU, RAM, disco e containers por agente | já roda no NAS e nos agentes | não descobre topologia e depende de agente | manter como evidência |
| AdGuard Home | DNS da casa com log de consulta | evidencia uso de nome e resolução | não é inventário e o log é sensível | manter como evidência |
| Headscale e Tailscale | plano de controle e membership da tailnet | fonte medida de nó, tag, IP e online | só cobre a tailnet, não a LAN nem o físico | manter como evidência autoritativa da tailnet |
| `acl-probe.sh` | confere a policy contra a tailnet | valida a ACL declarada | não cobre LAN nem Huawei/Deco | manter como sonda de ACL |

Conclusão: nenhuma plataforma nova vira fonte. O modelo continua num arquivo declarativo versionado
(JSON ou YAML), com o catálogo, o `people.yaml` e o `vps.yaml` como donos. A medição usa o que já
existe (Tailscale, Kuma, Beszel, AdGuard, Caddy e `acl-probe.sh`) mais uma sonda pequena e opt-in de
ICMP, ARP, DNS, UPnP e nmap. Isso respeita o item 355, não instala nada no Huawei ou no Deco e evita
um segundo banco de dados.

As afirmações abaixo não foram confirmadas no equipamento real e ficam como hipótese, a validar por
sonda ou pela pessoa antes de virarem código:

- o Huawei e o Deco expõem SNMP, TR-064, UPnP/IGD ou página de status que uma sonda possa ler sem
  instalar nada;
- o Deco entrega lease DHCP, tabela ARP ou lista de clientes Wi-Fi consultável de fora;
- a TV responde a ICMP ou só aparece no lease do Deco e no log do Jellyfin;
- o switch citado no doc do NUT é gerenciável e tem SNMP;
- o KVM-over-IP, quando existir, aceita console na tailnet e entra no nobreak.

## Lacunas e o que vira item de backlog

| lacuna | impacto | encaminhamento |
|---|---|---|
| tipos e nomes de entidade ainda são decisão do dono | o `role` do modelo é provisório e não pode gerar código | item 355; não criar item novo |
| não existe arquivo de topologia nem validador do modelo | o aceite do item 380 ainda não está implementado | item de implementação, depois da decisão de tipos e de local |
| local do `topology.yaml` não cabe em `ansible/files/` | pode violar `layer-032` se for criado no lugar errado | decisão de arquitetura; candidato a item |
| API do Redemoinho no NAS tem o caminho de dados no loopback | a aresta `r-api-data` é local e coberta pelo container | aplicado pelo role `api`; sem grant novo |
| VPS não é mais o principal do Redemoinho | o `vps.yaml` não declara o Redemoinho e o deploy não copia a pasta | aplicação da pessoa no NAS |
| Huawei e Deco não expõem estado conhecido | `modem` e `router` ficam `unknown` e o threat model perde a borda física | sonda opt-in de ICMP, DNS, lease, UPnP e TR-064; candidato a item |
| switch, TV, Wi-Fi e visitantes não têm inventário | o caminho físico fica incompleto | decisão de inventário e sonda de ARP/lease; candidato a item |
| KVM não existe | o console fora de banda é só desenho | item de hardware do dono; não criar item de código |
| valores de gateway, modem, TV e celular não estão na instância | o modelo não resolve todos os `ref:` | acrescentar valor na instância ou manter `null`; candidato a item pequeno |
| ameaça MITRE ainda não é gerada a partir do modelo | o Redemoinho e o threat model não compartilham a mesma fonte | item de integração com `arch-137`; candidato |
| o isométrico v2 ainda não consome o modelo | o Redemoinho continua sem estado por nó | item do Redemoinho; candidato |

Nenhum item novo foi criado nesta fatia. O item 380 continua aberto e recebe o estado com os
caminhos e o que ficou pendente.

## Fontes consultadas

- NetBox Labs, documentação do NetBox: <https://netboxlabs.com/docs/netbox/>
- LibreNMS, descoberta automática por SNMP, ARP e ICMP: <https://docs.librenms.org/Extensions/Auto-Discovery/>
- Zabbix, regra de descoberta de rede: <https://www.zabbix.com/documentation/current/en/manual/discovery/network_discovery/rule>
- Uptime Kuma, repositório e limites de mapa de rede: <https://github.com/louislam/uptime-kuma> e <https://github.com/louislam/uptime-kuma/issues/2410>
- Home Assistant, integração UPnP/IGD: <https://www.home-assistant.io/integrations/upnp/>
- Nmap, descoberta de hosts: <https://nmap.org/book/man-host-discovery.html>
- draw.io, diagrama manual: <https://www.drawio.com/>
