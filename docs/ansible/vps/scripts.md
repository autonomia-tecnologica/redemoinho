# scripts

Ferramentas da VPS e o deploy por SSH. Leem três entradas, cada uma com dono próprio:
`../../desktop/services.yaml` (serviços do desktop; só leitura), `../people.yaml` (pessoas, grupos, tags)
e `../vps.yaml` (catálogo de apps da VPS; os placeholders `192.0.2.x` não são valor da casa). Os
valores reais (domínio, IPs, usuários e suite apps) vêm de `instance/redemoinho.conf`; `deploy.sh`
os passa ao render pelo ambiente. O render usa só biblioteca padrão e PyYAML; `deploy.sh` usa `ssh`,
`tar`, `sops`, `jq` e `python3`.

- `render.py OUT_DIR [--desktop-catalog C] [--people P] [--vps V] [--domain D] [--date AAAA-MM-DD]`: valida as
  três entradas (o validador do catálogo do desktop é carregado de `../../desktop/scripts/render.py`, em
  leitura) e gera em `OUT_DIR`:
  - `internal.caddy`: o Caddy da VPS só atende `apps.` (um site, `reverse_proxy` ao app em loopback com
    `X-VPN-Client-IP`). Os serviços não estão aqui: são do `desktop.caddy` (`../../desktop/`).
  - `policy.hujson`: policy completa do Headscale (grupos de `people.yaml`, `tagOwners`, grants e bloco `tests`).
    Grants: admins para tudo; guest para `tag:homedesktop` e `tag:homenas` em 443 (serviços do desktop e do
    NAS) e para `tag:proxy` em 443 (`apps`); `tag:homedesktop` para `tag:proxy` em 443 e 9091 (Authelia,
    forward_auth do desktop); `tag:homenas` para `tag:proxy` em 443, 9091 e 22 (backup da VPS); `tag:homedesktop` para
    `tag:homenas` em 443 e 22. Não há grant de `tag:proxy` para nenhuma das duas tags. Sem 80. JSON estrito, para o `jq`. A
    cópia versionada em `../host/headscale/` tem de ser igual; o teste `test_committed_policy_matches_render`
    confere. O deploy envia uma versão **sem** `tests` no primeiro deploy (ver "Deploy").
  - `grants.hujson`: só o fragmento de grupos e grants fora do admin.
  - `extra-records.json`: um A por host. Serviço -> IP do nó dele em `nodes` (`desktop` = `<IP-tailnet>`; `node` padrão
    desktop); apps da VPS ->
    `vps_tailnet_ip` (`<IP-tailnet>`). Os nomes `vpn.`, `auth.` e o curinga `*` ficam fora (DNS à mão).
  - `apps.json`: apps (com `label` e `description` do catálogo, quando existem) e `people` (grupos) lidos
    pelo `../host/apps/app.py`. As tags de `tags:` entram em `people` como chaves `tag:...`, que o
    `node-map.sh` usa para pôr nós tagueados nos grupos.
- O lint de portas (todo `compose.yaml` e `*.service` de `services/*` e `ansible/files/*` contra o catálogo) é do desktop:
  `python3 -I ansible/scripts/desktop/render.py --lint`.
- `deploy.sh`: deploy da VPS por SSH (ver "Deploy"). Lê os valores da casa por `conf_vars.py`
  (`instance/redemoinho.conf`), inclusive `VPS`, `DOMAIN` e `VPS_TAILNET_IP`.
- `conf_vars.py [--json] CHAVE`: imprime um valor do conf único para o `deploy.sh`, reutilizando o
  leitor da CLI; chave ausente sai com código 1 e só o nome, nunca o valor.
- `tests/`:
  - `test_render.py`: entradas (pessoas, tags, IP da VPS, apps), saídas (internal.caddy, policy, grants,
    extra-records, apps.json) e a policy versionada. O `desktop.caddy` e o lint são testados em
    `../../desktop/scripts/tests/`.
  - `test_host_drift.py`: Authelia, Caddy e Headscale escritos à mão batem com o catálogo. Inclui a regra
    two_factor (só `exposure admin` com `login authelia`; `oidc` fica de fora) e os clientes OIDC do
    núcleo. Os clientes e regras de mídia ficam no fragmento do repo extras.
  - `test_render_display.py`: label/description no apps.json, fallback para `name`, validação de `tags:`.
  - `test_host_bin.py`: node-map com tag (desktop -> admins), com headscale falso e `--dry-run`. O gate de IP de
    admin (`admin-ips.caddy`) é do desktop e está testado em `../../desktop/scripts/tests/test_gates.py`.
  - `test_config_restart.py`: reinício por mudança de config (`../cloud-init/config-restart.sh`), sem VPS:
    diretórios temporários, `docker` e `curl` falsos. Confere hash por conteúdo, reinício só do que mudou,
    primeira vez, registro só depois de saudável, caddy nunca reiniciado e segredo fora da saída.
  - `test_redis_session.py`: sessão do Authelia no Redis: serviço `redis` no compose (tag
    exata, rede do host, limites, healthcheck sem senha em argv), `redis/redis.conf` (só loopback,
    AOF, `noeviction`), `session.redis` do Authelia, `gen`/`prepare`/`up` do `bootstrap.sh`,
    `GENERATED` do `deploy.sh`, `cr_files authelia` e varredura de `requirepass` com valor no repo.
  - `test_firewall.py`: ruleset (sem `?*`, sem meter `ct count`, `ssh.nft` dentro da chain), ordem do
    reversor e da confirmação no `bootstrap.sh`/`deploy.sh`, e o ruleset carregado de verdade num
    netns de usuário (ver "Firewall").
  - `nft_lab.py`: o laboratório que o `test_firewall.py` usa (dois clientes em veth, `pub0` e
    `tailscale0`). Só roda dentro de `unshare -rn`; sem userns os testes de laboratório são pulados.
  - Rodar: `pytest ansible/scripts/vps/tests` (pytest não vem no sistema; use um venv).

Na VPS, `../host/bin/node-map.sh` (mapa IP -> user para o app) roda a cada minuto pelo `infra-sync.timer`
(`../cloud-init/units/`). Os gates de IP não são mais da VPS: o `admin-ips.caddy` é gerado no
desktop por `ansible/scripts/desktop/gates.py`.

Exposição do catálogo do desktop: `admin` (Authelia ou OIDC do próprio app, + gate de IP de admin), `guest`
(sem gate de IP; a ACL da tailnet decide: guest e admins; serviço guest com login authelia tem regra one_factor para admins e guest, no núcleo ou no fragmento de mídia),
`local` (sem rota, sem grant). Os `apps` (VPS) têm rota no Caddy da VPS e não têm grant de porta.

## Guest

- `../host/bin/guest-add.sh NOME [--grupos guest] [--nome ...] [--email ...]`: no desktop. Cria o
  usuário no Authelia (dentro de `vpn_authelia_users_yml`, sops, por pipe, grupo `vpn`), registra em `people:` (`../people.yaml`)
  e regenera `host/headscale/policy.hujson`. A senha sai uma vez, no terminal. Depois: `deploy.sh`
  (o `up` reinicia o Authelia sozinho, porque o `users.yml` mudou; sem `docker restart` à mão).
- `../host/bin/guest-revoke.sh NOME [--sem-vps] [--dry-run]`: no desktop. Tira de `people:` (`../people.yaml`) e do `users.yml`,
  regenera a policy e, por SSH, apaga os nós do usuário no Headscale, envia o `users.yml` e roda `bootstrap.sh up`
  na VPS (reinicia o Authelia só porque o `users.yml` mudou).
  Recusa admins.
- `guests.py`: a edição de `people.yaml` e do `users.yml` (usada pelos dois scripts acima e pelos testes).
- `acl-probe.sh [--dry-run] [--ao-vivo] [--como NOME]`: `--dry-run` (padrão) mostra as linhas de `tests` e as rotas
  com o resultado esperado. `--ao-vivo` cria um usuário efêmero (sem grupo) e um nó efêmero por `--como`, e confere
  cada `test` de usuário e cada rota por curl (2xx/3xx ou 403/404). Limites no cabeçalho do script.

## Sudo do admin

- O `admin` pede a senha do sudo. O sudoers (`/etc/sudoers.d/90-infra-admin`, gravado por
  `bootstrap.sh create-admin` ou `sudoers-admin`) tem uma regra com senha para tudo e uma única
  exceção sem senha: `bootstrap.sh status`, a leitura que o deploy roda por último. Não há `NOPASSWD` amplo.
- Senha do admin: definida à mão, como root na VPS (`passwd admin`). Sem ela o sudo do admin não funciona
  e o deploy para na conferência inicial, sem gravar nada.
- O deploy pede essa senha uma vez, no terminal, sem eco. Ela fica só em memória e vai ao remoto pelo
  stdin do `ssh`, como primeira linha do `sudo -S -p ''`; nos passos com dados por pipe (árvore, segredos)
  ela vem antes dos dados. Nunca vai em argv nem em variável de ambiente. Antes de qualquer passo, o deploy
  confere a senha com `sudo -v`; se a VPS recusar, para sem tocar em nada. Sem terminal (cron, pipe), ele recusa.
- Trocar o sudoers de uma VPS que já tem o `admin` (feito uma vez, antes do deploy novo; a ordem importa):
  1. como root na VPS, `passwd admin` (defina a senha do admin);
  2. reaplicar o sudoers sem recriar o usuário, pela chave do root e o script do repo:
     `ssh root@192.0.2.6 "bash -s -- sudoers-admin" < ansible/files/vps/cloud-init/bootstrap.sh`
  3. conferir: `ssh admin@192.0.2.6 'sudo -v'` deve pedir a senha;
  4. só então rodar `deploy.sh`.
  Com o `NOPASSWD:ALL` antigo ainda ativo, o `sudo -S` manda a senha para o stdin do comando (o tar
  da árvore viraria lixo). Por isso o passo 2 vem antes do deploy novo. Se o deploy falhar no tar, o
  sudoers ainda é o antigo: volte ao passo 2.

## Deploy (`deploy.sh`)

Estado-alvo: `../cloud-init/` (`user-data.yaml`, `bootstrap.sh`, `units/`) e `../host/`
(`nftables/`, `fail2ban/`, `bin/`, stack). O `bootstrap.sh` roda na VPS como root; o próprio deploy o
copia para `/srv/infra/cloud-init/`. Cada passo é idempotente. Nada roda sozinho: cada modo é um
comando seu.

Ordem de uso:

1. `deploy.sh --dry-run`: lista arquivos, a policy que será enviada e as chaves de segredo com
   presença (`presente`/`AUSENTE`). Não toca a VPS e não exibe valores.
2. Segredos que faltam: crie cada um pelo popup, `request-secret.sh <chave>` (Biblioteca/Tecnologia/README.md).
   Chaves do deploy: `cloudflare_dns01_token` e `vpn_authelia_users_yml` (o `users.yml` inteiro,
   com hashes; ver exemplo abaixo).
   O gate do desktop não é chave e não vai para a VPS: é arquivo local do desktop.
   O segredo do cliente OIDC do Headscale não é criado à mão: o `bootstrap.sh gen` o gera na VPS.
3. `deploy.sh --bootstrap` (só na 1.ª vez): entra como `root` (pede a senha da VPS) e cria o
   usuário `admin` com a chave de `PUBKEY_FILE` (padrão `~/.ssh/id_ed25519.pub`). Confira
   `ssh admin@<IP-tailnet> true` antes do passo seguinte. O `admin` não tem sudo sem senha: antes do
   passo 4, defina a senha dele na VPS (ver "Sudo do admin" abaixo).
4. `deploy.sh`: pede a senha do sudo do `admin` (ver "Sudo do admin"), sincroniza a árvore (`tar` por SSH); roda `bootstrap.sh prepare` (docker, tailscale,
   sshd só por chave, root sem senha, fail2ban, unattended-upgrades, timer, e por último o nftables);
   abre um ssh NOVO de fora e só então roda `bootstrap.sh confirm-firewall`; grava os segredos por pipe
   (o valor vai pelo stdin do `ssh`, nunca por argv); roda `bootstrap.sh gen` (gera o que
   falta, inclusive o segredo do OIDC do Headscale, o digest e a senha do Redis da sessão), `up`
   (Redis da sessão, Authelia, Caddy, Headscale e apps, nessa ordem; depois reinicia Authelia e
   Headscale só se a config deles mudou, ver "Reinício por mudança de config") e `status`.
   - Firewall (ver "Firewall" abaixo): se o ssh novo falhar, o deploy para antes de confirmar e antes de
     gravar qualquer segredo, e o reversor da VPS desfaz o firewall sozinho em 120 s.
   - A primeira execução envia a policy **sem** `tests`. Eles citam `<usuario>@`, `carla@` e as tags
     `proxy`/`homedesktop`, e o Headscale recusa uma policy que cita usuário ou nó inexistente.
     `--com-testes` envia a versão completa; use depois que o user `<usuario>` existir e a VPS estiver
     na tailnet.
5. Entre com `<usuario>` em `vpn.<dominio>` (login OIDC pelo Authelia) para o user existir no Headscale.
6. `deploy.sh --join-tailnet`: cria chave de uso único (1 h, tag `tag:proxy`) no Headscale, entrega
   ao `tailscale up` por arquivo temporário em `/run` (apagado depois) e confere a tag.
7. Confira a VPS: `curl -s https://vpn.<dominio>/health` (200) e, de fora,
   `nmap -Pn <IP-publico-VPS>` (só 80, 443, 3478/udp e 41641/udp).
8. `deploy.sh --lock-ssh`: só roda se `ssh admin@<IP-tailnet> true` funcionar (IP de `VPS_TAILNET_IP`
   em `instance/redemoinho.conf`). Troca a regra
   da 22 em `ssh.nft` para `tailscale0`, recarrega o nftables e põe `ListenAddress` no IP da tailnet. A
   sessão pela 22 pública cai no reload: abra uma sessão nova pela tailnet antes de sair.

## Reinício por mudança de config

Authelia e Headscale leem a config só na subida, e o `compose up -d` não recria o container quando só
o conteúdo de um bind mount muda. Por isso o `bootstrap.sh up` chama `restart_changed`
(`../cloud-init/config-restart.sh`) depois do compose:

- Authelia: `services/vps/edge/authelia/configuration.yml`, `users.yml` (em `/srv/vpn/authelia/`) e os segredos e digest
  em `/etc/infra/secrets/authelia/` que ele lê, inclusive `authelia_redis_password` (senha do Redis da
  sessão,: mudou, o Authelia reinicia e passa a usar a senha nova).
- Headscale: `host/headscale/config.yaml`, `policy.hujson` e `headscale_oidc_client_secret`.
- Caddy (`Caddyfile`, `internal.caddy`): nunca reinicia; se mudou, `caddy reload` dentro do container (sem queda).

Cada serviço tem um manifesto em `/srv/vpn/.state/<serviço>.manifest` (0700, root): uma linha por arquivo
com o sha256 (ou `ausente`), e o total. Não guarda conteúdo. Na subida:

- Igual ao registrado: não reinicia nada.
- Diferente (ou sem registro, na primeira vez): `docker restart <serviço>`, espera `/health` (Authelia em
  `127.0.0.1:9091/api/health`, Headscale em `127.0.0.1:8080/health`), e só então grava o manifesto novo.
  Se o healthcheck falhar, o `up` para com erro e o registro não muda, então a próxima subida tenta de novo.
- Authelia vem antes do Headscale (o configtest do Headscale exige o issuer no ar).

A saída mostra o serviço, o motivo (`mudou: <nomes dos arquivos>` ou `sem-registro`) e o resultado.
Nunca imprime conteúdo de arquivo. Os hashes são feitos por `sha256sum` sobre o arquivo.

O Redis da sessão fica fora do `restart_changed`: o `up` recria o container dele antes do
Authelia (`--force-recreate`), o que aplica `redis.conf` e a senha derivada pelo `gen`; o AOF em
`$VPN_ROOT/redis` preserva as sessões, então recriar não desloga ninguém.

## Firewall (nftables)

O ruleset é `../host/nftables/infra.nft` (tabela `inet infra`). A regra da porta 22 vem de
`/etc/infra/nftables/ssh.nft`, incluído dentro da chain `input`: antes do lock, `tcp dport 22 accept`
(qualquer interface); depois, `iifname "tailscale0" tcp dport 22 accept`. Não há mais `define` com nome
de interface: `iifname "?*"` não casa nenhuma interface (o `?` é literal) e deixou a 22 fechada.

O prepare carrega o firewall e arma um reversor (`systemd-run --unit=infra-nft-revert --on-active=120`
que roda `nft delete table inet infra`). Ele não habilita o nftables no boot. O deploy abre um ssh novo
e roda `bootstrap.sh confirm-firewall`, que cancela o reversor e só então faz `systemctl enable nftables`.
Sem ssh novo, o reversor desfaz a tabela sozinho e o deploy aborta com mensagem clara.

Não há mais `ct count` no meter das portas 80/443: ele era um teto de 40 conexões simultâneas por IP,
com descarte silencioso (aparece como timeout). Ficaram o limite de novas conexões (30/min, rajada 20)
e o do STUN.

Validação sem root real: `pytest ansible/scripts/vps/tests` carrega o ruleset num netns de usuário
(`unshare -rn`) com dois clientes (público e tailnet) e confere o que cada um alcança nos dois estados e
depois do reversor. O reversor (`systemd-run --on-active`) foi checado com o gerenciador `--user`: o timer
dispara e o `stop` do timer impede o disparo.

Depois do `--lock-ssh`, o SSH só alcança pela tailnet (e a ACL do Headscale filtra quem entra). Para
mudar a policy depois (ex.: incluir `tests`): regere com `render.py`, copie para `../host/headscale/` e
rode `deploy.sh --com-testes`.

## Roteiro de volta: console VNC da VPS

Se o SSH pela tailnet não voltar (ou o sshd não subir após o `--lock-ssh`), o acesso é pelo console VNC
do painel da VPS (break-glass). Não precisa de rede nem de chave SSH:

1. Painel da VPS, VPS `<IP-publico-VPS>`: abrir o console VNC e logar como `root` (senha do painel).
2. Desfazer o lock do SSH: `rm -f /etc/ssh/sshd_config.d/10-infra-listen.conf` e
   `systemctl restart ssh`. O sshd volta a escutar em todas as interfaces.
3. Liberar a 22 pública de novo: `printf 'tcp dport 22 accept\n' > /etc/infra/nftables/ssh.nft` e
   `nft -f /etc/nftables.conf`.
4. Se a tailnet estiver fora: `tailscale up --login-server https://vpn.<dominio>` com uma chave
   nova gerada no Headscale (`docker exec headscale headscale preauthkeys create ...`).
5. Confirme que o `admin` ainda tem a chave em `/home/admin/.ssh/authorized_keys` e teste o SSH de
   fora antes de fechar o console.

Se o nftables estiver bloqueando algo, `nft -f /etc/nftables.conf` recarrega o arquivo do repo. Para
tirar só a tabela sem reabrir o resto: `nft delete table inet infra` (a VPS fica sem firewall
até o próximo carregamento).

## Segredos (só nomes; valores fora do repo)

Ver `host.md`. Exemplo de linha do `users.yml` (não é usuário real; hash com
`docker run --rm authelia/authelia:4.39.28 authelia crypto hash generate argon2`):

```yaml
# users:
#   <usuario>:
#     displayname: "<usuario>"
#     password: "$argon2id$..."   # hash, nunca a senha
#     email: <usuario>@example.test
#     groups: [vpn, admins]
```

## Validação (só o repo)

- `pytest ansible/scripts/desktop/tests`: 39 passando. `pytest ansible/scripts/vps/tests`: 99 passando.
- `python3 -I ansible/scripts/desktop/render.py --lint`: ok. `python3 -I ansible/scripts/vps/render.py <dir>`: gera
  `internal.caddy`, `grants.hujson`, `policy.hujson`, `extra-records.json` e `apps.json` sem erro.
- `scripts/acl-probe.sh --dry-run`: 0 FALHA. `bash -n` em `deploy.sh`, `acl-probe.sh`, `guest-add.sh`, `guest-revoke.sh`.

## Validação desta fatia (sem SSH na VPS)

- `deploy.sh --dry-run`: lista os 27 arquivos (`srv/infra/...`, `srv/vpn/...`), a policy sem `tests`
  e as chaves de segredo com presença (sem valores).
- `nft -c -f` de `../host/nftables/infra.nft` com `ssh.nft` de teste (pré: `tcp dport 22 accept`; pós:
  `iifname "tailscale0" tcp dport 22 accept`): limpo nos dois estados, com `unshare -rn nft -c`.
- `pytest ansible/scripts/vps/tests`: 55 passando (52 anteriores, incluindo 12 do firewall, sendo 3 de laboratório em `unshare -rn`; mais 3 do grant `tag:homedesktop` -> `tag:proxy` 443).
- Ainda não rodado na VPS: `/health` 200, `nmap` de fora, `fail2ban-client status`,
  `nft list table inet infra`, ACME real (wildcard por DNS-01).
