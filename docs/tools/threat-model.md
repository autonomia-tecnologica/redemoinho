# threat-model

Modelo de ameaça determinístico do redemoinho, em cima do MITRE ATT&CK (matrizes Enterprise e
Mobile). A ferramenta mora em [`tools/threat-model/`](../../tools/threat-model/) e responde, para
cada técnica e subtécnica do ATT&CK, três perguntas sobre o **estado definido** no repo: dá para
saber pelo estado (estado definido), está mitigada e onde falta estado (lacuna). Termos de base
estão no [glossário](../glossario.md#modelo-de-ameaça).

O princípio vem das decisões do arquiteto no [`ARCH.md`](../../ARCH.md): o modelo nunca é feito por
IA. A IA pesquisa e escreve a análise de cada técnica; o que entra como verdade é o que o código
confere e o arquiteto aprova. A medida é do que a definição entregaria se fosse aplicada do zero,
não do que está aplicado hoje. A seção **Modelo de ameaça do ambiente (MITRE ATT&CK)** do
[`SECURITY.md`](../../SECURITY.md) é o ponto de partida feito à mão; este modelo a substitui aos
poucos, por tática.

## Peças e fluxo

```
deps/mitre-attack.txt ──fetch──▶ frameworks/mitre-attack/<versão>/*.json   (não versionado)
                                         │ import (confere sha256 e versão)
                                         ▼
                        tools/threat-model/catalog/<domínio>/*.yaml      (gerado, versionado)
tools/threat-model/state-sources.yaml ─┐
tools/threat-model/model/<domínio>/T*.yaml ─┼─▶ validate (fase 1) ─▶ levantador (item 414)
estado do repo (ansible/, hosts/, ...) ─┘                                    │
                                                         percentuais e lacunas (item 417)
```

| peça | o que é | quem escreve |
|---|---|---|
| `deps/mitre-attack.txt` | pacote bruto declarado: arquivo, versão (tag fixa), URL da release e sha256, com a linha de aprovação | a pessoa aprova; a sessão propõe |
| `frameworks/mitre-attack/<versão>/` | o STIX 2.1 baixado e o `SHA256SUMS`; não versionado (o Enterprise tem 55 MB) | `make threat-model-fetch` |
| `tools/threat-model/catalog/` | catálogo derivado e compacto, um arquivo por tática | `make threat-model-catalog`; nunca à mão |
| `tools/threat-model/state-sources.yaml` | inventário das fontes de estado que as regras podem ler | a sessão, revisado pelo arquiteto |
| `tools/threat-model/model/<domínio>/T*.yaml` | triagem, análise e regras, um arquivo por técnica-mãe | a sessão (itens 413 e 415), aprovado pelo arquiteto |
| `tools/threat-model/attack-terms.txt` | licença do ATT&CK como a MITRE publica, copiada em todo arquivo do catálogo | fixo |

## Comandos

```sh
make threat-model-fetch     # baixa o STIX fixado, confere o hash; idempotente
make threat-model-catalog   # STIX -> catálogo (python3 tools/threat-model/cli.py import)
make test-threat-model      # suíte da ferramenta (atalho de test-tools/threat-model)
python3 tools/threat-model/cli.py import --check   # sai 1 se o catálogo versionado divergir
python3 tools/threat-model/cli.py validate         # inventário de estado e arquivos do modelo
python3 tools/threat-model/cli.py validate --complete   # e exige triagem de toda entrada do catálogo
python3 tools/threat-model/cli.py triage           # contagem das entradas por aplicabilidade
```

O `fetch` é o único passo com rede. Abre só as URLs do `deps/mitre-attack.txt` (HTTPS) e grava em
`frameworks/mitre-attack/<versão>/`. Arquivo presente com o hash certo não é baixado de novo;
arquivo presente com outro hash é recusado e fica como está (a pessoa apaga se quiser baixar de
novo); download com hash divergente é descartado e a mensagem mostra o hash calculado. Os hosts
que o download usa são `github.com` e `release-assets.githubusercontent.com` (o GitHub redireciona
o asset da release para lá). Outra pasta entra por `--frameworks` (fetch) e `--source` (import).

O `import` lê os JSON, confere o sha256 de cada um contra o pin, confere que a coleção do bundle é
a versão fixada e STIX 2.1, e gera o catálogo. Mesma entrada, mesmos bytes: listas ordenadas, sem
data nem caminho de máquina, e arquivo velho na pasta do domínio é apagado.

Atualizar a versão do ATT&CK é decisão do arquiteto: troca a tag e os hashes no `deps/`, roda o
`fetch` e o `import`, e o diff do catálogo mostra o que mudou.

## Catálogo derivado: um arquivo por tática

Cada domínio (`enterprise-attack`, `mobile-attack`) tem uma pasta com:

- `index.yaml`: origem (versão, arquivo, sha256, URL), contagens e a ordem das táticas;
- `NN-<tática>.yaml`: as técnicas e subtécnicas da tática, na ordem da matriz;
- `mitigations.yaml`, `detection-strategies.yaml`, `data-components.yaml`: id, nome e URL.

Campos de cada técnica no catálogo: `id`, `name`, `parent` (só na subtécnica), `tactics` (ids TA*),
`platforms`, `mitigations` (ids M*), `detection_strategies` (ids DET*), `data_components` (ids DC*,
as fontes de dados) e `url`. O texto longo em inglês não é copiado; o nome fica como no original,
como os ids. Objeto revogado ou obsoleto (`revoked`, `x_mitre_deprecated`) não entra.

Por que por tática: é a unidade dos lotes de análise (item 415), e a pessoa lê o catálogo na mesma
ordem da matriz do ATT&CK. Uma técnica que pertence a várias táticas aparece em cada uma; isso só é
aceitável porque o catálogo é gerado e nunca editado.

Fontes de dados: a partir da v18 o ATT&CK trocou as *data sources* por estratégias de detecção
(DET), que apontam para analíticas, que apontam para componentes de dados (DC). O catálogo guarda
as estratégias e os componentes alcançados por elas; as *data sources* antigas estão obsoletas no
STIX e ficam fora.

Na v20.1 o catálogo tem 227 técnicas e 479 subtécnicas no Enterprise (15 táticas) e 78 técnicas e
47 subtécnicas no Mobile.

## Modelo: um arquivo por técnica-mãe

`tools/threat-model/model/<domínio>/T1234.yaml` guarda a técnica e todas as subtécnicas dela.
Por que por técnica-mãe e não por tática nem por subtécnica:

- por tática repetiria a análise da técnica que está em várias táticas, e duas cópias divergem;
- por subtécnica seriam quase mil arquivos pequenos, e a análise da mãe e das filhas anda junta
  (as mitigações se repetem);
- um arquivo por técnica dá diff pequeno, revisão por arquivo e sessões em paralelo sem conflito.

O lote de uma tática lê a lista de técnicas no arquivo da tática e abre o arquivo de cada uma; a
técnica já analisada em outra tática é pulada.

Nome, táticas e plataformas não se repetem no modelo: vêm do catálogo pelo id. O validador confere
que o id existe, que toda subtécnica do catálogo tem entrada e que mitigação e componente citados
são do ATT&CK para aquela técnica.

```yaml
technique: T1234            # id da técnica-mãe; igual ao nome do arquivo
domain: enterprise-attack   # igual à pasta
entries:                    # a mãe e cada subtécnica, um id por entrada
  - id: T1234
    applicability: applicable      # applicable | not_applicable | uncontrollable | pending
    reason: uma linha em pt-BR com o motivo da triagem
    procedures: como atacam, em pt-BR, a partir dos procedure examples do ATT&CK
    protectable: true              # se o ambiente consegue proteger
    mitigations:
      - id: M1035                  # mitigação do ATT&CK para esta técnica
        how: como o ambiente aplica, em pt-BR
        rule: {...}                # regra que confere o estado
      - id: M1032
        not_adopted: por que não adota (sem regra)
    detection:
      data_components: [DC0067]    # componentes do ATT&CK para esta técnica
      how: onde o estado define a coleta
      rule: {...}
    gaps:
      - source: cloudflare-dns     # fonte de estado indefinida
        backlog: 416               # item que vai definir o estado
  - id: T1234.001
    applicability: uncontrollable
    reason: ...
    reduce:                        # o que o repo ainda reduz, sem entrar na conta
      - how: não publicar DNS por serviço
        rule: {...}
```

Regras do esquema (o freio é `tools/threat-model/threatmodel/schema.py`): `pending` e
`not_applicable` não levam análise nem regra; `uncontrollable` não leva `mitigations` nem
`detection`, só `reduce`; `reduce` é só de `uncontrollable`; mitigação não adotada tem motivo e
não tem regra; lacuna aponta um item do backlog; campo desconhecido reprova. O exemplo completo e
fictício (T9001) está em
[`tests/fixtures/model/`](../../tools/threat-model/tests/fixtures/model/enterprise-attack/T9001.yaml).

### Triagem (fase 2)

Os valores de `applicability` ficam em inglês, como o esquema define: `applicable` (aplicável),
`not_applicable` (não aplicável) e `uncontrollable` (não controlável). A triagem de toda entrada
está nos arquivos do modelo, com `reason` em uma linha. O freio é
`tools/threat-model/tests/test_coverage.py`: entrada do catálogo sem arquivo no modelo, ou com
`pending`, reprova a suíte (a mesma conferência sai em `validate --complete`).

Critérios usados na primeira passada:

- plataforma: técnica só de Windows, macOS, ESXi ou suíte de escritório em nuvem é
  `not_applicable`. O único Windows citado no repo é o PC da LAN que imprime pelo CUPS
  ([`services/cups.md`](../services/cups.md)), que não é estado definido; o motivo diz isso em
  cada entrada, para o arquiteto decidir se o PC entra no modelo;
- SaaS e nuvem: GitHub, Cloudflare, B2 e a conta da VPS tornam aplicáveis algumas técnicas de
  `IaaS`, `SaaS` e `Identity Provider`; o motivo marca "dúvida" quando o ATT&CK mira AWS, Azure,
  GCP ou Entra ID e o ambiente só tem o análogo (painel da VPS, OIDC do Headscale, regras do
  Authelia);
- aparelhos de rede: técnicas de `Network Devices` ficam aplicáveis por causa do roteador da casa,
  cujo estado é indefinido (lacuna);
- `uncontrollable`: reconhecimento, desenvolvimento de recursos e o que acontece na operadora
  (troca de SIM, SS7, interferência de rádio); o motivo traz "reduzível:" com o que o repo ainda
  pode reduzir, que vira `reduce` com regra na fase 4;
- na dúvida entre aplicável e não, a entrada fica aplicável e o motivo diz "dúvida"; fato que o
  repo não afirma aparece como "suposição".

Para revisar por exceção: `grep -rl "applicability: applicable" tools/threat-model/model/` lista os
arquivos com aplicáveis, e `grep -rn "dúvida\|suposição" tools/threat-model/model/` lista as
entradas incertas.

## Linguagem das regras

A regra é dado, não código: um mapa com `check`, ou `all`, `any` e `not` sobre regras. Só lê
arquivo versionado do repo, sem rede, sem LLM e sem executar nada. Cada check nomeia o arquivo e a
chave ou o padrão que lê, e isso é a evidência que o levantador mostra.

| check | campos | o que confere |
|---|---|---|
| `file_exists` | `path` | o arquivo existe |
| `yaml_value`, `json_value`, `hujson_value` | `file`, `key`, `op`, `value` | valor numa chave `a.b[*].c`; `op`: `present`, `absent`, `equals`, `in`, `contains`, `not_contains`, `all_equal`, `all_in`, `none_equal` |
| `text_match` | `file`, `pattern`, `expect` | regex presente ou ausente (Caddyfile, nftables, unit); a evidência é a linha |
| `required_var` | `role`, `var` | a instância é obrigada a declarar a variável (`<role>_required_vars` do role); a forma, nunca o valor |
| `source` | `id` | depende de uma fonte do inventário; fonte `undefined` torna a regra não avaliável |

Caminho é relativo à raiz do repo, sem `..`, e nunca dentro de `instance/` (a instância entra só
pela forma), de `frameworks/` ou do próprio `tools/threat-model/`. A gramática é validada em
`tools/threat-model/threatmodel/rules.py`; o avaliador é o item 414 e usa a mesma gramática.

## Definições

- **Estado definido** (de uma entrada aplicável): a entrada tem ao menos uma regra (de mitigação
  ou de detecção) e toda regra dela é avaliável: os arquivos e as chaves que ela lê existem no
  repo e nenhuma fonte de que depende está `undefined`. Quer dizer que o repo descreve o bastante
  para responder sobre a técnica, seja a resposta boa ou ruim.
- **Mitigada**: tem estado definido, tem ao menos uma mitigação adotada (com regra) e toda
  mitigação adotada passa. O critério exato está em "Decisões do arquiteto pendentes" (D1).
- **Lacuna**: a análise diz que a técnica depende de estado que o repo não define (fonte
  `undefined` no inventário). A entrada leva `gaps` com o item do backlog que vai definir o estado,
  e não conta como estado definido enquanto a fonte não mudar de status.
- **Não analisada**: aplicável sem regra ainda. Não é lacuna: é trabalho dos lotes. Não conta como
  estado definido.
- **Não controlável** (`uncontrollable`): o que vem de fora e não depende do estado, como
  reconhecimento externo e varredura ativa. Fica fora dos dois percentuais e aparece à parte, com
  o que o repo ainda pode reduzir (`reduce`; ex.: não publicar registro DNS por serviço).
- **Não aplicável**: a técnica não tem alvo no ambiente (ex.: plataforma que a casa não usa).

Fonte gerada por código não é estado: o Caddyfile do NAS sai do `render.py` e não é versionado, então
a regra lê o catálogo de serviços, que é a fonte declarativa (ver D5).

## Indicadores

Denominador dos dois percentuais: entradas com `applicability: applicable`, contando técnica e
subtécnica como um id cada. Não controláveis e não aplicáveis ficam fora; não controláveis são
listadas à parte.

- **% de estado definido** = entradas aplicáveis com estado definido ÷ entradas aplicáveis.
- **% mitigado** = entradas aplicáveis mitigadas ÷ entradas aplicáveis.

O levantador (item 414) gera os dois números e a lista por técnica (estado definido, mitigada,
lacuna, evidência). Os números só valem com a triagem completa: enquanto houver entrada `pending`,
o levantador informa quantas faltam e não publica percentual (D4).

### Razão estado/código

O terceiro indicador do `README.md` mede se o repo é mais estado do que código. Desenho proposto
(o número é do item 417; os limites estão em D3):

- conta linhas não vazias que não são comentário;
- **estado**: `yaml`, `yml`, `json`, `toml`, `ini`, `conf`, `hujson`, `nft`, `j2`, `Caddyfile`,
  units do systemd (`service`, `timer`) e `.desktop`;
- **código**: `py`, `sh`, `bash`, `js`, `mjs`, `kt`, `java`, `rs`, `lua`;
- **fora da conta**: Markdown, testes e fixtures (`tests/`, `fixtures/`), arquivos gerados
  (`dist/`, o catálogo do ATT&CK), o próprio modelo de ameaça (é análise, não estado da rede),
  `vendor/`, lockfiles, `instance/` e os repos aninhados (`extras/`, `media/`, `games/`).

## Fontes de estado de hoje

O inventário versionado é [`state-sources.yaml`](../../tools/threat-model/state-sources.yaml); o
teste reprova caminho que não existe. Resumo:

| fonte | status | onde |
|---|---|---|
| roles do Ansible | definida | `ansible/playbooks/site.yml`, `ansible/roles/*/` |
| forma da instância | definida | `*_required_vars` dos roles, `hosts/nas/deploy.example.yaml`, `services/*/env.example` |
| catálogo de serviços | definida | `hosts/desktop/services.yaml` |
| valores da VPS, pessoas e grupos | definida | `hosts/vps/vps.yaml`, `hosts/vps/people.yaml` |
| ACL da tailnet | definida | `hosts/vps/host/headscale/policy.hujson`, `config.yaml` |
| Caddy da VPS | definida | `hosts/vps/host/caddy/Caddyfile` |
| Caddy do NAS | parcial | gerado do catálogo pelo render, não versionado |
| Authelia | definida | `hosts/vps/host/authelia/configuration.yml` |
| firewall | definida | `nftables` da VPS, do NAS e do desktop; roles `firewall` e `desktop_firewall` |
| fail2ban, SSH, sudoers | definida | `hosts/vps/host/fail2ban/`, `sshd_config.d`, role `ssh_lock`, sudoers dos roles |
| containers | definida | `compose.yaml` dos stacks, `daemon.json` do NAS |
| units, cloud-init | definida | `hosts/*/systemd/`, `services/*/systemd/`, `hosts/vps/cloud-init/` |
| cifra de disco | parcial | `hosts/nas/etc/crypttab`; o NVMe com LUKS2 é planejado; o desktop não tem |
| login do desktop | definida | greetd, PAM, Sunshine |
| backup | parcial | rotinas do NAS; o lado do B2 (retenção, escopo da chave) não é estado |
| app Android | definida | `apps/painel/android/AndroidManifest.xml` |
| cadeia de suprimentos | definida | `deps/*.txt`, `.github/workflows/ci.yml` |
| harness da IA | definida | `docs/harness/enforced.yaml` |

Lacunas que já se veem (status `undefined` no inventário):

| lacuna | por que importa | item |
|---|---|---|
| zonas e registros DNS da Cloudflare | reconhecimento externo, DNS por serviço | 416 |
| roteador da casa | acesso inicial pela LAN, UPnP, Wi-Fi | nasce no lote que precisar |
| configuração do celular | técnicas Mobile (bloqueio, cifra, fontes de app, versão) | idem |
| configuração do repo no GitHub | cadeia de suprimentos (proteção de branch, Actions) | idem |
| contas dos provedores | desenvolvimento de recursos, tomada de conta | idem |
| telemetria de host | quase toda detecção (auditd, retenção do journald, log central) | idem |
| firmware e boot | persistência pré-SO (Secure Boot, senha de UEFI) | idem |

O item do backlog de uma lacuna nasce quando a primeira técnica aplicável depende dela, para a fila
não encher de item sem uso; a entrada da técnica aponta o número.

## Modo de trabalho

O trabalho é lento de propósito: modelagem parcial e verdadeira vale mais do que completa e falsa.
Cada fase fecha com `make test-threat-model` verde e o `Estado` do item atualizado, e o que não
terminar numa sessão continua na próxima a partir desta seção.

| fase | item | entrega | o que o arquiteto revisa |
|---|---|---|---|
| 1 | 411, 412 | este desenho, esquema e validador, importador e catálogo v20.1 | as decisões pendentes abaixo |
| 2 | 413 | um arquivo por técnica-mãe com a triagem de todas as entradas (feita) | a lista das `applicable` e das `uncontrollable`, por exceção |
| 3 | 414 | avaliador das regras e levantador (JSON e texto pt-BR, evidência por regra) | a saída de exemplo |
| 4 | 415 | análise e regras, um lote por tática, na ordem: acesso inicial, credenciais, persistência, escalada de privilégio, depois o resto | cada lote; a regra é o que conta |
| 5 | 416 | estado que falta (primeiro o DNS da Cloudflare) | o desenho de cada estado novo |
| 6 | 417 | indicadores no `README.md` e conferência na CI | os números antes de publicar |
| 7 | 418 | auditoria opcional da cobertura por LLM, só aponta | os achados |

Ao fim de cada lote, esta seção registra a tática feita, quantas entradas ficaram com regra, as
lacunas abertas e o próximo lote.

Situação: fase 1 entregue; fase 2 (triagem, item 413) completa nas 15 táticas do Enterprise e nas
12 do Mobile: 831 entradas triadas, 529 `applicable`, 202 `not_applicable` e 100 `uncontrollable`
(Enterprise 409, 200 e 97; Mobile 120, 2 e 3). Falta a revisão do arquiteto por exceção; nenhum
lote analisado (fase 4).

## Licença e atribuição

Os termos de uso do ATT&CK permitem uso livre (pesquisa, desenvolvimento, uso comercial) desde que
toda cópia reproduza o aviso de copyright da MITRE e a licença. Por isso todo arquivo do catálogo
leva `notice` (o aviso do próprio STIX, tirado da `marking-definition` do bundle) e `license` (o
texto de [`attack-terms.txt`](../../tools/threat-model/attack-terms.txt), copiado da página de termos
de uso do ATT&CK). O aviso traz o ano porque é o texto exigido pela licença (ver D6).

## Decisões do arquiteto pendentes

Decisões grandes que os documentos fundadores não resolvem. A sessão não as tomou; o desenho acima
usa a opção marcada como provisória até a resposta.

**D1. Critério de "mitigada".**
A) todas as mitigações adotadas passam, com ao menos uma adotada (provisória);
B) ao menos uma mitigação adotada passa;
C) fração ponderada das mitigações do ATT&CK.
Recomendada: A, por ser a mais conservadora; o `MANIFESTO.md` (item 9) pede o que um teste confirma,
não a melhor leitura. Risco de A: adotar poucas mitigações facilita o "mitigada"; o freio é o
arquiteto revisar as `not_adopted` de cada lote.

**D2. Unidade da contagem.**
A) cada id aplicável conta um, técnica-mãe e subtécnica (provisória);
B) só folhas: a subtécnica, e a mãe só quando não tem subtécnica.
Recomendada: A, porque a decisão do `ARCH.md` fala em "técnicas e subtécnicas aplicáveis". Risco: a
mãe e as filhas medem a mesma superfície duas vezes, e o percentual pesa mais as técnicas com muitas
subtécnicas.

**D3. Limites da razão estado/código.**
A) a lista da seção "Razão estado/código" (provisória);
B) contar também comentário;
C) contar `j2` e units como código.
Recomendada: A, porque o `ARCH.md` define estado como "YAML, JSON e configuração" e código como
"sh, py e afins"; template e unit são configuração. O ponto em aberto é se comentário conta: o
catálogo de serviços tem muito comentário, e contá-lo inflaria o estado.

**D4. Publicar percentual antes da triagem completa.**
A) não publica enquanto houver entrada `pending` (provisória);
B) publica sobre as triadas, com o total de pendentes ao lado.
Recomendada: A, pelo `ARCH.md` ("a publicação é a aprovação do arquiteto") e pelo `MANIFESTO.md`
(item 9): número parcial lido como total é modelagem falsa.

**D5. Estado gerado por código (Caddy do NAS, ACL renderizada).**
A) a regra lê só a fonte declarativa (o catálogo), e o levantador nunca executa código (provisória);
B) o levantador roda o render em modo puro e lê o resultado.
Recomendada: A, pela decisão do `ARCH.md` "mais estado e menos código". Risco: um defeito do render
passa despercebido pela regra; o freio dele são os testes do próprio render.

**D6. Ano no aviso de copyright de arquivo versionado.**
O harness proíbe data em arquivo versionado, sem exceção, e os termos do ATT&CK exigem reproduzir o
aviso, que traz o ano ("© 2026", "Copyright 2015-2026").
A) manter o aviso como a MITRE publica e registrar a exceção (provisória);
B) tirar o catálogo do git e gerar na hora.
Sem recomendada: os documentos fundadores não tratam do caso. Consequência de B: o catálogo deixa de
ser versionado, o que contraria a decisão do `ARCH.md` de versioná-lo.
