# Dashboard isométrico da rede

Este documento define o desenho da tela de rede do aplicativo Redemoinho: o mapa em perspectiva
isométrica visto do noroeste, com um nó por ativo, arestas entre eles e um painel de detalhe ao
tocar. Ele complementa o mapa textual do `services/local-server/netmap` (a v1 descrita em
`docs/services/netmap.md`); a tela é a v2 e o mapa textual continua sendo a rota de leitura
estática. O protótipo que prova a projeção e o clique fica em `services/local-server/netmap/proto/` e não é
servido por nenhuma rota.

A fonte dos ativos, relações e evidência é o modelo declarativo de
[`docs/network/model.md`](model.md) (item 380): ele define `kind`, `role`, `layer`,
`transport`, `state` e `click`. Este documento não duplica esse modelo; ele define como o Redemoinho
consome o grafo e o converte em desenho. Onde o modelo usa um nome e a tela usa outro, a conversão
está explícita no contrato abaixo.

A tela fala **somente** com a API do Redemoinho, por mTLS, como qualquer outra aba (`sec-067`,
`sec-067`). Ela não chama Beszel, Kuma, ntfy, AdGuard, Caddy nem o portal direto, e não recebe
token nem endpoint de serviço. O Redemoinho não abre console, não faz VNC e não escreve no host
(`arch-167`).

## Projeção

A projeção escolhida é a **dimétrica 2:1**, a isométrica de jogo: um quadrado de chão de lado 1
vira um losango de largura `TW` e altura `TW/2`, então as duas arestas do chão sobem 26,57° na
tela (`atan(1/2)`). A isométrica verdadeira de 30° seria `TH = TW·tan(30°) ≈ 0,577·TW`; fica
descartada porque a 2:1 tem matriz racional, passos de meio tile e âncoras inteiras, o que reduz
serrilhado em Canvas e deixa o teste de posição exato. O estilo pedido é o de jogo, e 2:1 é o
padrão dele.

A câmera fica a noroeste, acima do plano, olhando para sudeste. O mundo tem três eixos:

| eixo | sentido | o que é |
|---|---|---|
| `+X` | leste | afasta da casa em direção à provedora |
| `+Y` | sul | separa faixas de pessoas e ramos laterais |
| `+Z` | cima | altura do ativo |

Na tela, com `+Y` para baixo do papel e a origem `(ox, oy)` no canto noroeste do desenho:

| eixo | Δ na tela | leitura |
|---|---|---|
| `+X` leste | `(+TW/2, −TH/2)` | direita e para cima |
| `+Y` sul | `(−TW/2, −TH/2)` | esquerda e para cima |
| `+Z` cima | `(0, −ZH)` | para cima |

Ou seja: o noroeste (a casa) fica **embaixo**, perto da câmera; o sudeste (a provedora) fica
**no alto**, longe. A rede se lê do canto inferior esquerdo (a casa) para o canto superior direito
(a provedora), e a provedora é o último nó, depois do modem.

### Matriz mundo → tela

Com `TH = TW/2` e `ZH = TH = TW/2`, a conversão afim é exatamente:

```
[sx]   [  TW/2   -TW/2     0    ox ]   [X]
[sy] = [ -TH/2   -TH/2   -ZH    oy ] · [Y]
                                        [Z]
                                        [1]
```

Expandindo:

```
sx = ox + (X - Y) · TW/2
sy = oy - (X + Y) · TH/2 - Z · ZH
```

`TW` é a largura do tile em dp; `ox, oy` é a origem escolhida para caber o desenho. A câmera é
fixa: não há rotação livre nem inclinação variável. O zoom é escala uniforme sobre `TW`, `TH` e
`ZH` (0,5× a 3×), e o arrasto move `ox, oy`; nada mais muda.

### Inversa no plano do chão

Para saber em que célula do chão um ponto caiu (útil para testar o clique no piso), com `Z = 0`:

```
A = 2·(sx - ox) / TW = X - Y
B = 2·(oy - sy) / TH = X + Y
X = (A + B) / 2
Y = (B - A) / 2
```

O clique em um nó **não** usa a inversa: usa a caixa projetada de cada nó (ver "Ordem de
desenho"). A inversa serve só para escolher a célula de destino de um arrasto ou de um novo
posicionamento manual.

## Origem, eixos e layout

O layout é determinístico e roda na API, não no app: a API manda `x, y, z` em células do mundo e o
app só projeta. O algoritmo:

1. A **provedora** é a raiz e fica no extremo sudeste, no alto da tela. O **modem** vem depois
   dela no sentido da casa, e o **roteador** depois do modem. A ordem é provedora → modem →
   roteador → ativos da casa.
2. A partir da provedora, a busca em largura dá a profundidade `d` de cada ativo. `X = −d` (a casa
   fica a oeste, embaixo); `Y` é a faixa.
3. Cada pessoa ou grupo de `people.yaml` ganha uma faixa estável de `Y`; a infraestrutura
   compartilhada fica na faixa central (`Y = 0`) e os visitantes numa faixa própria. Assim o mapa
   cobre todas as pessoas e todos os ativos, e cada dispositivo aparece na faixa do dono.
4. Irmãos na mesma profundidade se separam em `Y`, com no mínimo uma célula entre pegadas. A
   pegada de um NAS (2 células) conta no espaçamento.
5. Um `pos: {x, y, z}` declarado no modelo de ativos vence o layout automático; é a válvula de
   escape para um ativo que ficou feio ou escondido.
6. Desempate por `id`, para o mesmo modelo gerar sempre o mesmo desenho.

Densidade: uma célula é `TW` de largura. Em retrato, o confortável é até 7 células de largura por
5 de profundidade a 1×. Acima de 6 irmãos numa faixa, aumenta o espaçamento em `Y` e depois reduz o
zoom; acima de 60 nós, agrupa por faixa/sub-rede e mostra contagem, em vez de espremer. O detalhe
por nó continua acessível pela lista.

## Ordem de desenho e oclusão

O pintor desenha do longe para o perto. A chave de profundidade é `d = X + Y` (o centro da
pegada); quanto maior `d`, mais longe, e mais cedo entra. Camadas, de baixo para cima:

1. **Piso** (opcional): grade de referência bem apagada, só para orientar o olho, nunca por cima
   dos nós.
2. **Sombra**: a pegada do nó no chão, um losango escuro com opacidade baixa.
3. **Arestas**: todas as ligações, ordenadas do longe para o perto. Aresta é cabo no chão
   (`Z ≈ 0,02`), desenhada como caminho em L no mundo (primeiro `X`, depois `Y`), não como reta
   diagonal, para não atravessar o meio dos nós. Aresta que precisa cruzar uma célula ocupada passa
   por baixo e o nó a oculta; é o comportamento fisicamente plausível. A produção pode intercalar
   segmentos de aresta na mesma ordenação dos nós; o protótipo mantém todas as arestas atrás de
   todos os nós e isso basta para uma rede esparsa.
4. **Corpo dos nós**, do longe para o perto. Para a mesma célula, `Z` menor desenha antes (o de
   cima cobre o de baixo). Um nó mais perto cobre a base do que está atrás; a parte alta do que
   está atrás continua visível acima, que é o correto.
5. **Rótulos e selos de estado**: sempre em último, sempre na ordem do longe para o perto, em
   espaço de tela (não girados). Rótulo que colide com um já desenhado é escondido por prioridade:
   selecionado > vermelho > amarelo > desconhecido > verde > cinza. O rótulo tem halo escuro para
   ler sobre qualquer face. O nó selecionado é redesenhado por último na sua camada.

O `z-order` do SVG/Canvas é o mesmo da lista: primeiro o grupo de arestas, depois os corpos, depois
os rótulos. O teste do protótipo confere essa ordem.

## Como cada ativo aparece

Tudo é caixa isométrica com três faces visíveis (topo, face oeste, face norte), sem imagem, sem
textura e sem gradiente. O corpo é chapado; o topo recebe a cor de estado; a face
norte recebe o glifo do estado; o rótulo e o selo são billboards de tela, retos.

A tabela abaixo é o enum fechado de `shape`; a coluna do meio diz de que `role` do modelo cada
família nasce. A derivação é da API, em uma função só: `server` vira `nas` quando a entidade é da
LAN e `vps` quando a camada é WAN ou overlay; `mobile` desenha como `phone`; os dois Decos são
`router`; `network` não vira caixa e é desenhado como rótulo de piso.

| `shape` | nasce de (`role`) | pegada (X×Y) | altura (Z) | silhueta e glifo |
|---|---|---|---|---|
| `provider` | provedora | 1,4×1,4 (placa) | 2,0 (mastro) | placa flutuante num mastro; nó terminal, sem métricas; rótulo "PROVEDORA" |
| `modem` | modem | 1,6×0,9 | 0,6 | caixa baixa e larga, uma antena fina; glifo de conector |
| `router` | roteador (Deco) | 0,9×0,9 | 0,7 | caixa com duas antenas finas |
| `switch` | switch | 1,0×0,6 | 0,4 | caixa baixa; linhas de portas na face norte |
| `nas` | server da LAN | 1,4×0,9 | 1,1 | caixa larga; quatro slots na face norte |
| `desktop` | workstation | 0,8×0,8 | 1,1 | torre com uma face de tela pequena |
| `vps` | server da WAN/overlay | 0,8×0,8 | 1,4 | rack alto, três linhas de U |
| `kvm` | kvm | 1,0×0,8 | 0,8 | caixa com face de tela e uma aba de teclado |
| `phone` | mobile | 0,45×0,8 | 0,15 | laje fina deitada, face de tela |
| `tv` | tv | 1,3×0,7 | 0,6 | painel deitado sobre um pé |
| `printer` | printer | 1,0×0,8 | 0,7 | caixa com uma bandeja |
| `ups` | ups | 0,9×0,9 | 1,0 | caixa alta com a face de bateria |
| `generic` | papel não mapeado | 0,8×0,8 | 0,7 | caixa neutra; usada quando `role` é desconhecido |

Cada família tem uma silhueta distinta o bastante para ser reconhecido sem cor. O estado nunca muda
a silhueta, só a cor, o glifo e o traço da borda.

## Contrato de dados

Um único `GET /api/netmap` (mTLS de aparelho) devolve o grafo inteiro, e
`GET /api/netmap/history?node=<id>&limit=N` devolve o histórico de um nó quando existir. O corpo é
versionado; campo que o servidor não sabe vem `null` e a tela mostra "desconhecido", nunca zero
nem verde.

```json
{
  "version": 1,
  "generated_at": "2026-01-01T00:00:00Z",
  "nodes": [
    {
      "id": "nas",
      "kind": "asset",
      "role": "server",
      "shape": "nas",
      "label": "NAS",
      "state": "ok",
      "condition": "up",
      "since": "2026-01-01T00:00:00Z",
      "reason": "no ar e recente",
      "expected": "up",
      "source": "measured",
      "vendor": null,
      "address": null,
      "position": {"x": -2, "y": 0, "z": 0},
      "reading": {"at": "2026-01-01T00:00:00Z", "age_s": 40, "latency_ms": 1.2, "loss_pct": 0.0},
      "metrics": {"cpu_pct": 12.0, "mem_pct": 40.0, "disk_pct": 61.0, "uptime_s": 123456},
      "services": {"up": 4, "expected": 4},
      "click": {"summary": "Servidor da casa", "docs": ["docs/services/backup.md"],
                "icon": "nas", "threats": [], "url_template": null},
      "capabilities": ["open_portal", "show_alerts"]
    }
  ],
  "edges": [
    {
      "id": "router-modem",
      "from": "router",
      "to": "modem",
      "layer": "wan",
      "transport": "ethernet",
      "protocol": "icmp",
      "auth": "none",
      "direction": "bidirectional",
      "state": "ok",
      "condition": "up",
      "since": "2026-01-01T00:00:00Z",
      "label": "WAN"
    }
  ]
}
```

`label` é o rótulo curto de tela (o `name` do modelo, encurtado quando necessário); `role` é o
papel do modelo e `kind` diz se o nó é ativo, serviço, rede ou externo. `shape` é a família de
desenho, derivada de `role` pela API (ver "Como cada ativo aparece"); o app não converte papel em
silhueta. `state` é o enum de apresentação desta tela; `condition` é o valor bruto do modelo
(`up`, `down`, `unknown`, `stale`), para o detalhe poder mostrar a origem sem o app reinterpretar a
medição.

### Nó: de onde vem cada campo

| campo | origem | quando é desconhecido |
|---|---|---|
| `id` | modelo de ativos, `id` estável em inglês | o nó não entra no grafo; a API não inventa id |
| `kind`, `role` | modelo de ativos (`docs/network/model.md`) | `role` ausente vira caixa `generic`, com motivo |
| `shape` | API, derivada de `role`, `layer` e `kind` (tabela abaixo) | `role` não mapeado vira `generic` |
| `label` | `name` do modelo, encurtado para a tela; fallback `id` | fica o `id` |
| `expected` | declaração do dono (`up`, `off`, `maintenance`) no campo `expected` do modelo | ausência é erro do modelo; a API não assume `up` |
| `condition` | `state.value` do modelo (`up`, `down`, `unknown`, `stale`) | `unknown` |
| `state` | máquina de apresentação da API (ver "Regra de cor") | `unknown` |
| `since` | histórico de transições da API | `null` se ainda não há histórico |
| `reason` | texto curto gerado pela API junto do estado | `null` |
| `vendor` | fabricante, quando o modelo ou a instância declaram; não é o fornecedor de internet | `null` → "desconhecido" |
| `address` | `addresses` do modelo resolvidas pela instância; só se a API decidir expor | `null` → "não exposto" |
| `position` | layout da API; `pos` manual proposto no modelo vence | o nó não é posicionado e sai do desenho, com aviso |
| `reading` | sondas da API (ICMP/TCP), Beszel e Kuma, com `last_seen` | campo `null` é desconhecido, não zero |
| `metrics` | Beszel (CPU, RAM, disco, uptime) | `null` sem agente |
| `services` | Kuma e Beszel agregados | `null` sem monitoração |
| `source` | `declared`, `measured`, `inferred` ou `none`, como no modelo | `none` |
| `click` | bloco `click` do modelo: resumo, docs, ícone, ameaças e modelo de URL | campos ausentes somem do detalhe |
| `capabilities` | a API declara o que aquele nó permite | lista vazia |

### Aresta

| campo | origem | observação |
|---|---|---|
| `id` | modelo de ativos | estável, derivado de `from`/`to`/`transport` |
| `from`, `to` | modelo de ativos | ids existentes; aresta com id órfão é descartada e logada |
| `layer` | modelo (`physical`, `wan`, `lan`, `overlay`, `service`, `identity`) | `wan` é provedora–modem; `overlay` é tailnet |
| `transport` | modelo (`ethernet`, `wifi`, `usb`, `power`, `hdmi`, `tunnel`, `loopback`, `internal`, `unknown`) | define o traço: cabo cheio, Wi-Fi tracejado, túnel pontilhado |
| `protocol`, `auth`, `direction` | modelo | só aparecem no detalhe; não mudam a cor |
| `state` | máquina de apresentação da API, a partir dos dois nós | nunca escolhida à mão |
| `condition` | `state.value` do modelo | `up`, `down`, `unknown` ou `stale` |
| `since` | histórico da API | `null` sem histórico |
| `label` | modelo | opcional ("WAN", "2.4 GHz", "tailnet") |

### O que a API agrega e o que ainda não existe

Hoje a API tem `GET /api/status` (NAS + serviços), `GET /api/alerts` e `GET /api/netmap` (o grafo
desta tela). O `netmap.json` que alimenta o mapa é gerado no deploy a partir do modelo declarativo
(`services/local-server/netmap/build.py --model <modelo> --api-out <netmap.json>`); a API deriva `shape`,
posição e estado, e junta a leitura viva. O histórico de transições ainda não existe em SQLite:
enquanto ele não existir, `since` começa `null` e só registra a mudança vista enquanto o processo
está de pé. Beszel e o histórico do ntfy (Kuma) são as fontes vivas ligadas; AdGuard e Headscale
ainda não têm leitura e ficam `unknown`.

## Painel de detalhe do clique

Tocar um nó abre um painel (folha inferior em retrato, coluna lateral em paisagem) com:

1. **Identidade**: rótulo, papel, família de desenho e fornecedor; `vendor` desconhecido aparece
   como "desconhecido".
2. **Estado**: selo com a cor e o glifo, `since` ("neste estado desde …"), e o `reason` em uma
   linha. O motivo é o que separa "não sei" de "está ruim": "sem leitura há 18 min" não é a mesma
   coisa que "sem resposta há 20 s".
3. **Leitura**: idade da última leitura, latência, perda e a origem (`declared`, `measured`,
   `inferred`, `none`), com a sonda que mediu (Beszel, Kuma, ICMP) no detalhe da evidência. Cada
   métrica mostra a própria idade; uma métrica velha não pinta o nó de verde.
4. **Serviços**: `up` de `expected`, com os nomes quando a API os manda.
5. **Ligações**: vizinhos e o estado de cada aresta; tocar um vizinho centraliza o mapa nele.
6. **Histórico**: últimas transições de estado (quando a API persistir).
7. **Ações permitidas**: só o que a API declara em `capabilities`. Hoje: `open_portal` (abre o
   portal da casa na WebView presa ao host, como já existe), `show_alerts` (filtra os alertas
   daquele nó), `recenter` (só tela). Nada de reiniciar, religar ou rodar comando no host
   (`arch-167`); uma ação futura que escreva na máquina exige decisão de segurança registrada e
   rota própria, e não entra por este painel.

Campo ausente nunca é preenchido por dedução silenciosa: aparece "desconhecido" e, se houver
inferência, o selo leva a marca `≈` e o `source` diz `inferred`.

## Regra de cor por estado

A cor é derivada do estado; o renderizador só traduz o enum para o token da marca. Nenhum limiar,
média ou escolha de cor mora no app: a API calcula `state` e `reason`, e o app mapeia
`state → token`. A paleta vem do `brand/tokens.json` (já gerada no `Luna.java`), e os tokens de
estado são `ok`, `warn` e `bad`; estados sem leitura usam `muted`/`line`.

### Do `condition` do modelo ao `state` da tela

O modelo 380 entrega `state.value` em quatro valores; a tela usa seis, porque separa "não sei" de
"desligado de propósito" e "manutenção". A conversão é uma função pura da API, com o `expected` e a
idade da leitura:

| `condition` (modelo) | leitura | `state` (tela) |
|---|---|---|
| `up` | recente e sem limiar violado | `ok` |
| `up` | limiar violado, serviço parcial ou leitura entre `FRESH_S` e `STALE_HARD_S` | `warn` |
| `down` | `last_seen ≤ FRESH_S` | `bad` |
| `down` | `last_seen` mais velho que `FRESH_S`, ainda dentro do TTL | `warn`, "última leitura fora há …" |
| `stale` | `age_s ≤ STALE_HARD_S` | `warn` |
| `stale` | `age_s > STALE_HARD_S` | `unknown` |
| `unknown` | qualquer | `unknown` |
| qualquer, com `expected: off` | ativo fora | `off` |
| qualquer, com `expected: off` | ativo no ar | `warn`, "ligado fora do previsto" |
| qualquer, com `expected: maintenance` | qualquer | `maintenance` |

O `condition` bruto continua no nó e aparece no detalhe; a tela nunca transforma `unknown` em `up`,
e `stale` não é `down`, é leitura vencida.

### Estados

| estado | significado | cor | glifo | borda |
|---|---|---|---|---|
| `ok` | funciona e a leitura é recente | `theme.dark.ok` `#7fbf7f` | confirmação | sólida |
| `warn` | degradado ou atenção | `theme.dark.warn` `#d9b26a` | `!` | sólida |
| `bad` | parado ou falha | `theme.dark.bad` `#d98080` | `×` | sólida, mais grossa |
| `unknown` | não sei (sem leitura) | `theme.dark.muted` `#94aebf` | `?` | tracejada, vazado |
| `off` | desligado de propósito | `theme.dark.muted` / `surface` | `–` | fina, vazado |
| `maintenance` | janela de manutenção declarada | `theme.dark.muted` / `surface` | `M` | pontilhada, vazado |

Contraste sobre o fundo `#08161f` (WCAG AA exige 4,5:1 para texto normal): `ok` 8,44:1, `warn`
9,19:1, `bad` 6,42:1, `muted` 7,92:1; sobre a superfície `#102a3a`: 6,83:1, 7,44:1, 5,20:1,
6,41:1. Todos passam.

### Máquina de estado (precedência)

O estado é calculado nesta ordem; o primeiro que casa vence. Os limiares são padrão e ficam na
configuração da API, não no código do app:

| constante | padrão | papel |
|---|---|---|
| `FRESH_S` | 120 s (2× o poll de 60 s) | leitura recente |
| `STALE_WARN_S` | 300 s | leitura velha vira atenção |
| `STALE_HARD_S` | 900 s | leitura velha demais vira "não sei" |
| `LATENCY_WARN_MS` | 150 ms | latência de atenção |
| `LOSS_WARN_PCT` | 1 % | perda de atenção |
| `LOSS_BAD_PCT` | 50 % | perda grave |

1. `expected == maintenance` → `maintenance`, motivo "janela de manutenção declarada".
2. `expected == off` → `off` se a leitura não contradiz; `warn` se a leitura mostra o ativo no ar
   ("ligado fora do previsto"); `off` com "sem leitura" quando não há sonda. Desligar de propósito
   nunca vira vermelho.
3. Sem leitura nenhuma (`age_s == null`) ou `age_s > STALE_HARD_S` → `unknown`, motivo "sem
   leitura há …". É o "não sei", e ele vence um "estava ruim" antigo.
4. Alerta crítico → `bad`.
5. Inalcançável com leitura recente (`age_s ≤ FRESH_S`) → `bad`; inalcançável com leitura entre
   `FRESH_S` e `STALE_HARD_S` → `warn`, motivo "última leitura fora há …".
6. Serviços: nenhum de `expected` no ar → `bad`; parte fora → `warn` ("2 de 4 serviços fora").
7. Perda ≥ `LOSS_BAD_PCT` → `bad`; entre `LOSS_WARN_PCT` e `LOSS_BAD_PCT` → `warn`.
8. Sem limiar violado, mas `age_s > STALE_WARN_S` → `warn` ("sem leitura há …", mesmo que a última
   leitura fosse boa).
9. Alerta de aviso → `warn`; ele fica depois de descartar falha, para um alerta de aviso não
   esconder um nó inalcançável.
10. Latência > `LATENCY_WARN_MS` → `warn`.
11. Nada acima → `ok`, motivo "no ar e recente".

### Aresta

O estado da aresta é derivado dos dois nós, na ordem `bad > warn > unknown > off > ok`: se um lado
é `bad`, a aresta é `bad`; senão, se um lado é `warn`, é `warn`; senão, se um lado é `unknown`, é
`unknown`; senão, se um lado é `off` ou `maintenance`, é `off` (ligação inativa declarada, não
falha); senão é `ok`.

### Casos de borda

- **Nó sem agente (Huawei, Deco)**: sem Beszel e sem Kuma, a fonte é sonda ICMP da API ou nada. Sem
  sonda, `unknown` para sempre, com motivo "sem agente e sem sonda"; nunca verde por suposição. Se
  a API inferir do cliente que usa o AP, o estado pode ser `ok`/`warn`, mas com `source: inferred`
  e o selo `≈`; a tela não finge medição.
- **Nó desligado de propósito**: `expected: off` no modelo; o estado é `off` (cinza), não `bad`.
  Se ele aparecer no ar, vira `warn` ("ligado fora do previsto"), porque a declaração foi violada.
- **Manutenção**: `expected: maintenance` declarado; o estado é `maintenance` mesmo com o ativo
  fora, enquanto a declaração valer. Terminada a manutenção, o `expected` volta a `up` e o estado
  segue a regra normal.
- **"Não sei" contra "está ruim"**: `unknown` é falta de leitura (cinza tracejado, glifo `?`);
  `bad` é leitura recente dizendo que falhou (vermelho, glifo `×`). O `reason` e o `since` sempre
  acompanham, e o Redemoinho mostra a última leitura conhecida com a idade dela.
- **Serviço parcial**: o nó fica `warn` mesmo com ping bom; o detalhe lista qual serviço caiu.
- **Provedora**: é declarada, não monitorada como máquina; o estado dela é o da aresta WAN e das
  medições de internet. Sem medição, `unknown`; o rótulo diz "provedora".

## Acessibilidade

- **Daltonismo**: a cor nunca é o único sinal. Cada estado tem glifo (`✓`, `!`, `×`, `?`, `–`,
  `M`), estilo de borda (sólida, tracejada, pontilhada) e o texto do estado no painel. O corpo do
  nó pode ser lido só pela silhueta e pelo glifo; verde/amarelo/vermelho são reforço.
- **Contraste**: os tokens de estado passam AA sobre o fundo e sobre a superfície (números acima).
  Texto sobre a face colorida do topo usa `onAccent` (`#061b31`) quando o estado é `ok`/`warn`, e
  `navy-deep` sobre `bad`.
- **Toque**: alvo mínimo de 48 dp por nó, mesmo que o desenho seja menor; o selo e o rótulo fazem
  parte do alvo. Em zoom alto, o alvo acompanha o corpo desenhado.
- **Leitor de tela**: o Canvas implementa `AccessibilityNodeProvider` (sem AndroidX) com um nó
  virtual por ativo, `contentDescription` "NAS, no ar, desde as 10h12" e a ação de clique abrindo o
  detalhe. O mapa também tem uma lista irmã, oculta visualmente, com os mesmos nós, para leitura
  linear.
- **Movimento**: sem animação por padrão; transição de estado não pisca. A pessoa que quiser
  animação liga nas opções do sistema, e o app respeita "remover animações".
- **Tema**: só escuro (`arch-122`); o mapa não inventa claro.

## Tela pequena e retrato

- **Ajuste inicial**: o mapa é mais largo que alto; o zoom inicial é o que cabe na largura, com o
  nó da casa (noroeste) centralizado. Pinça de 0,5× a 3× e arrasto; toque duplo volta ao ajuste.
  Não há rotação de câmera, então o desenho nunca "vira de cabeça para baixo".
- **Retrato**: o mapa ocupa a parte de cima (cerca de 55%) e o detalhe abre como folha inferior;
  arrastar a folha para baixo ou o botão voltar fecha. Em paisagem, o detalhe é coluna lateral.
- **Compacto** (largura < 360 dp): rótulo vira etiqueta de 3 letras, métricas somem, selo de 20 dp,
  e o toque abre o detalhe. O mapa continua legível pelo glifo.
- **Fallback de lista**: abaixo de 300 dp de largura ou acima de 60 nós, a tela oferece a lista
  (o mapa textual da v1) como modo padrão, com um botão para o isométrico. É melhor uma lista
  legível do que um losango espremido.
- **Densidade**: o zoom reduz, mas o alvo de toque não; se dois nós ficam a menos de 48 dp na tela,
  eles se agrupam num "cluster" com contagem e o toque abre a lista do grupo.

## Renderização no APK

O app é Java puro, sem Gradle e sem AndroidX, com build em `apps/redemoinho/build.py` e testes de
`javac`/`java` sem emulador (`tests/apps/redemoinho/java/*Probe.java`). Três caminhos foram comparados:

| critério | Canvas nativo (View) | WebView + SVG/HTML local | imagem gerada no servidor |
|---|---|---|---|
| código novo | ~700–900 linhas Java (geometria, desenho, toque, gesto) + ~150 de teste | ~200–300 linhas HTML/CSS/JS + ~80 Java de WebView/bridge | ~150 linhas de render no servidor + cache; cliente ainda precisa de Bitmap/WebView |
| dependência nova | nenhuma | WebView (já existe para o portal) e, se interativo, bridge JS | servidor novo; nenhuma no app |
| superfície | só o View | uma segunda superfície de navegador | uma rota nova de imagem |
| regra do repo | alinhado: as abas de dados são nativas e a WebView fica no portal (`sec-067`, `arch-167`) | abre uma segunda superfície de navegador para dado, além do portal, e precisa de bridge/JS | neutro no app, mas cria rota e cache no servidor |
| teste headless | geometria, ordem, cor e toque em Java puro | precisa de navegador ou emulador para o clique real | precisa do servidor; pixel não é testável sem imagem |
| zoom e texto | controle total, nítido | nítido, mas o layout do detalhe em HTML pesa | perde nitidez; texto vira bitmap |
| clique | caixa projetada, determinística | link/JS bridge | precisa de mapa de coordenadas à parte |
| quando a rede cai | só depende da API (mesma situação do resto do app) | idem | a imagem falha junto com a rede |

**Recomendação: Canvas nativo Java.** É o único caminho que mantém o app sem uma segunda
superfície de navegador, funciona com a rede parcialmente caída (só precisa da API), dá controle
determinístico do toque e permite testar a projeção, a ordem, a cor e o acerto do clique em Java
puro, sem emulador. O protótipo SVG não é o produto: ele é o oráculo da projeção, com os mesmos
números que o Java deve reproduzir.

Donos únicos:

- **Geometria e toque**: uma classe Java (`NetmapGeometry`) é a única que projeta e faz
  hit-testing; nenhum outro trecho recalcula posição.
- **Estado**: a API é a única que calcula `state` e `reason`; o app não tem limiar.
- **Cor**: o `brand/tokens.json` é a única fonte; o app lê o `Luna.java` gerado e só mapeia
  `state → token`.
- **Layout**: a API é a única que posiciona em células; o app não decide `x, y, z`.

Custo e limites do Canvas: ~700–900 linhas e mais teste que WebView, mas sem dependência nova e sem
revisão de superfície. Não dá para: obter árvore de acessibilidade automática (implementar o
provider), ter tipografia rica (layout e elipse manuais), girar a câmera (fixa de propósito),
desenhar centenas de nós a 60 fps (agrupar acima de 60) e provar antialiasing/tipografia no teste
headless (a pessoa valida no aparelho, por exceção).

## Protótipo isolado

`services/local-server/netmap/proto/` gera um HTML com SVG inline e painéis de detalhe, sem JavaScript e sem
rota. Ele prova, em teste headless:

- a projeção exata (matriz e inversa no chão) e o arredondamento determinístico;
- a ordem de desenho (arestas antes dos nós, longe antes do perto);
- a cor de cada estado vinda do token e o corpo vazado para `unknown`/`off`;
- a silhueta de cada família de desenho (`shape`) e o fallback `generic`;
- o clique: cada nó é um link para o painel de detalhe e o hit-test devolve o id certo;
- o painel mostra "desconhecido" para campo ausente.

O protótipo é uma fixture; não lê a rede, não escreve fora de `proto/out/` e não é servido pelo
container do netmap. O README curto ao lado diz como rodar.

## O que ainda é desconhecido

- O modelo de ativos é o item 380 e está em [`docs/network/model.md`](model.md); ids, `kind`,
  `role`, relações e evidência saem dele. O `role` ainda é provisório até o item 355, então o
  desenho usa a caixa `generic` para papel não mapeado e não depende do nome.
- `expected` já está no modelo; o motivo do desligamento e a janela de manutenção ainda não têm
  campo, e sem eles o detalhe não explica o porquê de um `off` ou `maintenance`.
- `pos` manual (posição declarada que vence o layout) também não está no modelo; é proposta deste
  documento.
- Huawei e Deco não têm agente: a fonte de estado deles (ICMP, SNMP ou inferência) não está
  decidida, e até lá aparecem como `unknown` honesto, com o `expected` do modelo preservado.
- A identidade visual da provedora (nome, marca, se é uma placa ou um rótulo) é decisão da pessoa.
- Os limiares de latência e perda são padrão; a pessoa ajusta na configuração da API.
- O histórico persistente de transições e o zoom/pinça ainda não entraram; o app usa o ajuste que
  cabe na tela e o detalhe abaixo do mapa.
