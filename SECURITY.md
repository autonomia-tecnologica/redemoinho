# Segurança do Redemoinho

**Segurança é a prioridade do Redemoinho.** Se uma escolha de estética, prazo ou conveniência
conflitar com segurança, a segurança ganha. Este arquivo diz o que o projeto promete, o que ele
recusa e como reportar um problema.

O escopo é a **rede inteira** definida neste repositório: hosts, serviços, tailnet, celular, API do
Redemoinho, apps, dotfiles, aparelhos e a **identidade** (marca, design system, ícones, temas, geradores
e instalador), que é uma das partes. Os consumidores da identidade (apps, portal, dotfiles) herdam as
invariantes. A infraestrutura da casa (`hosts/`, `services/`) não é importada pela identidade e tem
modelo próprio, na seção **Modelo de ameaça do ambiente (MITRE ATT&CK)**, que é a referência que o
desenho de API nova cita antes de existir.

## A proteção está na chave

Premissa de projeto (item 3 do `MANIFESTO.md`, princípio de Kerckhoffs): a definição da rede é pública,
inclusive o código que usa `sudo`, e o sistema precisa continuar seguro mesmo que um adversário leia
tudo. Quem protege é a chave, não o sigilo do código. Fora do modelo de ameaça: coação física contra o
dono (sequestro, tortura, ameaça para obter senha).

O que só o dono sabe ou tem, onde fica e o que acontece se perder. A coluna "se perder" só afirma o que
os docs do repo já dizem; o que ainda não está definido aparece como "a definir pelo dono".

| o quê | onde fica | se perder |
|---|---|---|
| chave privada do cofre (age) | `~/.config/sops/age/keys.txt`, fora de todo repo; é a única coisa que nunca viaja | o `instance/dotfiles/secrets.enc.yaml` fica ilegível; cópia da chave em lugar seguro: a definir pelo dono |
| chave SSH pessoal e frase-senha | `~/.ssh/id_ed25519`, da pessoa; uso normal continua manual | perde o acesso remoto; o acesso físico ao desktop e ao NAS continua; na VPS o caminho de volta é o console VNC da Contabo, e no pior caso recriar a máquina pelo deploy |
| chave SSH emergencial do agente | chave distinta fora do repo; proposta: `~/.ssh/redemoinho-emergency`, protegida por frase-senha e instalada em `authorized_keys` só durante a janela de acesso | revogar nos servidores e retirar a chave local; a ativação/revogação automática e a expiração ainda não estão implementadas |
| senha do `sudo` | só na cabeça do dono; o deploy a pede uma vez e a guarda só em memória | recuperar pelo acesso físico à máquina |
| senha do disco cifrado do NAS (LUKS) | digitada no console do KVM-over-IP, nunca gravada; segunda frase de recuperação fora do NAS (quando o NVMe cifrado entrar) | sem a frase principal nem a de recuperação o disco não abre; o backup tem cópia do cabeçalho |
| chave da CA dos aparelhos e a frase-senha | no desktop, cifrada por frase-senha | não emite certificado de aparelho novo; a política de recuperação: a definir pelo dono |
| senha mestra e TOTP do Vaultwarden | na cabeça do dono e no aparelho do TOTP; nada no repo | sem elas as senhas pessoais ficam inacessíveis; recuperação do TOTP: a definir pelo dono |
| login do Authelia (usuário e senha; sem 2FA, sec-207) | usuários e senhas no cofre | acesso aos serviços web da casa fica bloqueado até redefinir pelo cofre |
| chave mestra do B2 (backup na nuvem) | fora do disco | não há como abrir o backup da nuvem sem ela |
| contas de provedor (VPS, DNS, GitHub) | com o dono; não estão no repo | onde cada acesso e recuperação está registrado: a definir pelo dono |

Regras que decorrem daí: nenhum desses itens entra no repo, nem cifrado, exceto o cofre `sops` (que só
abre com a chave privada acima); a sessão de IA não os lê; e o dono revisa esta tabela quando trocar
uma chave.

## Modelo de ameaça

| ativo | adversário | vetor | mitigação |
|---|---|---|---|
| SVG de ícone ou logo | asset malicioso, pacote comprometido | `<script>`, `on*`, `<foreignObject>`, referência externa, `data:image`, DOCTYPE/ENTITY | validação que recusa e falha fechado; só geometria e cor |
| tema gerado (Sway, GTK, Firefox, Rofi) | config envenenada | CSS/JS externo, `url(http…)`, `@import` remoto | gerador só emite o que veio de `tokens.json`; sem rede, sem script |
| instalador | processo local sem privilégio | destino symlink para `/usr`, path traversal | destino resolvido e preso a `$HOME`; `--` nos comandos; sem root |
| fonte da verdade | contribuição maliciosa | hex/fonte/URL escondidos, path absoluto, segredo | revisão, testes, manifesto, `gitleaks`, regra de token |
| cadeia de suprimentos | upstream comprometido | logo baixado "na hora", dependência sem pin | sem download no build; origem/licença/commit no manifesto; versão fixa |
| sessão do usuário | app de terceiro | tema que injeta CSS/JS no serviço | tema nativo ou cópia estática; nada de injeção arbitrária |
| segredo | vazamento | `.env`, chave, token em doc ou teste | segredo nunca mora na identidade; varredura de padrão no CI |

O que **não** é confiável: SVG de terceiro, pacote recém-instalado, arquivo em `dist/` editado à
mão, config de app que o usuário colou, e qualquer coisa que peça root. O que **é** confiável: a
fonte revisada em `tokens.json`, `redemoinho.svg` e no manifesto.

## Invariantes

**S1: Segurança ganha.** Nenhuma mudança entra se enfraquecer uma invariante deste arquivo. A exceção é risco aceito, e só o dono aceita: o risco é sempre apresentado a ele (o que muda, a chance e a volta) e a aceitação é registrada em `decisions/data/*.jsonl`. Ninguém é obrigado a nada, mas risco não aceito não entra.

**S2: Userland, sem escalada.** Identidade e desktop instalam e rodam em `$HOME`. Nada de
`sudo`, `pkexec`, `doas`, unit de sistema, escrita em `/etc` ou `/usr`. Root é assunto da infra,
que não importa a identidade. Ler `/usr/share` para achar o SVG oficial é permitido; escrever não.

**S3: Segredo nunca entra.** A identidade não guarda `.env`, chave, token, keystore, senha nem
dado da casa. Segredo de máquina mora no cofre da instância (`instance/dotfiles/secrets.enc.yaml`, sops/age), fora da identidade.
A lista de falsos positivos do corretor de texto (`hiddenFalsePositives`, ltex do nvim) guarda frases
de textos da pessoa: ela mora em `instance/dotfiles/home/.config/nvim/ltex/`, e o nvim lê de lá. O
`tests/test_private_lists.py` reprova conteúdo dela no `dotfiles/`. O dicionário pessoal
(`dictionary.pt-BR.txt`) saiu da árvore antes; só está no histórico.
Relato de vulnerabilidade não leva segredo; redija antes de colar.

**S4: Asset não executa código.** SVG é geometria, cor e texto vetorial. O validador recusa:
`<script>`, `<foreignObject>`, `<iframe>`, `<canvas>`, `<video>`, `<image>`, `<a>`, `<handler>`,
`<listener>`, `<animate>`, `<animateTransform>`, `<set>`, atributo `on*`, `<!DOCTYPE`, `<!ENTITY`,
`<?xml-stylesheet>`, `data:image`, `data:` em `url()`, `href` externo (`http:`, `https:`, `//`,
`file:`, `ftp:`), `url(http…)`, `@import` e `expression(`.

**S5: Build sem rede.** Gerar tema, ícone ou instalador não baixa nada. Não há `curl`, `wget`,
`urllib`, `requests`, `socket` nem "atualiza sozinho". Logo de terceiro vem do pacote instalado ou
de um arquivo versionado, com origem e licença no manifesto. Atualizar é um ato explícito e
revisado, não um efeito colateral.

**S6: Determinismo.** Mesma fonte + mesmo comando = mesmo byte. Sem data, hostname, caminho
absoluto de usuário, número aleatório ou ordem instável. `--check` falha se `dist/` estiver velho.

**S7: Procedência.** Logo de terceiro é o oficial, vetorial, sem recoloração nem redesenho. Cada
entrada declara `license`, `upstream` e, quando versionada, o `sha256` (obrigatório em `upstream`;
o gerador recusa hash ausente ou diferente). A pasta `desktop/upstream/` tem `SHA256SUMS`, e o
`--check` recusa arquivo fora da lista, soma diferente e caminho que sai da pasta. Marca continua
do dono; o repo não a relicencia.

**S8: Falha fechado.** SVG inválido, app sem ícone oficial ou campo faltando no manifesto não
"passa do jeito que dá": é recusado, pulado com aviso ou erro. `--strict` transforma opcional
ausente em erro.

**S9: Sem injeção de shell.** Scripts usam lista de argumentos, `--` e aspas; nada de `eval`,
`shell=True` ou concatenar entrada em comando. O instalador recusa destino fora de `$HOME`,
inclusive via symlink.

**S10: Consumidor não vira superfície.** Tema de serviço usa configuração nativa ou cópia
estática; não injeta CSS/JS arbitrário, não mexe em credencial, não abre rota nova. O Authelia, o
Caddy e o firewall continuam donos do acesso.

**S11: Dependência é FOSS e fixa.** Ferramenta de build (`rsvg-convert`, ImageMagick) é local e
não recebe dado sensível. Nada de fonte, app ou asset fechado. Versão e commit ficam registrados.

**S12: Revisão contínua.** `tests/brand/desktop/test_security.py` roda no `make check`, e o fuzzer do SVG
(`tests/brand/desktop/fuzz/fuzz_svg.py`) roda junto; o CI roda `make -C apps/brand-generator check` e `gitleaks`. A
política é revisada quando muda o modelo de ameaça, o gerador ou o instalador.

## SVG: a fronteira

O gerador não executa SVG: ele lê texto, valida e reescreve geometria. Mesmo assim, o SVG gerado
vai ser renderizado por um navegador, um launcher ou um app, por isso a validação é rígida e
falha fechado. O que passa:

- `path`, `rect`, `circle`, `ellipse`, `line`, `polyline`, `polygon`, `g`, `defs`, `use` interno,
  gradiente, `clipPath`, `mask`, `style` sem `@import`/`url()` externo;
- cor original do logo de terceiro, ou navy/moon no que é nosso.

O que não passa: qualquer coisa que possa buscar rede, executar script, abrir link, embutir raster
ou expandir entidade. O parser é conservador de propósito; se um logo oficial usar um recurso
recusado, o caminho é abrir exceção revisada e testada, não afrouxar a regra para todos.

A variante chapada (`symbolic`) não abre exceção: usa `currentColor` no lugar de hex, não leva
placa e passa pelo mesmo validador. Derivar silhueta de logo cheio (`"symbolic": "derive"`) é
opt-in e continua sem rede, sem script e sem referência externa.

## Fuzzing e checksums

O validador tem fuzzer determinístico: `tests/brand/desktop/fuzz/fuzz_svg.py` lê o corpus pequeno em
`tests/brand/desktop/fuzz/corpus/`, injeta token hostil e muta o resto com semente fixa. O contrato é
falha fechado: token hostil aceito, veredito instável, corpus vazio ou exceção que não seja
`ValueError` derrubam a rodada. O `make -C apps/brand-generator check` roda 120 iterações; rodada maior é manual:

```sh
python3 tests/brand/desktop/fuzz/fuzz_svg.py --iterations 1000 --seed 194
make -C apps/brand-generator fuzz FUZZ_ITERATIONS=5000
```

Logo versionado em `brand/desktop/upstream/` tem soma no `SHA256SUMS` da própria pasta. O
`desktop/make_icon_theme.py --check` confere a soma de todo arquivo (menos `README.md` e o próprio
`SHA256SUMS`) e recusa arquivo sem linha, linha sem arquivo, soma diferente, caminho absoluto,
`..` e symlink. O CI gera e confere (`make -C apps/brand-generator generate` e `make -C apps/brand-generator check`) e roda
`gitleaks` no histórico.

## Instalador

- Destino padrão `${XDG_DATA_HOME:-$HOME/.local/share}/icons/Redemoinho`.
- `--dest` é resolvido com `realpath -m` e precisa começar com `$HOME`; symlink para fora é
  recusado.
- `rm -rf` e `cp -a` usam `--`; o alvo é só a pasta `Redemoinho`, nunca `$HOME` inteiro.
- Sem `sudo`. Se a operação exigir root, ela não é identidade: pare e mande para a infra.
- `gtk-update-icon-cache` é opcional e local.

## Consumidores e infra

- `dotfiles` aplica tema no `$HOME`; segredo fica no `sops`, não no tema.
- `apps` e portal copiam SVG/CSS gerados; não recebem script nem URL remota.
- Serviço da casa usa tema nativo quando existe; injeção de CSS é exceção documentada e sem
  credencial. O login continua no Authelia.
- A infra (NAS, VPS, firewall, backup) tem outro dono e outro modelo de ameaça, registrado na
  seção **Modelo de ameaça do ambiente (MITRE ATT&CK)**. A identidade não cria unit de sistema,
  não abre porta e não fala com o Caddy.

## Modelo de ameaça do ambiente (MITRE ATT&CK)

Esta seção é o modelo de ameaça do ambiente: ativos, fronteiras de confiança,
adversários e ameaças nas matrizes **Enterprise v15** e **Mobile** do MITRE ATT&CK. Ela
complementa o modelo da identidade acima; o da identidade continua dono do SVG, do tema e do
instalador. Host, serviço, rota ou API nova só entra depois de citar esta seção, e o desenho da
API do Redemoinho cita o modelo antes de nascer.

Os papéis são os de `docs/architecture.md`: `admin` e `guest` para gente; `desktop`, `mobile` e `nas` para
equipamento; `gateway` e `nas` para servidor. `desktop` é a estação principal,
`mobile` é o Android da casa (o A17 hoje), `nas` é o servidor local e `gateway` é a VPS pública.
Nome de máquina, IP, domínio real e credencial ficam fora deste arquivo.

### Como ler

- **Probabilidade:** alta (cabe esperar em 12 meses), média (plausível com um erro ou serviço
  exposto) e baixa (exige condição rara ou acesso prévio).
- **Impacto:** alto (segredo, dado pessoal, integridade do ambiente ou disponibilidade de vários
  serviços), médio (um serviço ou dados limitados) e baixo (ruído sem perda relevante).
- **Risco residual:** o que sobra depois da mitigação de hoje. `Aceito` quando o custo de fechar é
  maior que o risco; `Aberto` quando falta mitigação e o assunto tem item de trabalho aberto.
- **Dono:** `admin` responde pelo risco; a coluna cita também o papel ou o stack que executa a
  mitigação.

### Inventário de ativos

| ativo | onde vive | por que importa | dono |
|---|---|---|---|
| identidade `admin` | Authelia, tailnet, provedores de DNS e backup, chaves SSH, CA do Redemoinho | acesso total ao ambiente; comprometer a identidade é takeover | `admin` |
| credencial `guest` | Authelia e grupo `guest` | acesso restrito a 443 e apps de mídia; é a ponte mais provável para movimento lateral | `admin` e `gateway` |
| `desktop` | estação principal, chaves SSH e CA, tooling do Caddy do NAS, agente de IA e dados locais | raiz de confiança do deploy e do enrollment; tem o maior poder por usuário | `admin` |
| `mobile` | Android da casa, aplicativo Redemoinho, Keystore e biometria | segundo canal de alerta e cliente do Redemoinho; viaja para fora da casa | `admin` e `mobile` |
| `nas` | discos, stacks, Biblioteca, fotos, mídia, Vaultwarden, Radicale, Syncthing e backups locais; NVMe com LUKS2 planejado | maior volume de dado pessoal e ponto de serviço da casa | `admin` e `nas` |
| `gateway` | VPS pública, Caddy, Authelia, Headscale, Redis da sessão e DNS de borda | única superfície pública; decide autenticação e tailnet | `admin` e `gateway` |
| tailnet | Headscale, ACL, chaves de nó e tags `proxy`, `homedesktop` e `homenas` | plano de controle de quem fala com o quê | `admin` e `gateway` |
| segredos | `sops` e `age`, tokens de ntfy, Beszel e Kuma, chave B2, token DNS, credenciais internas Caddy para app e chave da CA | confidencialidade e integridade de todo o resto | `admin` |
| backup | HD LUKS offline, B2 com crypt, cópia do repo e bancos do Authelia e do Headscale | última linha de recuperação depois de perda ou ransomware | `admin` e `nas` |
| repositório e deploy | `hosts/`, `services/`, `apps/`, `brand/`, CI | muda produção; código de deploy roda com privilégio | `admin` |
| alertas e histórico | ntfy, Uptime Kuma, Beszel, daemon do `desktop` e histórico do Redemoinho | detecção e resposta; o histórico revela a rotina da casa | `admin` |
| API do Redemoinho | endpoint na `gateway`, certificado de dispositivo e histórico de alertas | nova superfície de autenticação, de dado e de enrollment | `admin` e `gateway` |

### Fronteiras de confiança

| fronteira | travessia | controle de hoje | o que ainda passa |
|---|---|---|---|
| internet para `gateway` | 80/443, 3478/udp e 41641/udp públicos | Caddy com rotas fixas, Headscale, rate limit, fail2ban, atualização automática e `nftables` com drop | a exposição pública continua necessária; não há WAF dedicado |
| `gateway` para tailnet | login no Authelia, OIDC do Headscale, emissão de nó e ACL | OIDC com grupo, chave de nó de uso único e tag, ACL por grupo e tag, expiração de nó | sessão ou chave de `admin` roubada ainda emite nó |
| tailnet para serviço da casa | Caddy do nó dono, `forward_auth`, gate de IP e ACL | ACL só em 443 e portas nomeadas; `forward_auth` no Authelia; gate de IP de `admin`; login do app quando existe | o Authelia é ponto único, e o `forward_auth` confia no header do Caddy |
| LAN para `nas` e `desktop` | SSH, DNS, streaming, IPP, Sunshine e WireGuard | firewall com drop, LAN mínima, Sunshine só da LAN e WireGuard do Tailscale | Streaming em 8096 e CUPS em 631 contornam o Caddy; qualquer aparelho da LAN alcança |
| container para host | bind, volume, socket e rede do Docker | bind em loopback, firewall das bridges, socket `:ro` só no Beszel, `no-new-privileges` onde já há e imagem com tag exata | grupo docker é equivalente a root; não há user namespace remap |
| usuário do `desktop` para root | sudo, polkit e unit de sistema | `sudoers` estreito no `nas` (pendente de aplicar), polkit só para o helper de VM e unit de usuário | até o `sudoers` estreito ser aplicado, o `nas` tem `NOPASSWD` amplo |
| repositório para produção | deploy por SSH, hook de git e restauração | deploy declarativo, `--check` e `--apply`, testes, revisão, SSH pela tailnet e chave de backup com comando forçado | a estação que deploya é a mesma que guarda chave e CA |
| segredo para runtime | `sops` e `age`, arquivo 0600, `env_file` e injeção por pipe | sem valor em argv, sem valor no repo e log sem segredo | em execução o segredo fica em claro na memória e no ambiente do processo |
| `mobile` para API do Redemoinho | tailnet, certificado X.509, Keystore com biometria, revogação e payload cifrado | certificado emitido pelo `desktop`, nonce de uso único, ECDH P-256 com HKDF e AES-GCM, TTL de 180 dias e revogação | aparelho desbloqueado ou SO comprometido usa a chave depois do desbloqueio |
| `nas` para backup | HD LUKS, `age` na VPS e `crypt` no B2 | cifra em repouso, chave B2 escopada e master fora do disco | chave ou passphrase comprometida abre o backup; o espelho não é imutável |

### Adversários e premissas

- Internet não autenticada: varredura, exploit de borda, força bruta, abuso de DERP e STUN.
- `guest` legítimo ou aparelho de visitante: credencial única e aparelho fora do controle do
  `admin`, com acesso a 443 e apps de mídia.
- Serviço ou container comprometido: RCE em stack do `nas` ou da `gateway`, imagem ou dependência
  maliciosa.
- Dispositivo perdido ou roubado: `mobile` ou `desktop` desbloqueado, com sessão e certificado
  ainda válidos.
- Erro do `admin`: comando manual, regra de firewall, deploy parcial ou restauração de backup.
- Cadeia de suprimentos: pacote Arch ou Debian, imagem Docker, ação de CI e APK reassinado.
- Premissa: não há equipe de segurança 24x7; detecção é por alerta e revisão. Não há WAF, SIEM,
  EDR nem segmentação física da rede.
- Premissa: `gateway` e `desktop` são os ativos de maior poder; o `nas` é o de maior volume de
  dado.

### Enterprise (ATT&CK v15)

As 14 táticas de Enterprise estão cobertas; cada linha traz probabilidade, impacto, mitigação
existente, risco residual e dono.

| id | tática | ameaça | prob. | impacto | mitigação existente | risco residual | dono |
|---|---|---|---|---|---|---|---|
| E-01 | Reconnaissance | varredura de portas, DNS e Certificate Transparency descobre nomes e a borda | média | baixo | só 80/443, 3478 e 41641 públicos; rota fixa no Caddy; rate limit e fail2ban | nomes e topologia seguem visíveis; baixo, aceito | `admin` e `gateway` |
| E-02 | Resource Development | conta de provedor de DNS, VPS ou B2 comprometida vira base do ataque | baixa | alto | token DNS restrito ao DNS-01; chave B2 sem master em disco; imagens com tag exata; cofre `sops` e `age` | tomada de conta do provedor não é coberta pelo repo; médio, aberto | `admin` |
| E-03 | Initial Access | exploit em Caddy, Authelia, Headscale, ntfy ou portal expostos | média | alto | rotas mínimas, versões fixas, atualização automática na VPS, fail2ban e rate limit | sem WAF; janela entre CVE e atualização; médio, aberto | `admin` e `gateway` |
| E-04 | Initial Access | força bruta, pulverização ou phishing contra o Authelia, inclusive a conta `guest` | média | médio | Argon2id, 3 tentativas por 2 min com ban de 30 min, `guest` só um fator em rotas de mídia | sem segundo fator no Authelia (sec-207): senha de admin vazada abre as rotas admin, e o freio é o ban por tentativas; `guest` de um fator e credencial compartilhável; alto, aceito. Para voltar: `two_factor` no curinga e `admins_2fa` (ver `services/local-server/authelia/configuration.yml`) | `admin` e `gateway` |
| E-05 | Initial Access | nó entra na tailnet com chave ou sessão roubada | baixa | alto | OIDC com grupo `vpn`, PKCE, chave de nó de uso único e 1 h, tag `proxy`, expiração de 180 dias e ACL | sessão de `admin` roubada emite nó; alto, aberto | `admin` e `gateway` |
| E-06 | Initial Access | aparelho da LAN alcança streaming em 8096 ou CUPS em 631 direto | média | médio | firewall só da LAN, login do serviço, CUPS sem painel e SSH do `nas` só por chave | streaming contorna Caddy e ACL; qualquer host da LAN alcança; médio, aceito | `admin` e `nas` |
| E-07 | Execution | RCE num container de serviço (ntfy, serviço de mídia, Vaultwarden, Radicale ou portal) | média | alto | bind em loopback, não root onde o stack permite, credencial interna, socket `:ro` e firewall das bridges | container comprometido executa no host Docker e lê o volume; alto, aberto | `admin`, `nas` e `gateway` |
| E-08 | Execution | execução no `desktop` por documento, navegador, dependência ou agente de IA | média | alto | userland, firewall, harness com allowlist, build sem rede e revisão | é a raiz de confiança; comprometer o usuário entrega chave, CA e deploy; alto, aberto | `admin` e `desktop` |
| E-09 | Execution | script de build, hook ou CI executa contribuição maliciosa | baixa | alto | revisão, `gitleaks`, testes, build sem rede, versão fixa e CI headless | repo público e hook `post-receive` rodam com o dono do clone; médio, aberto | `admin` |
| E-10 | Persistence | unit, timer, cron, container com `restart` ou hook de git instalado no host | média | alto | deploy declarativo, units versionadas, `--check` de drift, root exigido e inventário no README | root comprometido persiste sem dificuldade; alto, aberto | `admin` e host |
| E-11 | Persistence | chave em `authorized_keys` ou credencial de serviço sobrevive à correção | média | alto | SSH só por chave, chave de backup com `command=` e `from=`, revisão do `authorized_keys` e token por escopo | sem rotação central nem auditoria de chave; médio, aberto | `admin`, `nas` e `gateway` |
| E-12 | Privilege Escalation | escape de container, abuso do socket Docker ou do grupo docker vira root | baixa | alto | socket `:ro`, `no-new-privileges`, não root e sem `privileged`; Docker só onde o stack exige | grupo docker é root-equivalente; sem user namespace remap; alto, aberto | `admin`, `nas` e `gateway` |
| E-13 | Privilege Escalation | `sudoers`, polkit ou unit de sistema mal configurada eleva usuário comum | média | alto | arquivo de `sudoers` estreito no repo (pendente de aplicar no `nas`), polkit só para o helper de VM e unit de usuário | até o `sudoers` estreito ser aplicado, o `nas` tem `NOPASSWD` amplo; alto, aberto | `admin`, `nas` e `desktop` |
| E-14 | Privilege Escalation | processo sem privilégio lê token, chave ou passphrase da CA no `desktop` | média | alto | arquivos 0600 e 0700, cofre `sops`, segredo por pipe e sem argv | o mesmo usuário que roda o agente lê os segredos; alto, aberto | `admin` e `desktop` |
| E-15 | Defense Evasion | atacante desliga alerta, apaga log ou esconde processo ou container | média | médio | journald, Uptime Kuma, heartbeat externo no ntfy público, log de acesso 0640 e log sem segredo | sem log imutável, SIEM ou EDR; alerta pode cair junto com o host; médio, aberto | `admin` |
| E-16 | Defense Evasion | configuração aplicada à mão diverge do repo e esconde mudança | média | médio | `redemoinho deploy <host> --check`, testes de drift, render versionado e README de máquina | `/etc` manual e estado de container não são todos conferidos; médio, aberto | `admin` e host |
| E-17 | Credential Access | token de ntfy, Beszel, Kuma, B2, DNS ou senha interna é lido do `nas` | média | alto | 0600 e 0700, root no backup, token por escopo, injeção no Caddy e sem valor no repo | root ou usuário `nas` comprometido lê todos; alto, aberto | `admin` e `nas` |
| E-18 | Credential Access | cookie de sessão ou Redis do Authelia é roubado e reutilizado | baixa | alto | HTTPS, cookie de domínio, Redis só em loopback com senha, rotação de segredo e `forward_auth` | cookie replay até expirar, sem vínculo com dispositivo; médio, aceito | `admin` e `gateway` |
| E-19 | Credential Access | chave SSH do deploy ou do backup é roubada | média | alto | chave só pela tailnet, `known_hosts` fixo, comando forçado no backup e `authorized_keys` revisado | chave do `admin` dá deploy; sem hardware token; alto, aberto | `admin` |
| E-20 | Credential Access | chave da CA do Redemoinho ou certificado de dispositivo é roubado | baixa | alto | CA no `desktop` com passphrase e 0600, certificado no Keystore com biometria, TTL de 180 dias e revogação | `desktop` comprometido emite certificado; aparelho desbloqueado assina; alto, aberto | `admin`, `desktop` e `mobile` |
| E-21 | Discovery | nó `guest` enumera tailnet, nomes e portas | alta | médio | ACL mínima, testes de negação na policy, gate de IP e DNS interno | nomes e 443 visíveis; baixo, aceito | `admin` e `gateway` |
| E-22 | Discovery | portal ou mensagem de erro revela catálogo e grupos | média | baixo | portal filtra por IP e grupo, não devolve grupos, CSP e 404 sem detalhe | nomes de app visíveis para quem tem grupo; baixo, aceito | `admin` e `gateway` |
| E-23 | Lateral Movement | `guest` ou aparelho de visitante pivota para serviço interno | média | alto | ACL só em 443, sem porta de host, Authelia e gate de IP | serviços de mídia são acessíveis por desenho; falha de app pode pivotar; médio, aceito | `admin` |
| E-24 | Lateral Movement | container do `nas` alcança outro container, o host ou a LAN | média | alto | portas em loopback, firewall da bridge, rede do host só onde necessário e socket `:ro` | east-west entre stacks e saída para a LAN continua possível; alto, aberto | `admin` e `nas` |
| E-25 | Lateral Movement | `gateway` comprometida lê o login que passa pelo repasse do `auth.` ou alcança o `nas` | baixa | alto | SSO no `nas` desde o arch-328: a `gateway` não guarda usuário, banco, sessão nem segredo de cliente OIDC (só o do Headscale e o digest dele, sec-208); único grant reverso é `tag:homenas:9092` (o Authelia), repetido no nftables do `nas` (só o IPv4 da `gateway` na tailnet e o loopback; IPv6, LAN, outros nós e containers caem), SSH travado na tailnet, backup com comando forçado | quem tem root na `gateway` termina o TLS do `auth.` e vê a senha de quem loga por ele; alto, aberto | `admin` e `gateway` |
| E-26 | Collection | coleta em massa de Biblioteca, fotos, mídia, cofre e agenda | média | alto | gate de IP, ACL, bind em loopback, backup cifrado, Vaultwarden com senha mestra e TOTP, LUKS2 no NVMe do `nas` (quando o disco chegar) | hoje o disco do `nas` não é cifrado; com o LUKS2 planejado o disco parado fica cifrado, mas root em execução lê tudo; alto, aberto | `admin` e `nas` |
| E-27 | Collection | segredo capturado em ambiente, argv, log ou histórico de shell | média | alto | `env_file` e `LoadCredential`, pipe por stdin, sem segredo em argv, log sem valor e `gitleaks` | ambiente do processo e memória são legíveis por root; médio, aceito | `admin` |
| E-28 | Command and Control | reverse shell, DNS tunnel ou beacon de container ou host comprometido | média | alto | firewall de entrada, AdGuard com upstream Quad9 e DoT, imagem sem `latest`; a saída não é filtrada | saída aberta permite C2; não há proxy de saída nem detecção; alto, aberto | `admin` |
| E-29 | Command and Control | uso do ntfy ou do tópico público como canal de comando ou spam | baixa | médio | `deny-all`, token por escopo, sem cadastro, sem login humano, sem anexo e tópico público só de heartbeat | o serviço público é aberto por desenho; o canal é de mão única; baixo, aceito | `admin` e `nas` |
| E-30 | Exfiltration | dado sai do `nas`, `desktop` ou `gateway` para a internet | média | alto | sem porta de entrada além da borda, backup cifrado, `age` e crypt, sem segredo no repo | saída aberta e sem DLP; alto, aberto | `admin` |
| E-31 | Exfiltration | backup do B2 ou do HD é copiado e aberto | baixa | alto | `age` e crypt, LUKS no HD, chave B2 escopada e master fora do disco | chave ou passphrase roubada abre o backup; médio, aceito | `admin` e `nas` |
| E-32 | Impact | ransomware ou `rsync --delete` propaga destruição para o backup | baixa | alto | HD separado, B2 com `hide` e regra de retenção, `.stversions` de 30 dias e restauração ensaiada | o espelho não é imutável e o `sync` pode apagar; médio, aberto | `admin` e `nas` |
| E-33 | Impact | DDoS ou queda da `gateway` tira acesso remoto e alerta | média | médio | rate limit, fail2ban, STUN limitado, heartbeat externo e vigia do `nas` e da `gateway` | VPS e link únicos, sem failover; médio, aberto | `admin` e `gateway` |
| E-34 | Impact | perda ou roubo do `desktop` entrega a raiz de confiança | baixa | alto | userland, tailnet, firewall, chave SSH e CA no `$HOME` | sem disco cifrado do `desktop` documentado nem hardware token; alto, aberto | `admin` e `desktop` |

### Mobile (ATT&CK Mobile)

As 12 táticas de Mobile estão cobertas. O `mobile` é o aparelho que sai da casa e concentra
sessão, notificação e, no futuro, o certificado do Redemoinho.

| id | tática | ameaça | prob. | impacto | mitigação existente | risco residual | dono |
|---|---|---|---|---|---|---|---|
| M-01 | Initial Access | APK falsificado ou atualização fora do repo instala app malicioso | média | alto | build assinado no repo, `allowBackup=false`, instalação manual e sem código dinâmico | sideload e loja de terceiro não têm atestação; médio, aberto | `admin` e `mobile` |
| M-02 | Initial Access | app malicioso captura o deep link `redemoinho://` | média | alto | esquema customizado, host fixo e sem callback OAuth | esquema customizado pode ser reivindicado; sem App Links verificado; alto, aberto | `admin` e `mobile` |
| M-03 | Initial Access | aparelho perdido ou roubado com sessão válida | média | alto | `allowBackup=false`, biometria no Redemoinho e certificado curto de aparelho | sem bloqueio remoto nem atestação; alto, aberto | `admin` e `mobile` |
| M-04 | Execution | WebView do portal renderiza conteúdo hostil ou exploit do engine | média | alto | WebView só no portal fixo, HTTPS, CSP estrita e sem ponte JS no app | engine do WebView e XSS no portal; médio, aberto | `admin` e `mobile` |
| M-05 | Execution | activity exportada aceita intent forjado e executa fluxo | média | médio | exportadas só launcher, deep link e callback; sem URL arbitrária em extra; `singleTask` no callback | superfície de intent continua aberta; baixo, aceito | `admin` e `mobile` |
| M-06 | Persistence | app usa `BOOT_COMPLETED`, serviço em primeiro plano e autenticador para persistir | média | médio | só componentes do próprio pacote, serviço `specialUse` declarado e conta gerida pelo app | qualquer app pode pedir os mesmos poderes; o usuário instala; médio, aceito | `admin` e `mobile` |
| M-07 | Persistence | serviço de acessibilidade ou administrador de dispositivo é concedido a app malicioso | média | alto | a suíte não pede acessibilidade nem device admin; nenhuma permissão além de rede e notificação | concessão manual pelo usuário não é detectada; alto, aberto | `admin` e `mobile` |
| M-08 | Privilege Escalation | root ou exploit do SO quebra o sandbox do app | baixa | alto | sem root, Keystore, sandbox, `allowBackup=false` e versão mínima 29 | aparelho rootado ou CVE do SO; alto, aberto | `admin` e `mobile` |
| M-09 | Privilege Escalation | chave do Redemoinho assina sem biometria por falha do `BiometricPrompt` ou do Keystore | baixa | alto | `setUserAuthenticationRequired(true)`, chave usada só depois do prompt e TTL curto | SO comprometido simula prompt; médio, aberto | `admin` e `mobile` |
| M-10 | Defense Evasion | APK reassinado com o mesmo pacote ou overlay engana o usuário | média | alto | assinatura própria, package id fixo, build reprodutível e conferência de hash no `dist/` | sem Play Integrity nem atestação de chave; médio, aberto | `admin` e `mobile` |
| M-11 | Defense Evasion | notificação ou serviço em segundo plano é desligado e o alerta some | média | médio | heartbeat do `nas`, daemon de alertas no `desktop`, monitor no Kuma e histórico futuro na API | se o `mobile` e o `desktop` caem, ninguém vê; médio, aberto | `admin` e `mobile` |
| M-12 | Credential Access | chave privada do certificado do Redemoinho é extraída do Keystore | baixa | alto | Keystore, biometria, sem backup, TTL de 180 dias e revogação pelo `desktop` | aparelho rootado ou SO comprometido; alto, aberto | `admin` e `mobile` |
| M-14 | Discovery | app no `mobile` enumera nomes e serviços da tailnet | média | médio | ACL, portal filtrado, DNS interno e nenhuma varredura no app | nomes e 443 visíveis para nó na tailnet; baixo, aceito | `admin` e `mobile` |
| M-15 | Discovery | histórico de alertas do Redemoinho revela rotina e estado da casa | média | médio | API só na tailnet, certificado de dispositivo, autorização por papel e retenção definida | metadado de alerta ainda é sensível; médio, aberto | `admin` e `gateway` |
| M-16 | Lateral Movement | `mobile` de `admin` comprometido usa a tailnet para alcançar serviços | média | alto | ACL de `admin` é ampla por desenho; certificado do Redemoinho não dá shell; gate de IP | `admin` comprometido alcança 443 e 22; alto, aberto | `admin` e `mobile` |
| M-17 | Lateral Movement | deep link abre outro app ou WebView com sessão roubada | média | médio | host fixo no `config.json`, sem URL de intent, CSP e sem ponte JS | esquema customizado e WebView; baixo, aceito | `admin` e `mobile` |
| M-18 | Collection | app malicioso lê notificação, tela ou clipboard do `mobile` | média | alto | notificação só do próprio app, sem acessibilidade, sem clipboard e `allowBackup=false` | permissão de acessibilidade concedida pelo usuário; alto, aberto | `admin` e `mobile` |
| M-19 | Collection | backup do Android ou nuvem do fabricante copia dado do app | média | médio | `allowBackup=false`, dado no sandbox e nada no repo | nuvem do fabricante e conta do usuário fora do controle do app; médio, aceito | `admin` e `mobile` |
| M-20 | Command and Control | C2 pelo serviço público de ntfy ou por push do app | baixa | médio | app só fala com o endpoint configurado, TLS e tópico público só de leitura de heartbeat | o tópico público é aberto por desenho; baixo, aceito | `admin` e `mobile` |
| M-21 | Command and Control | WebView carrega domínio arbitrário depois de comprometer o portal | baixa | alto | URL fixa, CSP e sem navegação externa | portal comprometido entrega conteúdo; médio, aberto | `admin` e `mobile` |
| M-22 | Exfiltration | dado do app, histórico ou token sai por app malicioso ou WebView | média | alto | sandbox, sem permissão de armazenamento, `allowBackup=false` e CSP | acessibilidade e root; alto, aberto | `admin` e `mobile` |
| M-23 | Exfiltration | notificação ou clipboard usado para levar segredo para fora | média | médio | app não usa clipboard nem compartilha notificação; texto de alerta sem segredo | SO e apps de terceiro; médio, aberto | `admin` e `mobile` |
| M-24 | Impact | perda, roubo ou wipe do `mobile` apaga histórico e sessão | média | médio | histórico persistido na API (futuro), sem dado crítico só no aparelho e `allowBackup=false` | sessão e certificado podem ser revogados; o dado local não volta; médio, aceito | `admin` e `mobile` |
| M-25 | Impact | app malicioso ou economia de bateria impede o alerta de chegar | média | médio | heartbeat, daemon no `desktop`, monitor no Kuma e histórico futuro | canal único de push; médio, aberto | `admin` e `mobile` |

### Riscos priorizados

A ordem abaixo é a de tratamento, não a de probabilidade: o primeiro item que compromete um ativo
de raiz abre todos os outros.

| ordem | risco | por que primeiro | próximo passo |
|---|---|---|---|
| 1 | E-08 e E-34: `desktop` comprometido | entrega chave SSH, CA, deploy e dado do usuário | disco cifrado do `desktop`, chave de deploy fora do `$HOME` e revisão do agente de IA |
| 2 | E-25: `gateway` comprometida | lê o login no repasse do `auth.` e alcança o Authelia do `nas` | o SSO já saiu da borda (arch-328); falta tirar o TLS do `auth.` da `gateway` (passagem TCP/SNI até o `nas`) e revisar grants |
| 3 | E-12, E-13 e E-24: root no `nas` | entrega dado, backup e persistência | aplicar o `sudoers` estreito no `nas`, tirar o grupo docker de quem não precisa e revisar `privileged` |
| 4 | E-28 e E-30: saída aberta | C2 e exfiltração passam sem barreira | avaliar proxy de saída e detecção de fluxo anômalo |
| 5 | E-32: backup destrutivo | o espelho pode perder o que deveria salvar | testar retenção imutável e restauração com o NAS fora |
| 6 | M-02, M-03 e M-12: `mobile` | o aparelho viaja e concentra sessão e certificado | App Links verificado, bloqueio remoto e atestação de chave |
| 7 | E-23: `guest` no movimento lateral | é o acesso de menor confiança e o mais fácil de obter | reduzir o que `guest` alcança e testar a ACL contra abuso |
| 8 | E-06: streaming e CUPS na LAN | contornam o Caddy e a ACL | fechar o bind do streaming e restringir CUPS por host |

### API do Redemoinho

A API do Redemoinho é uma fronteira nova: sai da tailnet para o `mobile`, guarda histórico de alertas e
faz enrollment. Ela herda as linhas E-05, E-19, E-20, E-25, M-02, M-03, M-09, M-12, M-15 e M-16 e
precisa fechar o que segue.

- **Um endpoint só.** O `mobile` fala com a API do Redemoinho na `gateway`, atrás da tailnet. Ele não
  fala direto com Beszel, ntfy, portal ou Caddy de serviço; a API agrega e devolve o mínimo.
- **Enrollment com raiz no `desktop`.** O `mobile` gera o par de chaves no Keystore e manda um
  CSR PKCS#10 com nonce de uso único. O `desktop` aprova, assina o certificado X.509 com a CA
  local e devolve o certificado; a API só verifica cadeia, validade e revogação. A aprovação do
  `desktop` é o segundo fator, não a sessão do portal.
- **Chave presa à biometria.** A chave do aparelho é ECDSA P-256 no Keystore com
  `setUserAuthenticationRequired(true)`; ela só assina depois do `BiometricPrompt`. O payload do
  enrollment é cifrado com ECDH P-256, HKDF e AES-GCM, com chave efêmera e nonce de uso único.
- **Sessão curta e revogável.** O certificado tem TTL de 180 dias, a revogação é feita pelo
  `desktop` e a API recusa certificado revogado ou expirado. Perda ou troca de aparelho revoga o
  certificado antes de emitir outro.
- **Autorização no servidor.** A API não confia em papel, IP ou header que o cliente mande. O
  certificado identifica o dispositivo, o `desktop` diz a qual `admin` ele pertence e a API
  aplica a autorização. `guest` não recebe certificado do Redemoinho sem decisão explícita.
- **Histórico é dado sensível.** O histórico de alertas é persistido na API, com retenção
  definida, backup cifrado e acesso só por certificado. A resposta não devolve token, segredo,
  IP de origem nem conteúdo de outro serviço.
- **Abuso e auditoria.** A API limita enrollment e leitura por dispositivo, registra falha de
  enrollment e revogação sem segredo e alerta no canal que não depende do próprio Redemoinho.
- **Heartbeat de agente, sem SSH** (`sec-094`, `sec-096`, `sec-097`). Cada máquina publica
  heartbeat em `POST /api/heartbeat` com certificado próprio da mesma CA (CN `redemoinho-agent-<máquina>`).
  A máquina vem do certificado, nunca do corpo; o corpo só aceita números declarados. O certificado
  de agente não lê nenhuma rota, o de aparelho não publica heartbeat e o enrollment recusa CN de
  agente, para um celular não mascarar a queda de uma máquina. O vigia publica "sem sinal" e
  "voltou" no ntfy com token só de escrita. Quem consome separa máquina calada de fonte
  indisponível: credencial recusada nunca vira alerta de máquina. A queda do próprio NAS é do vigia
  externo da VPS. Nenhum monitor guarda ou usa chave SSH (`tests/test_ssh_usage.py`). Risco
  residual: agente comprometido pode publicar heartbeat falso da própria máquina (não de outra);
  médio, aberto.
- **PQC.** A criptografia atual do enrollment é ECDSA e ECDH P-256 com AES-GCM; o TLS usa ECDHE
  e o `age` usa X25519. O risco de harvest now, decrypt later atinge tráfego e backup de longa
  vida. O plano é inventariar primitivas e bibliotecas, preferir TLS híbrido quando o cliente
  suportar, manter `age` e X25519 até existir variante híbrida, ensaiar a troca em VM antes da
  VPS e reavaliar a cada release; a migração para híbrido ML-KEM e ML-DSA fica avaliada aqui e
  aplicada quando protocolos e bibliotecas estiverem maduros, sem troca de primitiva nesta fatia.

### Crossing: canal serial

O `redemoinho crossing` envia mouse e teclado pela porta COM da placa, que os repassa ao alvo como
dispositivo USB. Roda por padrão como serviço de usuário. Não há rádio, e o trecho não é cifrado.

| Risco | Situação |
|---|---|
| Processo com acesso à porta serial (grupo `uucp`) digita e clica no alvo, o que equivale a executar comando nele | aceito no protótipo |
| Tudo o que é digitado no alvo por aqui, senha inclusive, passa em claro pelo cabo e pelo serviço | aceito no protótipo |
| Texto colado no settings digita no alvo com o ponteiro no host (exceção a `layer-138`) | aceito no protótipo; só ação declarada, página local efêmera com token, canal unix `0600` do usuário e texto só em memória; risco residual é foco errado no alvo e colisão com o teclado físico durante o envio |
| A porta COM permite regravar o firmware e, se o console estiver nela, executar código na placa | aceito no protótipo |
| Outro adaptador serial do mesmo modelo receber o que é enviado | a porta fica fixada pelo número de série (`ext/crossing.port`); com várias e nenhuma fixada, nada é enviado. Aberto: a primeira placa vista sozinha é fixada sem confirmação |
| A alimentação e o terra dos dois computadores se encontram na placa, sem isolador | aberto |

Freios: o teclado físico só é capturado com o ponteiro na faixa do alvo; sem a placa a faixa não é
criada; a placa solta teclas e botões depois de 1 s de silêncio. A faixa não lê dispositivo de
entrada: o compositor entrega eventos só enquanto o ponteiro está nela ou preso nela. Exceção a
`layer-138`: o botão Enviar do settings digita texto no alvo com o ponteiro no host, só como ação
declarada da página local efêmera (texto UTF-8 sem controle; nunca emite Super/Menu, e os modos
Unicode exigem a fonte de entrada correspondente ativa no alvo).

A tela de `redemoinho crossing settings` é um servidor local que existe só enquanto o comando roda.
Controles: `127.0.0.1` em porta efêmera, `Host` e `Origin` exatos, token novo a cada execução e fora
da linha de comando do navegador, CSP sem rede externa, corpo limitado, só as ações declaradas e
canal local em socket unix `0600` no `XDG_RUNTIME_DIR` do usuário.

| Risco da tela | Situação |
|---|---|
| O botão grava o firmware do checkout, inclusive o que não tem commit, numa placa que digita no alvo | aceito no protótipo; a tela avisa quando há mudança sem commit |
| Quem obtém o token da execução grava a placa e alarga o trecho de travessia | mitigado pelos controles acima |
| Processo do mesmo usuário já acessa a serial e o arquivo de configuração | aceito; o token não protege contra ele |

Próximo passo: adaptador serial só com TX, RX e GND em outros pinos, com o console fora deles.

### Manutenção do modelo

- Revisar esta seção quando entrar host, serviço, stack, rota, API, grant de ACL, regra de
  firewall, enrollment, backup ou provedor novo; e depois de qualquer incidente.
- Cada linha tem dono. Risco residual `Aberto` vira item de trabalho aberto com o id da ameaça;
  `Aceito` fica registrado aqui e é revisto na próxima mudança do ativo.
- O modelo não guarda segredo, IP, domínio real nem nome de pessoa: ele usa os papéis do
  `docs/architecture.md` e aponta o caminho do detalhe no README do host ou do stack.
- A API do Redemoinho e qualquer API futura citam esta seção no próprio desenho e não
  substituem o modelo por uma lista de requisitos solta.

## Reportar uma vulnerabilidade

Não abra issue pública para falha de segurança. Fale direto com o mantenedor, **Fulano Exemplo**,
pelo canal privado já combinado. Se o repo um dia for público no GitHub, ative o *Private
Vulnerability Reporting* e troque este parágrafo pelo canal dele.

No relato, mande:

- versão/commit e o comando que reproduz;
- o arquivo ou a entrada de manifesto envolvida;
- o impacto (execução, leitura, escrita, negação, vazamento);
- a menor prova de conceito possível, **sem segredo real** (redija token, senha e IP).

O que o projeto se compromete a fazer: confirmar o recebimento, reproduzir, corrigir na `main`,
registrar o teste que impede a volta e avisar quem consome os artefatos. Não há SLA contratual;
há prioridade sobre qualquer trabalho de estética.

Fora do escopo desta política de identidade: falha em app de terceiro (serviço de mídia, Firefox etc.),
no pacote do Arch ou no kernel; o relato vai para o projeto certo. A infra da casa tem o modelo
na seção **Modelo de ameaça do ambiente (MITRE ATT&CK)** e o relato dela vai para o `admin`, pelo
mesmo canal privado. Se o tema for o vetor da identidade, ele continua dentro do escopo.

## Versões suportadas

- `main` é a única linha suportada nesta fase (v0.x, seed).
- Correção de segurança entra na `main` e no próximo artefato gerado.
- Não há LTS nem backport até o repo de identidade existir e ter release versionada.
- Artefato antigo em `dist/` não é suportado; regenere.

## Testes e comandos

```sh
make -C apps/brand-generator check          # gera/conferem e roda os testes, inclusive segurança
make -C apps/brand-generator test           # só os testes
make -C apps/brand-generator fuzz           # fuzzer do SVG (FUZZ_ITERATIONS, padrão 1000)
python3 tests/brand/desktop/fuzz/fuzz_svg.py --iterations 1000 --seed 194
python3 apps/brand-generator/desktop/make_icon_theme.py --check
gitleaks dir --redact .      # aviso de segredo, nunca o valor
```

`tests/brand/desktop/test_security.py` cobre: política presente e com todas as invariantes, SVG hostil
recusado, ausência de rede nos scripts da identidade, ausência de segredo de alto sinal,
instalador preso a `$HOME`, manifesto sem caminho absoluto e `SHA256SUMS` do upstream (soma certa,
arquivo fora da lista, linha inválida, caminho absoluto, `..` e symlink recusados). O
`tests/brand/desktop/test_fuzz.py` roda o fuzzer com semente fixa e falha se um token hostil passar.

## Lacunas conhecidas

1. O validador de SVG é conservador e baseado em texto, não num parser XML completo; um SVG
   exótico pode ser recusado sem ser malicioso. Isso é preferível a aceitar demais.
2. O gerador confia no SVG que o pacote instalou; a fronteira de confiança é o gerenciador de
   pacotes do Arch. Ele valida estrutura, não a origem do pacote.
3. O SVG instalado pelo sistema não tem checksum (a fronteira é o gerenciador de pacotes); o logo
   versionado em `desktop/upstream/` tem `SHA256SUMS` conferido no `--check`.
4. O **launcher Android** ainda não tem adaptador; quando tiver, herda S2–S10. O menu
   do Sway (Rofi) é outro assunto e não é o launcher Android.
5. O fuzzer é textual e de corpus pequeno: cobre o validador, não um parser XML completo nem o
   renderizador de cada app.
6. O modelo do ambiente é o primeiro inventário da casa, da VPS e do `mobile`. As
   lacunas de saída aberta, WAF, log imutável, disco cifrado do `desktop` e failover aparecem como
   risco residual nas tabelas e ainda não têm mitigação fechada.

## Revisão

Revisar este arquivo quando: mudar o gerador de SVG, o instalador, o contrato do **launcher
Android**, a licença, a origem dos logos ou o modelo de ameaça da casa. No ambiente, revisar
quando entrar host, serviço, stack, rota, API, grant de ACL, regra de firewall, enrollment, backup
ou provedor novo, e depois de incidente. A regra de ouro continua: **na dúvida, não executa, não
baixa, não pede root e não guarda segredo.**
