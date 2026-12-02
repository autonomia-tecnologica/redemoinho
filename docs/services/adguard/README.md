# AdGuard Home (DNS da casa)

 do BACKLOG. Roda no NAS (`ssh nas`), container próprio, `network_mode: host`. Imagem
`adguard/adguardhome:v1.0.0` (tag exata; estável mais nova em 29/11/2026).

## O que faz

- Responde a 53 para a LAN (`<ip-nas-lan>` IPv4 e `<dns-ipv6-ll>` IPv6 link-local, na `enp3s0`) e a tailnet.
  Clientes permitidos (`allowed_clients`): `<rede-lan>`, `fe80::/10`, `<IP-tailnet-VPS>/10`, loopback.
  O nftables (`hosts/nas/etc/nftables.conf`) deixa a 53 só desses; o resto cai.
- Bloqueio: lista AdGuard DNS filter (id 1, ligada por padrão) e duas regras próprias para a TV Samsung:
  `||samsungacr.com^` e `||samsungads.com^`. A lista de telemetria Tizen é a validar na TV ().
- Upstream: `tls://dns.quad9.net` (DoT, porta 853), bootstrap `9.9.9.9` e `149.112.112.112`. DNSSEC ligado,
  cache otimista ligado.
- Painel: `127.0.0.1:3000` no NAS, servido pelo Caddy do NAS em `adguard.<dominio>` só pelo IP da tailnet
  (gate de IP admin + login pelo Authelia, `login: authelia`). Sem usuário próprio no AdGuard
  (`users: []` no `AdGuardHome.yaml`): não há tela de login da casa. Da LAN (`<ip-nas-lan>:3000` e
  `https://adguard.<dominio>` pelo IP da LAN) não responde.
- Sem secundário de propósito (decisão do <usuario>): NAS fora = casa sem DNS.

## Arquivos

- `compose.yaml`: o stack, conferido pelo `python3 hosts/nas/deploy.py --check`.
- `AdGuardHome.yaml` não é espelhado: é gerado e reescrito pelo AdGuard (sem usuário: `users: []`).
  Vive em `~/Apps/adguard/conf/` (dono 950:944).
- Dados: `~/Apps/adguard/{conf,work}`. Sem segredo: o painel não tem login próprio (ver Painel).

## Subir e conferir (no NAS)

    docker compose -f /srv/redemoinho/services/adguard/compose.yaml up -d
    docker logs --tail 20 adguard-adguard-1

## Dependências já feitas no NAS ()

- `<dns-ipv6-ll>` no `enp3s0`: `hosts/nas/etc/systemd/system/nas-dns-ll.service` (enabled).
- `/etc/resolv.conf.head` (`hosts/nas/etc/resolv.conf.head`): o host resolve por `9.9.9.9`, sem o AdGuard.
- nftables: regra da 53 para `fe80::/10` na LAN.
- desktop (NetworkManager, "Wired connection 1"): DNS IPv4 `<ip-nas-lan>`, `ignore-auto-dns` nos dois,
  IPv6 sem DNS (o NM não aceita o `<dns-ipv6-ll>%enp7s0` com zona; o RA entregaria também o `fe80::1` da <roteador-principal>).

## Validação (29/11/2026)

Números completos no BACKLOG, . Resumo: `dig` IPv4 e IPv6 do desktop responde;
`doubleclick.net` e `log-config.samsungacr.com` voltam `0.0.0.0` e aparecem no querylog; `ss` mostra o
AdGuard em `9.9.9.9:853`; NAS resolve com o container parado.

## Mexer

- Regras, upstream, clientes: pelo painel (ou API `/control/...`). Não editar o YAML com o container rodando.
- Versão nova: trocar a tag no `compose.yaml` (exata), `docker compose ... up -d`, conferir o log.

## Variáveis no NAS ()

 AdGuard Home: DNS da LAN e da tailnet (IP do NAS na LAN, sem porta extra).

## O que acrescentar ao `.env` no NAS

Um comando por variável, no NAS, como o usuário do serviço. Troque o placeholder pelo valor real
(os valores reais ficam em `instance/services/adguard/site.env`, fora do git):

    echo 'APPS_ROOT=<caminho dos dados do NAS (pasta `Apps` no disco de mídia)>' >> ~/.config/adguard/.env
    echo 'TAILNET_IP_NAS=<IP do NAS na tailnet>' >> ~/.config/adguard/.env

Depois, subir com o `.env` (ver `env.example` ao lado para a lista):

    docker compose --env-file ~/.config/adguard/.env -f /srv/redemoinho/services/adguard/compose.yaml up -d

Sem uma variável, o compose para e diz qual falta (`${VAR:?}`).
