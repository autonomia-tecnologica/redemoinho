# Infraestrutura

> Infra pessoal do Fulano Exemplo — **tudo como código**.
>
> **Esta pasta era `~/bill/infra/` e mudou de casa em 2026-09-25**, quando a
> sandbox antiga foi aposentada e deletada. O conteúdo veio inteiro; o que mudou
> foi o lugar. Este repositório é o backup dela: `Fulano Exemplo/infraestrutura`.
>
> **Os `dotfiles/` saíram daqui em 2026-09-27.** Viraram `~/Codes/redemoinho/dotfiles/`,
> dentro da instância do AT: o `~/.zshrc`, o `env/manifest.yaml` e o cofre do age
> apontam para lá agora, e o nome `dotfiles` morreu.
>
> **A caixa `infra-01` não existe mais (2026-09-16).** O que este repo guarda
> dela é a **CAPACIDADE DE CRIÁ-LA**: o `terraform/`, o `cloud-init/` e o
> `scripts/bootstrap.sh` ficam, e a sequência de recriação abaixo segue válida.
> O que saiu foi o **papel 2** (host sempre-ligado das sessões de Claude Code —
> `bill claude` foi removido) e todo o rastro de existência da máquina (a linha
> em `machines.jsonl`, o token `gh` dela, a chave SSH e o bloco do
> `~/.ssh/config`). **O perfil que roda hoje é o do `desktop`**, em
> `hosts/desktop/`.
>
> **Papel 1 — servidor pessoal genérico:** *N* serviços em Docker, um ingress
> (Caddy), acesso privado via Tailnet. Nenhuma porta pública.
> Identidade/endereços das máquinas da rede vivem no
> `machines.jsonl`/`cryptography_keys.jsonl` — que morreram com a sandbox e hoje
> estão no arquivo morto, cifrados, em `Backup/bill-poc-git.tar.gz.age`
> (`git show 494e3a5:data/machines.jsonl`). Não repetir aqui (2026-09-05).

## Dois hosts (2026-09-16)

O repo passou a ter **dois perfis de host**. A raiz continua sendo a caixa remota.

| host | onde mora | ingress | como publica |
|---|---|---|---|
| **infra-01** (Oracle) | a **raiz** deste repo | `Caddyfile` + `compose.yaml` | Tailscale Serve — TLS do próprio Tailscale, roteamento por **path** (`/languagetool`) |
| **desktop** (desktop) | **`hosts/desktop/`** | `hosts/desktop/Caddyfile` + `compose.yaml` | **CA interna** do Caddy — roteamento por **host** (`bill.desktop.internal`) |

Os arquivos da infra-01 **não se moveram**: a sequência de recriação dela
(`tofu apply` → `bootstrap.sh` → `claude-host.sh`, com `/opt/infra`) segue válida
byte a byte.

O perfil do `desktop` difere em dois pontos, e os dois são deliberados:

- **O conteúdo roda desta pasta**, não de uma cópia em `/opt` — uma segunda
  cópia criaria duas fontes de verdade (a regra do "uma fonte por vez"). Era o
  sandbox quando havia sandbox; desde 2026-09-25 é `~/Infraestrutura`.
- **O TLS é nosso.** A CA interna vive no volume `caddy_data`; o nome
  (`desktop.internal`) só resolve na tailnet, pelo split DNS que existia em
  `Infra/tailnet/` (removido na ). Nada de `tailscale funnel` em lugar nenhum.

O perfil tem README próprio (`hosts/desktop/README.md`) com os comandos exatos:
subir, exportar e confiar no CA, e conferir. (O usuário/token do ntfy que ele
documenta só é preciso se um dia a auth própria do ntfy voltar — hoje o tópico é
anônimo, guardado pela tailnet.)

### O único passo que não é código

Criar o **OAuth client** do Tailscale (scope `dns`) exige sessão no console —
mesmo tipo de passo irreduzível que o `tailscale up` (URL de auth) e o
`gh auth login --with-token` já exigem. O passo a passo que existia em `Infra/tailnet/`
foi removido na  (o DNS da tailnet hoje é à mão, na Cloudflare).

### Linger no desktop

```sh
sudo loginctl enable-linger desktop
```

Sem isso, o `bill-webapp`, o `languagetool` e o timer do `bill notify` **morrem
no logout e não sobem no boot** — o pior modo de falha possível para uma caixa
que deveria estar sempre ligada.

### Exposição LAN dos serviços que ainda são nativos

`hosts/desktop/firewall/desktop-lan-close.nft` fecha a LAN dos serviços de mídia
**enquanto** eles não migram para container — e essa migração é **estudada**, não
executada, em `docs/midia-migracao.md`. A regra é provisória, reversível com um
comando (`systemctl stop desktop-lan-close`) e tem duas verdades que precisam
estar claras: **não cobre container** (porta publicada em `0.0.0.0` passa por
DNAT, e o hook `input` não a vê) e **é deny-list** (serviço nativo novo numa
porta nova não está coberto).

## Arquitetura (papel 1 — serviços)

```
celular/laptop (Tailscale)
        │  WireGuard — só seus aparelhos
        ▼
infra-01 (Oracle Free Tier, ARM) ── Tailscale Serve ── https://infra-01.<nome-da-tailnet>
        │                        (TLS + identidade da tailnet)
        ▼
Caddy (127.0.0.1:8080)   ← ingress/roteador, HTTP puro interno
        │
        ├── /languagetool → languagetool (container)
        └── /            → www/index.html (landing + UI do corretor)
```

- **Tailscale Serve** termina o HTTPS e entrega a identidade (certificado MagicDNS da tailnet, só ela alcança).
- **Caddy** é o ingress: roteia por path/host para cada serviço. Serviço novo = 1 bloco no compose + 1 bloco no Caddyfile.
- **Nenhum serviço publica porta pública**: o LT nem sai do container. Caddy só escuta em `127.0.0.1`.

## Papel 2 — host de Claude Code (*este papel morreu em 2026-09-16*)

A caixa é o **host sempre-ligado** das sessões de Claude Code (premissa da #13): o cliente (`bill claude`, na sandbox bill — num clone cru, `./bootstrap machine claude`) faz `ssh + tmux` para cá e abre o claude **dentro de `~/bill`** — onde os arquivos dos submódulos existem. Sessões iniciadas do celular (Termux) seguem por esta caixa, não pelo desktop.

O que este repo versiona para o papel 2: **`scripts/claude-host.sh`** — provisão idempotente, sem segredo, do lado da caixa (ver cabeçalho do script):
- pacotes base do papel (`tmux jq curl git gh`);
- hardening de sshd: escuta **só no IP da tailnet** (override do `ssh.socket` + `sshd_config.d/99-tailnet-only.conf`), defesa em profundidade;
- instala o **claude** (build nativo) para o usuário da caixa quando ausente;
- garante a sandbox `~/bill` (um repo só: os três submódulos viraram pastas em 2026-09-16).

**O que NÃO está aqui (segredo/declarado):** `CLAUDE.md` e `skills/` **não** são mais declarados do `~/.claude` — desde 2026-09-08 eles vivem **na sandbox** (raiz `CLAUDE.md` + `.claude/skills/`) e a caixa os recebe junto com o clone (o `/sync` mantém fresco). **Só o `settings.json`** do `~/.claude` permanece "declarado/segredo" — carrega o token do anthropic, e a chave age é **só do desktop** (`Config/`). Fluxo: o desktop decripta/gera localmente (engine do `Config/`) e **empurra** só ele para a caixa. `gh` na caixa é auth **manual** (`gh auth login --with-token`, fine-grained — #16; o valor nunca passa por chat nem pelo vault).

**Recriar o papel 2 numa caixa nova** (sequência): `tofu apply` (cria a VM) → `bootstrap.sh` (papel 1) → `gh auth login --with-token` (uma vez, na caixa) → `bash scripts/claude-host.sh` → no desktop, empurrar **só o `settings.json`** do `~/.claude` (skills/CLAUDE.md já vêm do clone da sandbox) → validar com `bill claude` (sandbox).

## Layout

```
infra/
├── README.md                    ← você está aqui
├── compose.yaml                 ← stack (caddy + languagetool + …)
├── Caddyfile                    ← rotas do ingress
├── www/index.html               ← landing/índice dos serviços + UI do corretor
├── cloud-init/user-data.yaml    ← bootstrap do VPS (docker + tailscale)
├── terraform/                   ← OpenTofu: VCN + subnet + instância (papel canônico)
└── scripts/
    ├── bootstrap.sh             ← papel 1 (pós-provisão: tailscale + compose + serve)
    └── claude-host.sh           ← papel 2 (host de Claude Code, idempotente)
```

## Serviços (atual)

| serviço | o que é | config |
|---|---|---|
| `languagetool` | corretor gramatical privado | bloco no `compose.yaml` + rota `/languagetool` no `Caddyfile` |
| landing (`www/`) | índice dos serviços na raiz + UI do corretor (cliente) | `www/index.html` servido pelo Caddy em `/` |

O próximo serviço segue o mesmo formato — ver **"Como adicionar um serviço"**.

## Região (Home Region)

Decidida: **Frankfurt (`eu-frankfurt-1`)** — confiável e fora dos EUA (GDPR).

- **Por quê:** A1 free não é garantido em lugar nenhum, mas Frankfurt/Londres têm a melhor disponibilidade ARM reportada. Frankfurt é **UE** — coerente com o registro de privacidade.
- **Custo:** ~+150–250ms do Brasil — imperceptível para o LanguageTool.
- **Por que não São Paulo:** capacidade free do A1 lá é loteria; a Home Region é **única e fixa** (a Oracle desaconselha múltiplas contas).
- **Se latência importar de verdade:** caminho sancionado é upgrade **pay as you go** (Always Free continua grátis) com alarme de custo — **nunca** conta nova.

## Provisionar a instância (OpenTofu — caminho canônico)

A criação da VM é código (`terraform/`) — nada de clicar no console além do cadastro e credenciais. Pré-requisito: `~/.oci/config` com teus OCIDs + API key (o provider OCI lê de lá).

```sh
cd terraform
tofu init
tofu plan  -var="compartment_ocid=<tenancy OCID>"   # confere antes de aplicar
tofu apply -var="compartment_ocid=<tenancy OCID>"   # sobe VCN + security list + instância
tofu output ssh                                     # mostra o SSH pro IP público
```

- Se der *out of host capacity* no AD 1: re-tenta com `-var="ad_number=2"` (ou 3).
- O tofu injeta a `user_data` (`cloud-init/user-data.yaml`) e a tua chave SSH (`ssh_authorized_keys`, da lista local `~/.ssh/{infra_ed25519,id_ed25519,...}.pub`).
- Security list: **só 22 público** no create; depois a porta 22 da VPS é fechada (o ssh da caixa passa a viver só na tailnet — `claude-host.sh`). Os passos de console do início (colar chave, user-data) são o **equivalente legado**; o tofu reproduz tudo isso em código.

## Passo a passo (recriar a caixa)

1. `cd terraform && tofu apply -var="compartment_ocid=..."` (ou recriar no console com o `user-data.yaml` colado em *Advanced options*).
2. Primeiro SSH com a chave da Oracle: `ssh ubuntu@<IP>`.
3. **Papel 1:** `git clone <repo> /tmp/infra && bash /tmp/infra/scripts/bootstrap.sh` → `tailscale up` (URL de auth no terminal) → repo em `/opt/infra` → `compose up -d` → `serve`.
   **A URL de clone está MORTA (2026-09-16):** o `infra` era um repo no GitHub e virou pasta da sandbox `bill`, sem remote próprio — e a sandbox também saiu do GitHub. **Recriar a caixa não tem de onde clonar** até existir um servidor de git, e é isso que a tarefa de infra em aberto tem de preencher. Os passos abaixo seguem certos em tudo o mais.
4. **Papel 2:** `gh auth login --with-token` (uma vez; token nunca no chat) → `bash /tmp/infra/scripts/claude-host.sh`.
5. **Desktop (dono do age):** empurrar **só o `settings.json`** (decriptado localmente; `CLAUDE.md`/`skills/` já vêm do clone da sandbox) e validar: `bill claude` (sandbox) conecta.

## Acessar (papel 1)

- `sudo tailscale serve status` imprime a URL: `https://<host>.<nome-da-tailnet>` — a raiz lista os serviços.
- **A caixa não está de pé** (2026-09-16): não há URL para acessar. Recriá-la é a sequência abaixo; a landing e o LanguageTool rodam no `desktop`.
- Primeiro boot do LanguageTool é **lento** (baixa modelos) — dê 1–3 min.
- Teste: `curl "https://<host>.<nome-da-tailnet>/languagetool/v2/check?language=pt-BR&text=isto esta erado"`.
- No celular: app Tailscale **conectado** → abrir a mesma URL no navegador.

## Acessar (papel 2)

- Do desktop ou do celular: `bill claude` na sandbox bill (ssh+tmux; attach-or-create). Usuário da caixa: `ubuntu` (o desktop usa `~/.ssh/infra_ed25519`).
- O ssh **interativo** que chega na caixa cai direto na sandbox (`~/bill`) por um bloco idempotente que `claude-host.sh` anexa ao `~/.bashrc` — console local/scp intocados.

## Privacidade (registro)

- **Tailscale** entrou no `services.jsonl` do bill: o plano de coordenação vê metadata da tailnet, não o conteúdo (WireGuard). Se um dia incomodar: **Headscale** self-hostado.
- **Oracle** (VM), **GitHub** (repos) e **Docker Hub** (imagens) também registrados.
- Zero porta pública ⇒ serviços e ssh só alcançáveis por aparelhos autenticados na tailnet.

## Como adicionar um serviço

1. Bloco novo no `compose.yaml`, **sem** `ports:` (interno na rede `ingress`).
2. Rota nova no `Caddyfile`: `handle_path /caminho/* { reverse_proxy nome:porta }`.
3. `sudo docker compose up -d` no `/opt/infra` (atualiza o papel 1 na caixa).

## Notas — serviço atual (LanguageTool)

- Se o `erikvl87/languagetool` regredir (houve relato em 2025 com o corretor ortográfico), fallback é `meyayl/docker-languagetool` — mesma config, troca a imagem no compose.
- Considerar **fixar a tag** da imagem depois do primeiro boot bom (`docker images`).

## Notas — a caixa (genérica)

- Se a Oracle reclamar a instância free: recriar é rodar este repo de novo — `tofu apply` + `bootstrap.sh` (papel 1) + `claude-host.sh` (papel 2). É pra isso que é código.
- Escrita concorrente nos mesmos repos entre desktop e caixa: evitar (lição do Obsidian) — a **fonte única por vez**; a caixa sincroniza via `/sync`, não por este papel.
