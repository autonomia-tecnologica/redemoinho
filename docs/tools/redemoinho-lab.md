# Laboratório E2E (`redemoinho lab`)

Desenho do laboratório que sobe a rede Redemoinho inteira em VMs para testar o que a suíte
headless comum não alcança: aplicação do Ansible, tailnet, DNS, CA, mTLS do Redemoinho e a
comunicação do app no Waydroid do host.

Não é a VM vitrine do [`redemoinho emulation`](redemoinho-emulation.md), que existe para
demonstração em Windows/macOS, nem o [`redemoinho vm`](redemoinho-vm.md), que sobe uma VM por
vez com a rede presa a um túnel WireGuard. O laboratório é descartável, headless e roda local.

## Objetivo

- Validar a rede como conjunto: VPS, NAS e desktop, com os roles do Ansible aplicados.
- Validar a borda: Headscale, Authelia e Caddy na VPS.
- Validar a casa: Caddy, AdGuard, API do Redemoinho e os serviços do NAS.
- Validar o Redemoinho: APK, enrollment, mTLS, `/api/status`, `/api/alerts` e o vigia de alertas.
- Validar o desktop: Arch, Sway, dotfiles e tema, sempre headless.
- Injetar falhas controladas: VPS fora, certificado revogado, firewall e reinício.

## Escopo

O laboratório tem três VMs e usa o Waydroid do host como mobile.

| nó | imagem | RAM | vCPU | disco | IP do lab | papel |
|---|---|---|---|---|---|---|
| `vps` | Debian 12 cloud | 2 GB | 2 | 20 GB | `10.10.0.2` | Headscale, Authelia, Caddy, gateway e NAT do lab |
| `nas` | Debian 12 cloud | 4 GB | 2 | 30 GB | `10.10.0.10` | Caddy, AdGuard, API do Redemoinho e serviços |
| `desktop` | Arch cloud | 6 GB | 4 | 30 GB | `10.10.0.20` | Sway, dotfiles e tema |
| host | Waydroid | nenhum | nenhum | nenhum | rede do host | aplicativo Redemoinho e portal |

O total fica em torno de 12 GB de RAM e 80 GB de disco esparso. Cabe no desktop atual, mas não
cabe em CI.

### Fora do escopo

- VM de roteador. Sem ela, a VPS acumula gateway, NAT e DNS do laboratório. A fronteira LAN/WAN
  da casa fica simplificada; a VM de roteador pode entrar depois, como quarta máquina.
- Waydroid dentro de VM. O Waydroid é emulação no host e usa o
  [`waydroid-helper`](waydroid-helper.md).
- Celular como nó próprio da tailnet. O Waydroid compartilha a rede do host e alcança o lab por
  encaminhamento de porta. ACL de mobile é assunto do A17 ou de um namespace separado.
- Biometria forte. O Waydroid não tem leitor biométrico; o gate do Redemoinho bloqueia a interface.
  O laboratório cobre enrollment, API, mTLS e o vigia. A interface completa é validada no A17.
- Hardware real do NAS: nobreak, impressora, discos, mídia e câmera. O laboratório confere
  configuração e saúde, não o equipamento.

## Topologia

```text
host (Waydroid = mobile)
  | hostfwd
  |-- vps  10.10.0.2   Headscale, Authelia, Caddy, NAT/DNS do lab
  |-- nas  10.10.0.10  Caddy, AdGuard, Redemoinho e serviços
  `-- desktop 10.10.0.20  Arch + Sway + dotfiles

rede do lab: L2 rootless por -netdev socket + hub TCP
internet:    vps encaminha para o slirp do QEMU
```

A VPS é o único ponto com saída para a internet. O NAS e o desktop usam a VPS como rota padrão,
DNS e NAT. A VPS também hospeda o control plane da tailnet. O NAS e o desktop entram na tailnet;
a VPS pode ficar só como control plane, o que evita a disputa de rota padrão no nó de borda.

O host não entra na rede L2. Ele fala com cada VM pelo `hostfwd` do slirp, em portas presas a
`127.0.0.1` ou à interface do host. O Waydroid usa a mesma saída do host.

## Rede sem root

O laboratório não usa bridge, TAP, `sudo` nem serviço residente no host.

- Cada VM tem uma NIC primária na rede do lab, com IP fixo e MAC fixo.
- As NICs primárias se conectam por `-netdev socket` a um hub TCP em Python, que repassa os
  quadros entre as VMs. É uma L2 plana, suficiente para ARP, IPv4 e tailnet.
- Cada VM tem uma NIC de gerência separada, com slirp e `hostfwd`. Essa NIC não recebe rota
  padrão; só a rota para `10.0.2.0/24`. Assim a rota principal continua sendo a rede do lab e a
  tailnet escolhe o IP do lab como endereço do nó.
- O SSH de gerência fica em `127.0.0.1`, em portas escolhidas pelo laboratório. Nada escuta na
  rede local do host.
- O hub é um shim de laboratório, não código de produção. Ele não tem descoberta, VLAN nem
  isolamento; o isolamento é feito pelo desenho das NICs e pelo firewall das VMs.

## DNS, CA e tailnet

- O domínio é `lab.test` e os nomes são `vpn.lab.test`, `auth.lab.test`, `apps.lab.test`,
  `api.lab.test` e os nomes dos serviços. `lab.test` é domínio reservado para teste.
- O DNS do lab roda na VPS. Ele resolve os nomes do lab e encaminha o resto para o DNS do slirp.
- A CA do lab é gerada no diretório de estado do laboratório, fora do git. Ela assina o
  certificado do servidor da VPS, o do NAS, o do Caddy e o do Redemoinho.
- As VMs confiam na CA do lab por `ca-certificates`. O APK do Redemoinho embute a mesma CA no build.
- O Headscale usa a CA do lab no control plane. O NAS e o desktop entram com chave de pré-registro
  gerada pelo laboratório. A tailnet de teste não se conecta à tailnet real.
- O certificado do Redemoinho precisa de SAN para `api.lab.test` e para o endereço do host usado
  pelo Waydroid. Uma das duas formas resolve o app no host:
  - mapa `api.lab.test` no Android do Waydroid apontando para o host, ou
  - `api_url` com IP e SAN de IP no certificado.

## Imagens e cloud-init

- Debian 12 genericcloud para VPS e NAS, com URL e SHA-512 fixados no laboratório.
- Arch cloud para o desktop, com o mesmo provisionamento de Sway e tema já usado no
  [`redemoinho vm`](redemoinho-vm.md). O instalador por ISO fica como alternativa, não como
  caminho padrão.
- O seed ISO usa as etiquetas e os nomes canônicos do cloud-init: `cidata`, `user-data`,
  `meta-data` e `network-config`. O laboratório confere esses nomes antes de subir a VM.
- O `user-data` cria a conta `admin`, instala a chave SSH gerada para o laboratório, define o
  hostname e a rede. Não usa senha, não habilita root e não copia dado da instância real.
- O desktop recebe o repo por pasta shared ou por `repo.tar.gz`, como no fluxo do guest atual.
  Nada do `$HOME` do host entra na VM.
- O Waydroid do host recebe o APK gerado com o `api_url`, a CA e o nome do lab. O
  `waydroid-helper` instala e abre o app.

## Instância de laboratório

O laboratório não lê a `instance/` real. Ele tem uma instância própria, sintética e descartável:

- valores de IP, domínio, usuário e nomes em `instance/lab/` ou no diretório de estado do
  laboratório, nunca no git;
- inventário e `host_vars` com a marca `redemoinho-instance`, as features de cada host e as
  variáveis obrigatórias dos roles;
- cofre de laboratório com chave age gerada no primeiro `up`, sem chave real e sem segredo da
  pessoa;
- CA, chaves de pré-registro do Headscale, usuários do Authelia e certificado de admin do Redemoinho
  gerados no primeiro `up`.

O diretório de estado fica em `$XDG_DATA_HOME/redemoinho-lab` ou `~/.local/share/redemoinho-lab`,
com permissão `0700`. Apagar o diretório apaga o laboratório.

## Ciclo de vida

Comandos propostos:

```sh
redemoinho lab plan                 # topologia, recursos, imagens e ações, sem escrever
redemoinho lab up                   # baixa/confere imagens, cria overlays e seeds, sobe hub e VMs
redemoinho lab status               # VMs, IPs, portas de gerência e saúde
redemoinho lab ssh nas              # SSH na VM pela porta de gerência
redemoinho lab logs vps             # serial e log do hub
redemoinho lab apply [vps|nas|desktop]  # roda o Ansible com o inventário do lab
redemoinho lab snapshot <nó> <tag>  # snapshot do qcow2 com a VM parada
redemoinho lab test [cenário]       # roda os cenários headless
redemoinho lab waydroid             # gera e instala o APK do lab no Waydroid do host
redemoinho lab down                 # desliga as VMs e o hub, preserva os discos
redemoinho lab destroy              # apaga o estado do laboratório
```

Regras:

- `up` e `down` não pedem root; se precisarem, falham e explicam o motivo.
- `up` recusa subir se o laboratório já estiver no ar; `down` é idempotente.
- `test` não abre janela, não toca no Waydroid real e não usa a tailnet real.
- `--keep` preserva as VMs depois do teste; sem ele, o cenário limpa o que criou.
- O comando `lab` não existe no `commands.json` até a primeira fatia de código; este documento
  descreve o contrato, não uma implementação pronta.

## Cenários E2E

| cenário | preparação | o que precisa passar |
|---|---|---|
| boot e rede | `up` | SSH nas três VMs, ping entre elas, DNS do lab e internet pela VPS |
| Ansible base | `apply` | cada role aplica, a segunda rodada fica `changed=0` e o preflight aceita o inventário |
| borda | `apply vps` | Headscale, Authelia e Caddy sobem; TLS com a CA do lab responde |
| tailnet | `apply nas` e `apply desktop` | os nós entram, `tailscale status` os vê e a ACL permite só o esperado |
| casa | `apply nas` | Caddy, AdGuard, API do Redemoinho e serviços respondem; o que é só tailnet não responde fora |
| Redemoinho, enrollment | `waydroid` e `apply nas` | o app posta o CSR, o admin aprova, o certificado instala e o `GET /api/status` responde 200 em mTLS |
| Redemoinho, revogação | revogar o certificado no lab | o app recebe 401 e o estado de revogação aparece |
| Redemoinho, alertas | semear o histórico no backend | o app lê `/api/alerts` e o vigia agenda; a notificação depende do Waydroid |
| desktop | `apply desktop` | Sway sobe headless, o tema é aplicado e o `screenshot` mostra a sessão |
| falha de borda | derrubar a VPS | a tailnet cai, o NAS continua local e o teste registra o que ficou inacessível |
| reinício | `down` e `up` sem apagar os discos | serviços voltam, a tailnet reconecta e o Redemoinho volta a ler |

## Segurança

- Nenhum valor, chave ou segredo da instância real entra no laboratório. Tudo é sintético.
- A chave SSH, a chave age, a CA e os certificados ficam no diretório de estado, com `0700`.
- Não há 9p do `$HOME` do host. A pasta shared é só a do laboratório e o repo entra por um
  tarball curado.
- O SSH de gerência escuta só em `127.0.0.1`.
- O laboratório não usa a tailnet real, não publica porta e não fala com servidor da casa.
- A sessão de IA pode rodar o laboratório como usuário, porque não há root. Ação que exija root
  continua sendo da pessoa.
- O laboratório é descartável. `destroy` apaga discos, seeds, CA e cofre do lab.

## Limites e riscos

- Sem VM de roteador, não há fidelidade de LAN/WAN, NAT da casa nem firewall do roteador. A VPS
  faz esse papel no lab.
- O Waydroid no host não é nó da tailnet. O teste cobre o app e a API, não a ACL de um celular
  separado.
- O gate biométrico do Redemoinho não abre no Waydroid. Enrollment, mTLS, leitura e vigia são
  testáveis; a interface completa exige o A17.
- Headscale, DERP e STUN podem exigir portas e nomes extras. O primeiro cenário deve subir só o
  control plane e um nó antes de ligar a ACL.
- O primeiro boot do Arch baixa pacotes e demora. Snapshots reduzem o custo das rodadas
  seguintes.
- O hub TCP é um shim. Ele não substitui uma rede de verdade e não deve ser usado fora do lab.
- O laboratório não roda em CI. A CI valida a topologia, os templates e os argumentos com QEMU
  falso; o E2E real é local e headless.

## Fatias de implementação

1. Núcleo: topologia, imagens, cloud-init, hub, `plan`/`up`/`status`/`down`, testes com binários
   falsos e nenhuma VM real.
2. Ansible: inventário e valores do lab, cofre sintético, roles de base e idempotência.
3. Borda: Headscale, Authelia, Caddy, CA e DNS do lab.
4. Casa e Redemoinho: serviços do NAS, backend do Redemoinho, CA e certificados.
5. Desktop e Waydroid: Sway headless, tema, APK do lab e enrollment.
6. Cenários de falha, `make e2e`, documentação e freios estáticos.

## Validação

- Suíte estática com `qemu-img`, `qemu-system-x86_64`, `curl` e `xorriso` falsos, como em
  [`tests/tools/desktop/redemoinho-cli/emulation`](../../tests/tools/desktop/redemoinho-cli/emulation).
- E2E real local, headless, com `redemoinho lab test`; não entra em `make check`.
- Prova de conceito já feita: duas VMs Debian cloud, cloud-init, SSH pela NIC de gerência, L2
  rootless com `-netdev socket` e hub TCP, e `ping` entre `10.10.0.10` e `10.10.0.20`.
- Critério de aceite completo no item 502 do backlog local.

## Em aberto

- VPS como gateway ou VM de roteador dedicada.
- Endereço do Redemoinho no Waydroid: mapa de nome no Android ou SAN de IP.
- Onde ficam os valores do lab: `instance/lab/` ou só o diretório de estado.
- `lab` como comando da CLI ou alvo `make e2e`.
- Tailnet completa no primeiro cenário ou só depois da borda.
- Teste do gate biométrico no A17 desde a primeira rodada ou só no fim.
