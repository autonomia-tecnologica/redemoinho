# Avaliação: o Redemoinho já é "uma rede inteira em uma pasta"?

Régua: o `MANIFESTO.md` da raiz, que fica acima do `ARCH.md` na cadeia de custódia, e a descrição do
README.
Este documento é uma foto do dia; o que está em aberto mora no backlog (fora do git), com os
números citados abaixo.

> Atualização posterior: `hosts/` foi dissolvido; a config da máquina está em `ansible/files/` e os
> scripts em `ansible/scripts/`. As menções a `hosts/` abaixo são históricas.

## 1. Veredito

O projeto está no caminho certo e a base é boa, mas ainda não é uma rede em pasta: hoje é uma
pasta que **descreve** a rede, e só parte dela **aplica** a rede.

O que já está bom:

- As camadas (`apps`, `services`, `hosts`, `tools`, `dotfiles`, `brand`, `ansible`) têm dono e regra
  escrita, e testes que travam o desenho (`tests/test_architecture.py`, `test_arch_contract.py`).
- O público está separado do pessoal: valor real só na `instance/`, segredo só no cofre sops, e o
  histórico público foi reescrito sem dado pessoal.
- O Ansible tem um molde seguro: nada roda sem a instância pedir (opt-in), ação perigosa só com tag
  explícita, firewall da VPS com volta automática em 120 s.
- O NAS já converge pelo Ansible.

O que falta para ser "rede em pasta":

- **Dois motores convivendo.** O motor antigo (`tools/deploy-kit` + `deploy.yaml` + `deploy_runner.py`)
  e o Ansible descrevem a mesma máquina. No desktop o `deploy.yaml` declara bem mais do que o Ansible
  aplica: a unit do usuário `gamer`, `/etc/default/grub`, o firewall (`/etc/nftables.conf`), o stack
  `beszel`, 9 units de usuário (a instância liga só uma) e 9 pacotes. Quem roda só o playbook fica
  sem eles (itens 336, 337, 338).
- **O desktop ainda não é uma "distro".** Pacotes de ícone, cursor, fonte e menu dependem da lista
  pessoal da instância; não existe uma prova de que "Arch base + playbook = desktop completo"
  (itens 326 e 342; a VM do `tools/desktop/redemoinho-cli/emulation` serve de banco de prova).
- **Valores da máquina em mais de um lugar** (item 338) e nenhum comando para mudá-los sem editar
  YAML (item 339, `redemoinho set`/`secret`).
- **Firmware e aparelhos** (roteador, KVM, nobreak, impressora) estão no MANIFESTO e não estão no
  repo (item 345).

Legado e duplicado encontrado:

- As pastas com os nomes antigos do desktop, da VPS e do `deploy_kit` dentro de `hosts/`, no checkout: **não estão no git**, só têm
  cache (`__pycache__`, `.pytest_cache`) e pastas `.claude` vazias. São restos dos nomes antigos e
  podem ser apagados (comando na pendência; a sessão não teve permissão de apagar).
- A instância tem o mesmo resto: as pastas antigas do desktop (com um playbook antigo) e da VPS,
  ao lado de `desktop` e `vps` (item 343).
- `dotfiles/home/.zshrc`: cópia velha, fora do git, diferente da que o `~/.zshrc` usa; é dado pessoal
  esperando um `git add` errado (item 344).
- O motor antigo de deploy e o `ansible/scripts/nas/deploy.py` seguem no repo até o 327.
- A tabela de camadas do `ARCH.md` cita `workshop/`, pasta que não existe (item 312).

Riscos, do maior para o menor:

1. **VPS: perder o acesso.** O ssh vai ficar só pela tailnet, e o servidor da tailnet (Headscale)
   roda na própria VPS. Se ele cair, só sobra o console do provedor. O role `ssh_lock` checa bem
   antes de trocar, mas não tem a volta automática que o `firewall` tem. Nada deve ser aplicado na
   VPS antes dos itens 334 (trava) e 335 (decisão do caminho de volta).
2. **Desktop martelando o NAS.** As units de usuário instaladas apontam para a pasta antiga
   do desktop, que não existe mais; três delas (sshfs e túnel) ficaram em loop de reinício com a chave recusada
   pelo NAS (contador perto de 2.932), o que provavelmente causou o `kex_exchange_identification`
   no sshd do NAS (item 333, junto com a troca de chave do 296).
3. **Sudo sem senha** no NAS (210, pronto, falta aplicar) e na VPS (310).
4. **Freios da IA escritos mas não aplicados** na máquina (307, 308).

## 2. O que mudou no backlog

Antes: 54 itens. Depois: 57 (53 despacháveis/a refinar + 4 em `Outros`). Próximo id: 349.

Removidos (13), conferidos no código e nos commits:

| id | por quê |
|---|---|
| 316 | histórico público reescrito e árvore sem dado pessoal (feito) |
| 320 | Lauda fora do público (`415a338a`) |
| 328 | `.zshrc` fora do público (`e61b9f11`), snippet `dotfiles/shell/redemoinho.zsh`, `~/.zshrc` já aponta para a instância |
| 329 | só `arch-base.txt` no público; o snapshot grava na instância |
| 330 | manifesto público só com `input-method` e afins; o pessoal está na instância |
| 303 | CLI única entregue (`tools/desktop/redemoinho-cli`); o resto (nome das pastas `ai-workspace`) virou o 347 |
| 331 | a pasta do desktop virou `ansible/files/desktop`; nenhum nome de arquivo ou projeto com o nome do usuário |
| 289 | `nwg-menu` e `qt6ct` instalados (`pacman -Q`) |
| 193 | VM vitrine entregue (`1c8c8b9a`, `tools/desktop-vm`) |
| 323 | `redemoinho deploy` entregue e provado no NAS |
| 175, 184, 291 | os três só esperavam o mesmo deploy da VPS: juntados no 348 |

Criados (16): 333 (parar o loop das units), 334 (trava de acesso da VPS), 335 (caminho de volta da
VPS, a refinar), 336 (o que o `deploy.yaml` declara e o Ansible não aplica), 337 (firewall do
desktop no Ansible), 338 (um lugar só para os valores, a refinar), 339 (`redemoinho set`/`secret`, a
refinar), 340 (barra do Sway que pisca), 341 (Ctrl+Alt+setas como corredor, a refinar), 342 (tema,
ícones e fontes no playbook), 343 (pastas antigas na instância), 344 (`.zshrc` solto),
345 (firmware, a refinar), 346 (lugar do MANIFESTO, a refinar), 347 (pastas `ai-workspace`, a
refinar), 348 (deploy pendente da VPS, ex-175/184/291).

Reescritos: 326 virou o guarda-chuva "desktop 100% em playbook"; 324 ficou só com o que falta no NAS.

Reordenados: `## Refinadas` agora é por prioridade (`P0` a `P3`) em vez de por área. Mudanças de
prioridade: 325 (VPS por Ansible) P2→P1; 300 (Kotlin) P0→P2; 302 e 305 P0→P1; 273 P1→P2; 327 P3→P2.
Caminhos antigos de `hosts/` trocados pelos atuais (`ansible/files/desktop/`, `ansible/files/vps/`,
`tools/deploy-kit/`). Categorias fora das três oficiais (`Infra`, `Arquitetura (VM)` e afins) normalizadas, e
dependências entre categorias diferentes desfeitas; `redemoinho backlog check` passa.

## 3. O que foi consertado agora

- `ansible/files/desktop/deploy.yaml` sem `/home/exemplo`: os caminhos da home são `~/`, e o motor
  (`tools/deploy-kit/deploy_kit/manifest.py`) troca `~` pela home de quem roda. Por ssh o `~` é
  recusado, de propósito (lá a home é de outra máquina).
- Units do desktop sem `/home/exemplo`: `%h` (a home, no systemd) no Caddy, no spotdl e no
  `torrents-mount`, que monta `nas:Downloads` (a home do usuário do NAS, como o doc já dizia) em
  `~/Torrents`.
- As três units que falam com o NAS por ssh param depois de 5 falhas em 10 minutos: chave recusada
  não vira mais um loop que enche o NAS.
- Testes novos (`tests/tools/desktop/redemoinho-cli/deploy/desktop/test_deploy_plan.py`): reprovam home fixa no estado do
  desktop, reprovam unit de ssh sem teto de reinício e conferem o `~` local e a recusa por ssh.
- `docs/ansible/files/desktop.md` explica o teto e o `~`.
- Validação: `ansible/scripts/desktop` 213 ok; `root` 70 ok; `ansible` 51 ok; `ansible/files/nas` 1 falha de
  ambiente (o sandbox não deixa criar pasta em `~/.cache`, teste do hardlink). Achado à
  parte, de antes desta mudança: em `ansible/scripts/vps`, `test_committed_policy_matches_render`
  falha porque a policy commitada da tailnet não bate com o render (uma porta do NAS mudou no
  catálogo e a policy não foi regerada). O sandbox não
  deixa escrever em `~/.cache` (suítes de dotfiles têm erros de ambiente conhecidos; não rodadas).

O que não deu para fazer: apagar as três pastas antigas de `hosts/` (a
permissão foi negada) e mexer nas units instaladas (é da pessoa). Os dois estão na pendência
`/tmp/pendencia-avaliacao.sh`.

## 4. As 5 coisas que dependem do dono

1. **Parar o loop no NAS:** rodar `bash /tmp/pendencia-avaliacao.sh` (para as três units, lista os
   links quebrados e apaga as pastas de cache), e depois aplicar a chave nova no NAS (296) antes de
   religar as units.
2. **Decidir o caminho de volta da VPS (335)** antes de qualquer apply nela: console do provedor
   testado, 22 pública com chave e IP de casa, ou um segundo servidor de tailnet.
3. **Decidir a fonte dos valores de cada máquina (338):** `host_vars` da instância (recomendado) ou o
   `deploy.yaml`. Isso destrava o desktop como "distro" (336, 337, 326) e a CLI `set`/`secret` (339).
4. **Aplicar o que já está pronto e só espera você:** sudoers do NAS (210), freios da IA (307, 308),
   unit root do backup (309).
5. **MANIFESTO:** o lugar dele está decidido (topo da cadeia de custódia do `ARCH.md`, citado em
   texto, sem link; a allowlist de markdown entra depois do commit do dono, item 346). Segue em
   aberto o modelo do Ctrl+Alt+setas (341) e o conflito de escopo: o MANIFESTO põe firmware de
   dispositivos eletrônicos na pasta, e o `ARCH.md` diz só "firmware do que nós construímos" (345).
