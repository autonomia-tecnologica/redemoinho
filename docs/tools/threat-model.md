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

model/<domínio>/T*.yaml ─┐
state-sources.yaml ──────┼─▶ validate ─▶ levantador ─▶ JSON por técnica
i18n/pt-BR.yaml ─────────┘                           └─▶ relatório pt-BR
```

| peça | o que é | quem escreve |
|---|---|---|
| `deps/mitre-attack.txt` | pacote bruto declarado: arquivo, versão (tag fixa), URL da release e sha256, com a linha de aprovação | a pessoa aprova; a sessão propõe |
| `frameworks/mitre-attack/<versão>/` | o STIX 2.1 baixado e o `SHA256SUMS`; não versionado (o Enterprise tem 55 MB) | `make threat-model-fetch` |
| `tools/threat-model/catalog/` | catálogo derivado e compacto, um arquivo por tática | `make threat-model-catalog`; nunca à mão |
| `tools/threat-model/state-sources.yaml` | inventário das fontes de estado que as regras podem ler | a sessão, revisado pelo arquiteto |
| `tools/threat-model/model/<domínio>/T*.yaml` | estado da modelagem: triagem, ids de mitigação e detecção, regras e decisão do arquiteto; sem prosa | a sessão (itens 413 e 415), aprovado pelo arquiteto |
| `tools/threat-model/i18n/pt-BR.yaml` | traduções pt-BR por id (domínio, tática, técnica, mitigação e texto curto da entrada) | a IA uma vez, revisada pelo arquiteto por exceção |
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
python3 tools/threat-model/cli.py evaluate         # JSON do levantador, por técnica
python3 tools/threat-model/cli.py report           # relatório pt-BR do estado e das traduções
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

O `evaluate` e o `report` são o levantador e o relatório: os dois leem só o estado versionado e o
catálogo de traduções, sem rede e sem LLM, e dão o mesmo resultado em duas execuções. O `report`
falha se faltar tradução, para o texto em inglês do ATT&CK nunca aparecer no documento.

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

## Estado: um arquivo por técnica-mãe

`tools/threat-model/model/<domínio>/T1234.yaml` guarda o estado da técnica e de todas as
subtécnicas dela. A modelagem é salva como estado (ids, enums, regras e a decisão do arquiteto),
nunca como prosa; o texto pt-BR que o arquiteto lê é gerado do estado e do catálogo de traduções.
Por que por técnica-mãe e não por tática nem por subtécnica:

- por tática repetiria o estado da técnica que está em várias táticas, e duas cópias divergem;
- por subtécnica seriam quase mil arquivos pequenos, e o estado da mãe e das filhas anda junto
  (as mitigações se repetem);
- um arquivo por técnica dá diff pequeno, revisão por arquivo e sessões em paralelo sem conflito.

O lote de uma tática lê a lista de técnicas no arquivo da tática e abre o arquivo de cada uma; a
técnica já analisada em outra tática é pulada.

Nome, táticas e plataformas não se repetem no estado: vêm do catálogo pelo id. O validador confere
que o id existe, que toda subtécnica do catálogo tem entrada e que mitigação e componente citados
são do ATT&CK para aquela técnica.

```yaml
technique: T1234            # id da técnica-mãe; igual ao nome do arquivo
domain: enterprise-attack   # igual à pasta
entries:                    # a mãe e cada subtécnica, um id por entrada
  - id: T1234
    applicability: applicable      # applicable | not_applicable | uncontrollable | pending
    protectable: true              # se o ambiente consegue proteger
    mitigations:
      - id: M1035                  # mitigação do ATT&CK para esta técnica
        rule: {...}                # regra que confere o estado
      - id: M1032
        not_adopted: true          # não adotada, sem regra; o motivo fica nas traduções
    detection:
      data_components: [DC0067]    # componentes do ATT&CK para esta técnica
      rule: {...}
    gaps:
      - source: cloudflare-dns     # fonte de estado indefinida
        backlog: 416               # item que vai definir o estado
  - id: T1234.001
    applicability: uncontrollable
    reduce:                        # o que o repo ainda reduz, sem entrar na conta
      - rule: {...}
  - id: T1234.002
    applicability: applicable
    decision: mitigated            # mitigated | risk_accepted (decisão do arquiteto)
    decision_reason: o que o arquiteto considerou suficiente
    detection:
      data_components: [DC0067]
      rule: {...}
```

O texto que explica a triagem (o antigo `reason`), os procedimentos e o "como" de cada mitigação
não ficam no estado: ficam no catálogo de traduções, na seção `entries` (ou `mitigations`), pelo
id. Assim a modelagem é determinística e o relatório é sempre gerado, nunca editado à mão.

Regras do esquema (o freio é `tools/threat-model/threatmodel/schema.py`): `pending` e
`not_applicable` não levam análise nem regra; `uncontrollable` não leva `mitigations` nem
`detection`, só `reduce`; `reduce` é só de `uncontrollable`; mitigação não adotada é
`not_adopted: true` e não tem regra; `decision` é só de entrada aplicável e contada (subtécnica,
ou técnica-mãe sem subtécnica), exige `decision_reason` e nunca é escrita pelo código; lacuna
aponta um item do backlog; campo desconhecido reprova. O exemplo completo e fictício (T9001) está
em
[`tests/fixtures/model/`](../../tools/threat-model/tests/fixtures/model/enterprise-attack/T9001.yaml).

### Triagem (fase 2)

Os valores de `applicability` ficam em inglês, como o esquema define: `applicable` (aplicável),
`not_applicable` (não aplicável) e `uncontrollable` (não controlável). A triagem de toda entrada
está nos arquivos do estado, só com o valor; o motivo de uma linha fica em
`tools/threat-model/i18n/pt-BR.yaml`, na seção `entries`, pelo id. O freio é
`tools/threat-model/tests/test_coverage.py`: entrada do catálogo sem arquivo no modelo, ou com
`pending`, reprova a suíte (a mesma conferência sai em `validate --complete`); entrada sem
tradução reprova `tests/test_i18n.py` e o comando `report`.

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
arquivos com aplicáveis, e `grep -n "dúvida\|suposição" tools/threat-model/i18n/pt-BR.yaml` lista
as entradas incertas.

## Traduções e relatório

O catálogo de traduções [`i18n/pt-BR.yaml`](../../tools/threat-model/i18n/pt-BR.yaml) tem as
seções `domains`, `tactics`, `techniques`, `mitigations` e `entries`, todas por id. O relatório
(`cli.py report`) junta o estado, o catálogo do ATT&CK e as traduções, e mostra, por tática,
técnica e subtécnica, a triagem, o que o levantador encontrou (estado definido, detecção,
mitigações com evidência), as lacunas e a decisão do arquiteto. O mesmo estado e as mesmas
traduções dão o mesmo Markdown: duas execuções são idênticas, sem data e sem caminho de máquina.

Id do estado ou do catálogo sem tradução reprova em teste e faz o `report` sair com erro; é assim
que o conteúdo em inglês do ATT&CK não aparece no documento. As traduções dos nomes e das
descrições curtas são geradas uma vez por IA e revisadas pelo arquiteto por exceção; o relatório
nunca é editado à mão.

O estado já entregue pela triagem migra para esse formato sem perder nada: o valor de
`applicability` continua no `model/`, e o motivo de uma linha de cada entrada (831 no total) foi
movido para `i18n/pt-BR.yaml`, pelo id. `tests/test_report.py` e `tests/test_i18n.py` cobrem a
migração e a cobertura das traduções.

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
`tools/threat-model/threatmodel/rules.py`; o avaliador (`threatmodel/evaluator.py`, item 414) usa a
mesma gramática.

## Definições

- **Estado definido** (de uma entrada aplicável): a entrada tem ao menos uma regra (de mitigação
  ou de detecção), toda regra dela é avaliável e toda regra deixa evidência: os arquivos e as
  chaves que ela lê existem no repo e nenhuma fonte de que depende está `undefined`. Quer dizer
  que o repo descreve o bastante para responder sobre a técnica, seja a resposta boa ou ruim.
  Regra sem evidência não conta.
- **Mitigada**: é decisão final do arquiteto, registrada no estado da entrada (`decision:
  mitigated` e `decision_reason`). O código só levanta a evidência (mitigações do ATT&CK aplicadas
  e o estado que as sustenta); não existe gradiente e o código nunca marca mitigado. A entrada que
  o arquiteto ainda não revisou aparece como **a revisar**; `decision: risk_accepted` é risco
  aceito e não entra no percentual de mitigado.
- **Lacuna**: a análise diz que a técnica depende de estado que o repo não define (fonte
  `undefined` no inventário). A entrada leva `gaps` com o item do backlog que vai definir o estado,
  e não conta como estado definido enquanto a fonte não mudar de status. O levantador também
  aponta como lacuna o arquivo ou a chave que a regra lê e não existe.
- **Não analisada**: aplicável sem regra ainda. Não é lacuna: é trabalho dos lotes. Não conta como
  estado definido.
- **Não controlável** (`uncontrollable`): o que vem de fora e não depende do estado, como
  reconhecimento externo e varredura ativa. Fica fora dos dois percentuais e aparece à parte, com
  o que o repo ainda pode reduzir (`reduce`; ex.: não publicar registro DNS por serviço).
- **Não aplicável**: a técnica não tem alvo no ambiente (ex.: plataforma que a casa não usa).

Fonte gerada por código não é estado: o Caddyfile do NAS sai do `render.py` e não é versionado, então
a regra lê o catálogo de serviços, que é a fonte declarativa. O levantador nunca executa código.

## Levantador (item 414)

`cli.py evaluate` lê o estado, o inventário e o repo, e gera JSON por técnica e subtécnica com:

- `applicability` e `counted` (a técnica-mãe com subtécnica não conta; a decisão é da subtécnica);
- `defined`: se o estado definido responde à técnica (regra avaliável e com evidência);
- `detectable`: se a regra de detecção passa;
- `mitigation_evidence`: ids das mitigações cujo estado confere (evidência, não decisão);
- `gaps`: fonte indefinida, arquivo ausente ou chave ausente, com `file` e `key`;
- `evidence`: a linha que o check leu;
- `decision`: a decisão do arquiteto lida do estado (`mitigated`, `risk_accepted` ou `to_review`).

O levantador nunca grava `mitigated` por conta própria, não usa rede, não usa LLM e não executa
código; o valor da instância nunca é lido, só a forma da variável obrigatória. Duas execuções dão o
mesmo JSON. O resumo (`summary`) usa a contagem por subtécnica e é o mesmo número que o relatório
mostra.

## Indicadores

Denominador dos dois percentuais: as unidades de contagem aplicáveis. A unidade é a subtécnica; a
técnica-mãe só conta quando não tem subtécnica, porque a técnica é tomada como o conjunto das
subtécnicas. Não controláveis e não aplicáveis ficam fora; não controláveis são listadas à parte.

- **% de estado definido** = unidades aplicáveis com estado definido ÷ unidades aplicáveis.
- **% mitigado** = unidades aplicáveis com `decision: mitigated` ÷ unidades aplicáveis.

O levantador gera os dois números e a lista por técnica (estado definido, evidência, lacuna,
decisão). Os números só valem com a triagem completa: enquanto houver unidade `pending` (ou
ausente do estado), o levantador não publica percentual e o relatório diz por quê.

### Razão estado/código

O terceiro indicador do `README.md` mede se o repo é mais estado do que código (o número e a
publicação são do item 417). Os limites são a decisão do arquiteto:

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
| 1 | 411, 412 | este desenho, esquema e validador, importador e catálogo v20.1 | as decisões abaixo |
| 2 | 413 | um arquivo por técnica-mãe com a triagem de todas as entradas (feita) | a lista das `applicable` e das `uncontrollable`, por exceção |
| 3 | 414 | avaliador das regras e levantador (JSON, evidência por regra) | a saída de exemplo |
| 4 | 415 | análise e regras, um lote por tática, na ordem: acesso inicial, credenciais, persistência, escalada de privilégio, depois o resto | cada lote; a regra é o que conta |
| 5 | 416 | estado que falta (primeiro o DNS da Cloudflare) | o desenho de cada estado novo |
| 6 | 417 | indicadores no `README.md` e conferência na CI | os números antes de publicar |
| 7 | 418 | auditoria opcional da cobertura por LLM, só aponta | os achados |

Ao fim de cada lote, esta seção registra a tática feita, quantas entradas ficaram com regra, as
lacunas abertas e o próximo lote.

Situação: fases 1 e 2 entregues; fase 3 (levantador e relatório) entregue com o formato de estado
por id e o catálogo de traduções. A triagem cobre as 15 táticas do Enterprise e as 12 do Mobile:
831 entradas triadas, 529 `applicable`, 202 `not_applicable` e 100 `uncontrollable` (Enterprise
409, 200 e 97; Mobile 120, 2 e 3). Pela contagem por subtécnica, são 702 unidades: 424 aplicáveis,
195 não aplicáveis e 83 não controláveis. Falta a revisão do arquiteto por exceção; nenhum lote
analisado (fase 4), então o estado definido e o mitigado estão em 0%.

## Licença e atribuição

Os termos de uso do ATT&CK permitem uso livre (pesquisa, desenvolvimento, uso comercial) desde que
toda cópia reproduza o aviso de copyright da MITRE e a licença. Por isso todo arquivo do catálogo
leva `notice` (o aviso do próprio STIX, tirado da `marking-definition` do bundle) e `license` (o
texto de [`attack-terms.txt`](../../tools/threat-model/attack-terms.txt), copiado da página de termos
de uso do ATT&CK). O aviso traz o ano porque é o texto exigido pela licença; ano de licença ou
copyright exigido por terceiro é dado válido em arquivo versionado, e a proibição do harness vale
para metadado de autoria ou de quando algo foi feito, que é papel do commit.

## Decisões do arquiteto

As decisões que antes estavam em aberto (D1 a D6) foram respondidas e valem no código e nos testes:

| tema | decisão vigente |
|---|---|
| unidade da contagem | só a subtécnica; a técnica-mãe só conta quando não tem subtécnica, porque a técnica é o conjunto das subtécnicas |
| critério de mitigada | não há gradiente: o código levanta a evidência e a decisão final é do arquiteto, por unidade, como estado (`decision: mitigated` ou `risk_accepted`, com `decision_reason`); técnica não revisada aparece como "a revisar" |
| razão estado/código | a lista da seção "Razão estado/código": template `j2` e unit são configuração; comentário não conta |
| publicação parcial | não publica percentual enquanto houver unidade pendente de triagem ou ausente do estado |
| fonte do levantador | só a fonte declarativa; o levantador nunca executa código |
| ano no aviso de licença | o ano do aviso exigido pela licença é dado válido e fica; a proibição de data vale para autoria e histórico |

O `ARCH.md` guarda a decisão de desenho; este documento mostra como o código e os testes a aplicam.
