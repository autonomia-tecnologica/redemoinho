# text-review: API central de revisão

Plano com as decisões do dono já tomadas (ver Estado das decisões). Ainda não implementado: cada fatia entra pelo backlog.

O pedido: uma API única de ortografia e gramática, com a mesma interface do LanguageTool
(`/v2/check`), rápida, em que ficam todas as regras (dicionário pessoal, palavras ignoradas, regras
desligadas, regras próprias). Micro, nvim, VS Code e Lauda usam a mesma URL e nenhum
app mantém lista de palavras.

## Estado atual

| peça | onde | o que faz com regras |
|---|---|---|
| LanguageTool 6.8 | NAS, `services/nas/languagetool/compose.yaml` (`erikvl87/languagetool:6.8`), `127.0.0.1:8081`, `Java_Xmx` 1g, `pipelinePrewarming` | nenhuma regra própria; sem ngrams, sem `cacheSize`, sem `disabledRuleIds` |
| borda | Caddy do NAS, `languagetool.<dominio>`, `exposure: admin`, `login: none` (gate de IP admin, só tailnet) | nenhuma |
| `review.py` (micro) | `instance/tools/text-review/` | lê o YAML pessoal e `nvim/ltex/`; filtra o dicionário e manda `disabledRules` |
| plugin `escrita` (micro) | `dotfiles/home/.config/micro/plug/writing/` | manda o buffer inteiro ao `review.py --check` a cada pausa de 1 s |
| ltex-ls-plus (nvim) | `dotfiles/home/.config/nvim/init.lua` + `ltex/*.txt` | dicionário, regras desligadas e falsos positivos filtrados **no cliente** |
| VS Code | `dotfiles/env/manifest.yaml` | lista própria da extensão |
| Lauda | `extras/lauda` | dicionário VERO embarcado e "Ignorar" por arquivo (hash nas preferências) |

Cada cliente tem a própria lista: é a causa do problema. O ltex-ls-plus, mesmo apontando para o
servidor, aplica dicionário e regras desligadas localmente (filtra as respostas), então a lista não
sai do nvim só trocando a URL.

Achado de privacidade (tratado): a lista `hiddenFalsePositives` guardava frases inteiras de textos do
dono e agora mora só na instância (`instance/dotfiles/home/.config/nvim/ltex/`); o histórico antigo é
tratado pela reescrita da publicação. Pelo desenho anterior,
cada palavra que o nvim aceitar no dicionário também iria para o público.

## O que o LanguageTool aberto oferece

Parâmetros do `POST /v2/check` (todos funcionam no servidor próprio):

| parâmetro | efeito | serve para a regra central? |
|---|---|---|
| `text` ou `data` | texto puro, ou JSON com texto e marcação (`markup`, `interpretAs`) | `data` deixa código, URL e itálico de fora sem o servidor entender Markdown |
| `language`, `motherTongue` | `pt-BR`; língua mãe liga falsos amigos | não |
| `disabledRules`, `enabledRules`, `disabledCategories`, `enabledCategories`, `enabledOnly` | liga e desliga por requisição | sim, mas cada cliente teria de mandar a lista |
| `level` | `default` ou `picky` | não |
| `preferredVariants` | só com `language=auto` | não |
| `username`, `apiKey`, `dicts` | conta e dicionários pessoais | só na edição paga (abaixo) |
| `inputLogging=no` | proíbe gravar o texto no log em caso de erro | sim: todo cliente deveria mandar |

Configuração do servidor (`--config`, ou variável `langtool_<chave>` nesta imagem):

- `disabledRuleIds`: regras desligadas para todas as requisições. Resolve "regra desligada" central,
  sem código, mas vale para todos e exige reiniciar o container.
- `cacheSize` e `cacheTTLSeconds`: cache de resultado por frase (desligado por padrão; TTL 300 s).
  Texto repetido volta sem reprocessar: é o maior ganho de latência disponível hoje.
- `pipelineCaching`, `pipelinePrewarming`, `maxPipelinePoolSize`: reuso do pipeline (o prewarming já
  está ligado).
- `rulesFile`: arquivo de configuração de regras no formato do LanguageTool de mesa (liga e desliga
  regras por língua). O formato não está documentado no servidor; não conferi em pt-BR.
- `languageModel`: pasta de ngrams. **Não existe ngram para português**: a página oficial só publica
  `de`, `en`, `es`, `fr` e `nl`. Para pt-BR não há ganho.
- `fasttextModel`/`fasttextBinary`: detecção de língua para `language=auto`. A imagem baixa o
  `lid.176.bin` sozinha e sai com erro se a variável for definida. Com `pt-BR` fixo, não muda nada.
- `dbDriver`, `dbUrl` e afins: banco (MySQL) que o código aberto usa para login e dicionário de
  usuário. É interno, sem documentação para servidor próprio; não confirmei que funciona sem a
  edição paga.

Arquivos de palavra e de regra (lidos na partida; mudar exige reiniciar):

- `org/languagetool/resource/pt/spelling.txt` (aceitas), `ignore.txt` (ignoradas pelo corretor) e
  `prohibit.txt` (proibidas), dentro de `/LanguageTool` na imagem.
- `pt/hunspell/spelling_custom.txt`, `pt/hunspell/prohibit_custom.txt` e `spelling_global.txt`: o
  núcleo procura esses arquivos "custom" para todas as línguas; o corretor do português não troca
  essa lista. Pelo código, montar um `spelling_custom.txt` aceita palavras sem editar o arquivo da
  versão; não testei no 6.8 em pt-BR.
- `org/languagetool/rules/pt/grammar_custom.xml`: carregado se existir. Regra própria em XML, com
  padrão de token ou expressão regular, no mesmo formato do `grammar.xml`.
- A imagem `erikvl87` documenta só o caminho de imagem derivada (`Dockerfile` que acrescenta ao
  `spelling.txt`); montar arquivo por cima não está documentado.

Só na edição paga ou hospedada (pela documentação da API oficial): `/v2/words`, `/v2/words/add` e
`/v2/words/delete` com `username` e `apiKey` (dicionário pessoal de até 500 palavras, `dicts`
nomeados), regras de IA ("remote rules"), regras marcadas como premium, guias de estilo e de equipe.
O servidor próprio responde `/v2/check` e `/v2/languages`; não confirmei se ele responde `/v2/words`
sem banco configurado.

## Opções

**(a) Só configuração nativa.** `disabledRuleIds`, `cacheSize`, `spelling_custom.txt` e
`grammar_custom.xml` montados no container. Sem código novo. Contra: palavra nova só entra com
reinício do LanguageTool (dezenas de segundos sem serviço), sem "adicionar palavra" a partir do app,
sem falso positivo por frase, sem regra por usuário ou contexto, e regra própria só em XML.

**(b) Proxy compatível mínimo, Python só com stdlib.** Um processo pequeno na frente do
LanguageTool, no mesmo NAS, que fala a mesma API. Detalhe abaixo. É a recomendação.

**(c) Alternativas.** Nenhuma substitui o LanguageTool na gramática em pt-BR:

| ferramenta | licença, mantenedor | pt-BR | conclusão |
|---|---|---|---|
| Harper | Apache-2.0, Automattic, ativo | não (pedido de pt-BR aberto) | rápido, mas só inglês |
| nlprule | MIT/Apache-2.0, mantenedor individual, parado desde 2023 | não (en, de, es) | descartado |
| Hunspell/Enchant + VERO | LGPL/MPL; VERO do LibreOffice | só ortografia | camada rápida de ortografia, sem gramática; o Lauda já embarca o VERO |
| CoGrOO | LGPL, projeto acadêmico | sim | sem atividade recente conhecida e bem menos regras; não conferi o estado atual |
| ltex-ls-plus | MPL-2.0, comunidade | via LanguageTool | cliente do LanguageTool, não alternativa |
| Vale | MIT | estilo, sem gramática | regra de estilo própria; não cobre gramática |
| modelo de linguagem local | variável | sim | lento e não determinístico; não é "recebe e devolve" |

## Desenho recomendado: proxy compatível

```
micro/review.py ─┐
nvim (ltex)  ────┤  https://languagetool.<dominio>   (mesma URL de hoje)
VS Code      ────┼──> Caddy do NAS (tailnet, gate admin)
Lauda        ────┘        │
                          ▼
                     proxy 127.0.0.1:8082 ──> LanguageTool 127.0.0.1:8081
                          │
                     regras: base pública (repo) + pessoal (instância, só leitura)
                             + palavras adicionadas pela API (dado no NAS)
```

A URL não muda: o Caddy passa a apontar o `languagetool.<dominio>` para o proxy. Cliente que já
fala LanguageTool continua igual.

O que o proxy faz em `POST /v2/check`:

1. Junta as regras desligadas centrais às que o cliente mandou e repassa ao LanguageTool, sempre
   com `inputLogging=no`.
2. Remove da resposta o erro de ortografia (regra `MORFOLOGIK_RULE_PT_BR` e afins, ou
   `issueType: misspelling`) cujo trecho está no dicionário: base pública, pessoal e, quando vier
   `dicts`, os dicionários nomeados (por contexto: técnico, livro, Lauda). O usuário vem de
   `username`, que o padrão do LanguageTool já tem.
3. Remove o falso positivo por frase (`{"rule", "sentence"}`, o formato do ltex).
4. Acrescenta as regras próprias (os `avisos` de hoje, por expressão regular) como `matches` no
   formato do LanguageTool, com id `REDEMOINHO_*` e categoria própria. O desvio é em unidades
   UTF-16, como o LanguageTool; com `data`, conta a marcação.
5. Ordena e devolve o JSON com as mesmas chaves do LanguageTool.

Outros caminhos: `GET /v2/languages` repassa; `/v2/words`, `/v2/words/add` e `/v2/words/delete` no
formato da API oficial gravam no dicionário do usuário (fatia própria, com token); `/healthz`.
`GET /v2/check` com `text` na URL é recusado, porque o texto iria para o log de acesso do Caddy.

Regras de fonte:

| dado | onde | quem escreve | vai ao repo público? |
|---|---|---|---|
| código do proxy e testes | `services/nas/languagetool/proxy/` (segundo container do mesmo stack) | a sessão | sim |
| base pública: regras desligadas genéricas, termos técnicos estrangeiros comuns | `services/nas/languagetool/rules.yaml` | a sessão, com revisão | sim |
| regras pessoais: dicionário curado, falsos positivos, `avisos`, dicionários por contexto | `instance/`, levado ao NAS pelo deploy, montado só leitura | a pessoa e a sessão (a instância é escrita pela sessão) | não |
| palavras adicionadas pelos apps (`/v2/words/add`) | pasta de dado do stack no NAS (`0600`, usuário `admin`), no backup | o proxy | não |

O proxy relê os arquivos quando o `mtime` muda (um `stat` por requisição): palavra nova vale
na hora, sem reiniciar nada.

As `expansoes` (gíria e acento ao digitar) são comportamento de digitação do micro, não correção:
ficam fora do núcleo. Se o dono quiser uma fonte só, o proxy pode devolvê-las como `matches` com
sugestão (`REDEMOINHO_EXPANSION`), e o `review.py` aplica por id; é fatia opcional.

O "Ignorar" do Lauda por arquivo (hash do trecho) é contexto do documento, não lista de palavras:
fica no app. O "Ignorar" de palavra passa a chamar `/v2/words/add`.

### Custo

Estimativa, não medida no NAS: o proxy em Python com `ThreadingHTTPServer` ocupa uns 20 a 30 MB e
acrescenta poucos milissegundos (ler o formulário, repassar pelo loopback e filtrar o JSON). O tempo
continua dominado pelo LanguageTool (dezenas a centenas de ms por parágrafo, segundos por documento
inteiro). O ganho real vem do `cacheSize` do LanguageTool e de mandar só o parágrafo alterado; um
cache do proxy (LRU em memória, chave hash do pedido, TTL curto) devolve repetição em ~1 ms.

### Acesso

`/v2/check` continua como hoje: só tailnet, gate de IP admin, sem login (os clientes não fazem
login). Escrita (`/v2/words/add`, `/delete`) exige token no padrão do LanguageTool (`apiKey`), com o
valor no cofre e no `.env` do stack; nunca no repo.

## Segurança

- O texto do dono passa pelo Caddy, pelo proxy e pelo LanguageTool, todos no NAS. TLS do Caddy no
  trecho do aparelho até o NAS, e a tailnet cifra por baixo. Entre Caddy, proxy e LanguageTool é
  loopback em claro, aceitável dentro da máquina.
- Logs: o Caddy grava a URL no `access.log` (`root:admin 0640`); por isso só `POST`. O LanguageTool
  grava IP e tamanho; o texto só sai no log com `--verbose` e erro interno, e `inputLogging=no`
  bloqueia. O log do Docker não tem rotação no compose atual: limitar (`max-size`, `max-file`). O
  proxy nunca grava corpo de pedido nem de resposta.
- Retenção: só memória (cache do LanguageTool e do proxy, com TTL); nada em disco, salvo swap.
- Quem lê: root do NAS e o usuário `admin` (memória do processo e logs). Fica como hoje.
- `review.py` hoje: manda o documento inteiro a cada pausa, sem `inputLogging=no`, e o plugin grava
  o buffer em `~/.cache/escrita/check.md` (permissão padrão). Mudar: só parágrafo alterado, `POST`
  com `inputLogging=no`, recusar URL que não seja `https://`, texto por stdin em vez de arquivo (ou
  arquivo `0600`).
- Dado pessoal no público: o `hiddenFalsePositives` já saiu do `dotfiles/`; falta reescrever o histórico (decidido; execução é do dono); dicionário pessoal nunca no repo.
- API nova cita o modelo de ameaça do `SECURITY.md` antes de existir: coleta do texto no NAS,
  token de escrita, negação de serviço por texto grande (`maxTextLength`).

## Fatias

| # | fatia | aceite | pilar |
|---|---|---|---|
| 0 | entrada no modelo de ameaça (`SECURITY.md`) para a API; `hiddenFalsePositives` sai do público | entrada com ativo, fronteira e táticas; arquivo fora do `dotfiles/` e lido da instância | segurança, documentação |
| 1 | só configuração: `cacheSize`, `cacheTTLSeconds`, `maxTextLength`, rotação de log | compose válido; a mesma checagem repetida volta mais rápido (medida pela pessoa com `curl -w`) | arquitetura |
| 2 | proxy só leitura: filtro de dicionário, regras desligadas, falsos positivos, `avisos` como `matches`, recusa de `GET` com texto | testes com LanguageTool falso: mesmas chaves do JSON real; palavra do dicionário some; aviso aparece com id `REDEMOINHO_*`; desvio UTF-16 certo com acento e emoji; `inputLogging=no` sempre repassado; nenhum corpo no log | segurança, arquitetura |
| 3 | deploy: segundo container (imagem com tag exata, usuário sem root, sistema de arquivos só leitura, `no-new-privileges`, limite de memória) e Caddy apontando para ele | `redemoinho deploy nas --check` mostra só essa diferença; clientes atuais funcionam sem mudar nada | arquitetura, segurança |
| 4 | clientes sem lista: `review.py` deixa de ler `ltex/` e manda `data`; nvim e VS Code sem dicionário local | busca no repo não acha lista de palavras em cliente; `review.py` com os testes novos | arquitetura, documentação |
| 5 | escrita: `/v2/words*` com token; nvim (`_ltex.addToDictionary`) e Lauda chamam a API | palavra adicionada no nvim vale no micro sem reiniciar nada; sem token, 401 | segurança |
| 6 | opcional: expansões pela API (sessão de IA não usa a API) | o cache local do micro sai da API | arquitetura |

## Estado das decisões

Decididas pelo dono; a implementação segue as fatias acima.

| assunto | decisão | consequência |
|---|---|---|
| Caminho | proxy compatível em Python (opção b), com a configuração do LanguageTool (fatia 1) antes | código próprio a manter (pouco, stdlib) |
| Regra pessoal | a curada fica na instância e chega pelo deploy; a que os apps adicionam fica no NAS, com backup | a curada exige deploy para mudar; a dos apps vale na hora |
| Apps gravam palavra pela rede | sim, com token no cofre | um segredo por cliente |
| Exposição de `/v2/check` | como hoje: só tailnet, gate admin, sem login | qualquer aparelho admin manda texto; visitante não alcança |
| Imagem do proxy | container Python com tag exata | mais uma imagem a atualizar; isolamento igual ao do LanguageTool |
| Sessão de IA | não usa a API; sem exceção de rede no sandbox | a fatia 6 não inclui sessão de IA |
| Frases já no histórico público | tirar agora e reescrever o histórico | reescrita é irreversível e externa: só o dono executa; registrada aqui, não executada |
