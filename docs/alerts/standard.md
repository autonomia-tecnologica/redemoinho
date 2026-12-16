# Padrão de alerta operacional

Este documento define o formato único dos alertas operacionais do Redemoinho. Ele vale para a API do
Redemoinho, para os testes e para qualquer fonte que publique um alerta. O código que aplica o esquema é
`apps/redemoinho/backend/alert.py` e os testes ficam em `tests/apps/redemoinho/backend/test_alert.py`.

Escopo desta versão: somente alertas operacionais. Alerta de segurança não é inventado aqui; quando
existir, entra como tipo e fonte próprios, com revisão e critério de segurança separados.

## Princípios

- Todo alerta tem a mesma forma, venha do Kuma, do Beszel, do SMART, do estado do NAS ou da própria API.
- O nível descreve o estado operacional. A cor é derivada do nível e do estado, nunca armazenada.
- "Sem dado" não é "ok". Fonte muda mantém o último estado e vira leitura desatualizada, não resolução.
- O alerta é somente leitura no aparelho: o vigia lê a API, mostra e notifica, sem biometria e sem
  escrever de volta (decisão do item 409 e `arch-134`).
- A mensagem diz o quê, onde, desde quando e o que fazer, no idioma de quem lê (original em pt-BR), direto e sem alarmismo.

## Esquema versão 1

Um alerta é um objeto JSON. Campo desconhecido reprova: incluir campo novo exige subir `schema` e
alterar este documento e o validador no mesmo commit.

| campo | tipo | obrigatório | significado |
|---|---|---|---|
| `schema` | inteiro | sim | versão do esquema; esta é `1` |
| `id` | texto | sim | identidade estável da ocorrência; não muda enquanto a condição dura |
| `dedup_key` | texto | sim | identidade da condição, igual a `<fonte>.<ativo>.<tipo>` |
| `source` | texto | sim | fonte: `kuma`, `beszel`, `smart`, `nas`, `ntfy` ou `api` |
| `asset` | texto | sim | ativo ou nó: `nas`, `vps`, `desktop`, `disco-sda`, `api` |
| `kind` | texto | sim | tipo operacional: `availability`, `resource`, `health`, `backup`, `certificate` ou `data_gap` |
| `severity` | texto | sim | nível: `info`, `warning` ou `critical` |
| `title` | texto | sim | até 200 caracteres; o quê e onde, em uma linha |
| `message` | texto | sim | até 2000 caracteres; o quê, onde, desde quando e o que fazer |
| `since` | texto | sim | ISO-8601 UTC com `Z`: quando a condição começou |
| `observed_at` | texto | sim | ISO-8601 UTC com `Z`: última leitura que sustenta o estado |
| `state` | texto | sim | `open`, `acknowledged` ou `resolved` |
| `acknowledged_at` | texto ou nulo | sim | obrigatório em `acknowledged`; nulo nos demais |
| `resolved_at` | texto ou nulo | sim | obrigatório em `resolved`; nulo nos demais |
| `silenced_until` | texto ou nulo | sim | fim do silêncio; nulo quando não há silêncio |
| `silence_reason` | texto ou nulo | sim | motivo do silêncio; sempre junto de `silenced_until` |

Regras objetivas do validador:

- `since` não pode ser posterior a `observed_at`; `acknowledged_at` e `resolved_at` não podem ser
  anteriores a `since`.
- `id` é `<fonte>.<ativo>.<tipo>@<epoch de since>`. O mesmo alerta, relido ou reiniciado, mantém o `id`;
  uma nova ocorrência da mesma condição, depois de resolvida, gera `id` novo e o mesmo `dedup_key`.
- Texto não aceita emoji, caractere de controle, linha quebrada, espaço sobrando nas pontas, `!!` ou `??`.
- `silenced_until` e `silence_reason` andam juntos.

A cor sai de `derive_color`: `critical` vira `bad`, `warning` vira `warn`, `info` vira `accent`, e
qualquer alerta `resolved` vira `muted`. A API e o app não guardam cor nem "nível 1 a 5" como verdade.

## Severidade e critério

O critério é objetivo. Não existe "achismo" de gravidade: se a condição se encaixa na linha, o nível é
aquele.

| nível | critério objetivo | exemplos |
|---|---|---|
| `critical` | o ativo está inacessível, ou há risco de perda de dado | NAS fora do ar, nó do Beszel fora, container unhealthy, SMART FAILED, backup sem sucesso na janela |
| `warning` | o ativo responde, mas um limite objetivo foi cruzado | disco em 85% ou mais, CPU em 90% por 10 min, RAM em 90%, temperatura em 80 °C, certificado com 14 dias ou menos, fonte sem leitura |
| `info` | mudança de estado sem ação pendente | recuperação, reconhecimento, evento informativo |

Padrão por tipo: `availability`, `health` e `backup` nascem `critical`; `resource`, `certificate` e
`data_gap` nascem `warning`. `info` é escolha explícita para um evento sem falha. A resolução mantém o
nível da condição no histórico; a cor é que fica neutra.

## Ciclo de vida

1. Nasce `open` quando a fonte confirma a condição. `since` é a primeira leitura que confirma, não a
   hora em que o app buscou.
2. A cada leitura nova da mesma ocorrência, `observed_at` avança e o `id` continua igual.
3. `acknowledged` existe no esquema para uma ação privilegiada futura. O vigia do aparelho não reconhece
   alerta: ele é somente leitura. "Já vi a notificação" é estado local do aparelho e não altera o alerta.
4. Resolve quando a fonte informa a volta: `state` vira `resolved`, `resolved_at` é gravado e o `id` é
   preservado no histórico.
5. Se a condição volta depois de resolvida, é uma ocorrência nova: `since` novo, `id` novo, mesmo
   `dedup_key`. Assim o aparelho notifica de novo, sem repetir a notificação a cada leitura.
6. Silêncio ou manutenção usa `silenced_until` com motivo. O alerta continua registrado e visível; só a
   notificação é contida. O fim do silêncio não resolve o alerta.

### Quando a fonte fica muda

Fonte muda não é fonte saudável. O alerta mantém o último estado e a leitura passa a `stale` depois do
intervalo esperado da fonte:

| fonte | intervalo esperado |
|---|---|
| `kuma` | 20 min |
| `beszel` | 5 min |
| `smart` | 20 min |
| `nas` | 15 min |
| `ntfy` | 15 min |
| `api` | 5 min |

Se a fonte nunca leu, o estado é `unknown`, não `current`. A resolução automática só acontece com uma
leitura de recuperação; ausência de dado nunca resolve. Quando a própria ausência é o problema, nasce um
alerta `data_gap` do tipo warning, com a mensagem "Sem leitura de X desde HH:MM. O estado de Y é
desconhecido. Verifique Z." A queda de máquina em si continua sendo `availability` critical, publicada
por quem ainda consegue ver o heartbeat, como o `watch-nas` da VPS.

## Notificação sem repetição

O vigia do app já guarda os `id` vistos e, na primeira leitura, marca o histórico inteiro como visto sem
notificar. Com o `id` estável por ocorrência, a mesma condição não notifica a cada leitura; uma nova
ocorrência, por ter `id` novo, notifica uma vez. A notificação é somente leitura, dentro do mTLS, sem
biometria; na tela de bloqueio, a versão pública mostra só o aviso genérico.

## Guia de linguagem

Título é curto e nomeia o quê e onde. A mensagem completa com desde quando e o que fazer. Frases curtas,
sem gíria, sem caixa alta, sem exclamação, sem emoji e sem palavra alarmista. Não se escreve "morreu",
"caiu", "explodiu", "urgente" ou "problema crítico": o nível já diz a gravidade. Não se culpa pessoa nem
se inventa causa.

| antes | depois |
|---|---|
| NAS caiu!!! | NAS fora do ar desde 08/12 14:05. Verifique energia e rede; o acesso volta quando o heartbeat for retomado. |
| Disco quase cheio | Disco de dados do NAS em 87% desde 08/12 11:20. Libere espaço ou amplie o volume. |
| Temperatura alta | Temperatura do NAS em 82 °C desde 08/12 15:00. Verifique ventilação e carga do sistema. |
| Sem dados do Beszel | Sem leitura do Beszel desde 08/12 14:10. O estado de NAS, VPS e desktop é desconhecido; verifique o hub. |
| Backup falhou de novo | Backup do NAS sem sucesso desde 07/12 03:30. Verifique o serviço nas-backup e o destino B2. |
| NAS voltou | NAS voltou a responder desde 08/12 14:32. Nenhuma ação é necessária. |

## Mapa de fontes

| fonte | ativo | tipo | gatilho | nível |
|---|---|---|---|---|
| Kuma push `containers` | `nas` | `availability` | algum container do NAS unhealthy | `critical` |
| Kuma push `hd` | `nas` | `availability` | HD de backup desmontado | `critical` |
| Kuma push `nas-backup` | `nas` | `backup` | sem push em 26 h | `critical` |
| Kuma HTTP `ntfy` e `vps` | `nas`, `vps` | `availability` | monitor HTTP falha | `critical` |
| Kuma TLS | `nas`, `vps` | `certificate` | certificado com 14 dias ou menos | `warning` |
| Kuma SMART | `disco-<nome>` | `health` | SMART diferente de PASSED | `critical` |
| Kuma SMART sem leitura | `disco-<nome>` | `data_gap` | `smartctl` ou sudo falha | `warning` |
| Beszel status | `nas`, `desktop`, `vps` | `availability` | nó fora do ar por 5 min | `critical` |
| Beszel limite | `nas`, `desktop` | `resource` | disco 85%, CPU 90% por 10 min, RAM 90%, temperatura 80 °C | `warning` |
| `watch-nas` da VPS | `nas` | `availability` | heartbeat do nó ausente por 15 min | `critical` |
| Heartbeat do ntfy | `nas` | `data_gap` | sem heartbeat por 15 min | `warning` |
| API do Redemoinho | `api` | `availability` ou `data_gap` | API sem resposta ou fonte sem leitura | `critical` ou `warning` |

Os limiares são os mesmos já configurados no Kuma e no Beszel (`docs/services/uptime-kuma.md` e
`docs/services/beszel.md`). Quando a fonte informa a volta, o mesmo alerta resolve; não se cria um alerta
novo para a recuperação.

## Integração atual e próximo passo

O módulo `alert.py` valida o esquema, monta o `id`, deduplica, aplica silêncio e calcula frescor, com
testes próprios. Ele é biblioteca padrão e não abre rede nem terminal.

O que já está integrado:

- `store.py` persiste o esquema versão 1, com uma linha por `dedup_key`; uma ocorrência nova atualiza
  a linha em vez de duplicar, e uma leitura mais velha não regride o estado. O histórico do cartão
  antigo é migrado como ocorrência resolvida, sem perder o registro.
- `GET /api/alerts` devolve os campos do padrão (`schema`, `id`, `dedup_key`, `source`, `asset`,
  `kind`, `severity`, `title`, `message`, `since`, `observed_at`, `state`, `acknowledged_at`,
  `resolved_at`, `silenced_until`, `silence_reason`) e o `freshness` (`current`, `stale` ou
  `closed`), sem remover o cartão antigo (`level` e `at` continuam na resposta). O cliente antigo
  não quebra.
- Fonte muda não vira `resolved`: o `state` fica como está e o `freshness` passa a `stale`; quando
  não há leitura válida, ele é `unknown`. Só uma leitura de recuperação resolve.
- O adaptador do ntfy monta o registro com `source=ntfy`, `asset` a partir do monitor do título do
  Kuma (` Down` vira `critical`, ` Pending` e ` Maintenance` viram `warning`, ` Up` vira `info`) e
  `kind=availability`. Título repetido do mesmo monitor deduplica pelo `dedup_key`.
- A aba Alertas do app usa `severity` e `state` para a cor derivada (`critical=bad`,
  `warning=warn`, `info=accent`, `resolved=muted`), mostra título, mensagem, ativo, estado e desde
  quando, avisa quando a leitura está desatualizada e continua somente leitura.

O que falta:

- O adaptador de cada fonte separada (Kuma por monitor, Beszel, SMART, estado do NAS) e a resolução
  pela leitura de volta: hoje uma mensagem de volta do Kuma vira um alerta `info` novo, não fecha o
  anterior, porque o tópico único do ntfy não diz qual condição terminou.
- Reconhecimento (`acknowledged`) manual: o esquema e o store suportam, mas não há rota nem tela; o
  aparelho não reconhece alerta.
- Canais e notificação por severidade/silêncio: o vigia notifica todo `id` novo, sem usar
  `silenced_until` nem separar canal.
- Alerta `data_gap` automático quando uma fonte fica muda: hoje o frescor é exposto, mas ninguém
  publica o alerta de ausência.
- Estado do Redemoinho e do Beszel como alertas: só o ntfy alimenta o histórico agora.


## Validação

```sh
python3 -m pytest -q tests/apps/redemoinho/backend/test_alert.py
python3 -m pytest -q tests/apps/redemoinho/backend/test_store.py
python3 -m pytest -q apps/redemoinho/backend
```

O teste do esquema cobre identidade, ciclo, estados inválidos, linguagem, silêncio, frescor,
deduplicação, o adaptador do ntfy e a projeção de cor. O teste do store cobre dedup por
`dedup_key`, leitura velha que não regride, fonte muda que não resolve e a migração do histórico
antigo.
