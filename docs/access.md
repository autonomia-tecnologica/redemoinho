# Papéis e acesso

## Papéis

| papel | máquina hoje | para que serve |
|---|---|---|
| `trusted_device` | desktop, celular pessoal | onde a pessoa trabalha |
| `untrusted_device` | celular de jogo, aparelho de visita | só é alcançado ou usa os apps |
| `local_untrusted_device` | TV | só usa os apps, na rede de casa, fora da tailnet |
| `local_server` | nas | dados, serviços, Authelia e API |
| `border_server` | vps | porta para a internet e coordenação da tailnet |

`authority` é um atributo de um único `trusted_device` (o desktop): assina certificados e concede
prazo ao agente de IA. O celular é confiável e não assina.

Pessoa e aparelho são eixos separados. `guest` é pessoa; `untrusted_device` é aparelho. O agente não
tem regra própria: só faz o que o `admin` conceder, com prazo, e nunca assina nem concede.

## O que o modelo garante hoje

`tests/test_access.py` confere as invariantes do modelo e que os `grants` da política do headscale
são exatamente os `flows` e `groups` dele. Mudou a rede, muda o modelo.

**Ainda não é aplicado:** SSH, `sudo`, o Authelia e a API não consultam `access/model.py`. A política
da tailnet também dá a `group:admins` acesso total a partir de qualquer nó sem tag.

A rede de casa não está no modelo: o firewall do NAS aceita de qualquer aparelho dela SSH (22), DNS,
streaming (8096) e impressão (631). A TV alcança a porta do SSH, protegida só pela chave.

## Login da CLI

`redemoinho auth login` abre o navegador na API do Redemoinho, que leva ao Authelia. A senha é pedida
sempre (`prompt=login`, e a API confere o `auth_time`), mesmo com o portal aberto. A concessão:

- dura 1 hora e acaba em `redemoinho auth logout` ou quando a API reinicia;
- só vale junto com o certificado de admin do desktop (`~/.config/redemoinho-api`);
- só sai para `group:admins`;
- fica em `$XDG_RUNTIME_DIR/redemoinho/grant.json` (0600). **Durante essa hora, qualquer programa do
  seu usuário a usa**, inclusive a sessão de IA: é para isso que ela serve.

Hoje ela libera uma coisa, criar lembrete (`redemoinho reminder add "texto" --at 18:30`), numa lista de
tarefas do Radicale que já exista. SSH, sudo e deploy continuam como antes.

Para ligar, depois do merge: `redemoinho deploy nas` (gera o segredo do cliente OIDC, atualiza o Authelia
e sobe a API). Exige a API ligada (`api_enabled`) e `api_url` em `instance/apps/redemoinho/config.json`.

## Em aberto

- `redemoinho auth login`: a API manda para o Authelia; SSH e `sudo` por certificado curto, assinado
  na máquina com `authority` depois de aprovação local.
- Qual emissor usar (o `step-ca` é candidato, sem teste com o Authelia).

## Nomes que continuam por máquina

São estado instalado ou apelido, e trocar exige migrar a máquina viva: nomes de host e inventário
(`nas`, `vps`, `desktop`), `redemoinho deploy <máquina>`, tags da tailnet (`tag:homenas`,
`tag:homedesktop`, `tag:proxy`), chaves do cofre, units e pastas em `/etc` e `/var`, e o playbook
`nas.yml`.

## Aplicar a troca de nomes

A ordem importa: o código novo não funciona com a instância antiga, e os links do desktop apontam
para os caminhos antigos até o deploy.

1. Depois do merge, na máquina com `authority`:
   `git pull && python3 access/migrate_instance.py instance` (só mostra).
2. Com o `instance/` commitado, repita com `--apply`, revise o `git diff` e commite.
3. `redemoinho deploy desktop` (refaz os links das units de usuário).
4. No `nas` e na `vps`, `redemoinho deploy <máquina> --check` antes. As pastas em
   `/srv/redemoinho/services/` mudam de nome: confira se algum `.env` ou dado não versionado ficou na
   pasta antiga (`stack_keep_env`) antes de aplicar.

Voltar: `git revert` do merge e do commit da instância, e o mesmo deploy.

## SSH com login

Com `local_server_ssh_login: true` na instância e `ssh_host` em `apps/redemoinho/config.json`,
`redemoinho auth login` sobe um **nó de sessão** (um segundo Tailscale, sem root, em memória) e faz
o SSH para o NAS por ele. A policy usa o *check mode* do Headscale: só um nó de pessoa do grupo
`admins`, depois do Authelia, por 1h. `redemoinho deploy nas` usa esse nó, sem chave e sem senha de
sudo. `auth logout` derruba o nó; o systemd derruba sozinho em 1h.
O login não cobre a VPS: nesse deploy o NAS não usa sudo lá e segue com o digest do Headscale que já
tem. Digest novo na VPS (segredo trocado) pede um `deploy nas` sem sessão.

- `redemoinho status` e `redemoinho logs NOME [--unit]` leem o NAS por esse nó (só leitura).
- `redemoinho ssh nas` abre o terminal no NAS; sem sessão, faz só o login do SSH (sem a API).
  `redemoinho scp [-r] ORIGEM DESTINO` copia arquivos pelo mesmo caminho (`nas:caminho` é o lado do NAS).
- O desktop continua com a tag dele; nada muda nas outras rotas.
- Durante a hora, qualquer programa do usuário neste desktop (inclusive a IA) tem root no NAS.
- O NOPASSWD vale para a conta `admin` por qualquer porta. O `sshd` da rede local ainda aceita a
  chave fixa: é a entrada de emergência e, enquanto existir, o login não é a única porta.
- SSH comum do desktop para o NAS pela tailnet (git da instância, sshfs) passa a ser negado.
- Instalar, uma vez: `redemoinho deploy vps && redemoinho deploy nas`.
