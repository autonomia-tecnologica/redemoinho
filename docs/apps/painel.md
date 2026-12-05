# painel

App único da suíte: um APK com quatro abas (Início, Alertas, Apps e OpenCode), gate biométrico e o
enrollment do aparelho contra a API do painel. Java puro, sem AndroidX e sem Gradle;
`build.py` compila, assina e confere.

| aba | o que é |
|---|---|
| Início | `GET /api/status` nativo: NAS (`up`/`down`), serviços e a hora da leitura |
| Alertas | `GET /api/alerts?limit=50` nativo: título, mensagem, nível e hora |
| Apps | WebView do portal de `hosts/vps/host/apps/`, identificado pela tailnet |
| OpenCode | WebView do servidor do OpenCode (`hosts/desktop/`) atrás do Authelia |

O app nativo só fala com a API do painel. As abas Apps e OpenCode abrem os fronts próprios numa
WebView, cada uma presa ao host configurado; link para fora do host vai para o navegador.

O portal de apps não pede senha: o Caddy repassa o IP da tailnet e o front filtra por ele. O
OpenCode redireciona para `auth.<dominio>`, e o host do Authelia também fica dentro da WebView para
o login entrar e voltar. O Basic do próprio OpenCode é injetado pelo Caddy do desktop; o aparelho
não tem essa credencial. A sessão é o cookie do `CookieManager` (inclusive de terceiros), gravado no
`onPause`; o app não vê nem guarda a senha. O host do Authelia vem de `auth_url` no `config.json`.

## Gate e chaves

Duas chaves ECDSA P-256 no AndroidKeyStore, com papéis diferentes:

| alias | papel | biometria |
|---|---|---|
| `painel-gate` | desbloqueio do app: uma assinatura por `BiometricPrompt` | `setUserAuthenticationRequired(true)`, `AUTH_BIOMETRIC_STRONG`, por operação |
| `painel-device` | chave do certificado de aparelho no handshake mTLS | não (o handshake assina fora do callback; o app não monta o `SSLContext` sem o gate) |

A autorização por operação da chave de aparelho não serve para o handshake TLS (cada conexão
assina sem passar pelo `BiometricPrompt`); por isso ela é separada da chave do gate. A chave privada
nunca sai do Keystore.

## Enrollment

1. A aba Início, sem certificado, oferece **Inscrever aparelho**.
2. O pedido gera o nonce e o CSR PKCS#10 com o CN do aparelho (`Enroll`/`Csr`, DER montado à mão,
   assinado com a chave `painel-device`) e posta em `POST /api/enroll` sem certificado.
3. A tela mostra o CSR e o nonce. No desktop: `tools/painel-enroll/painel_enroll.py sign
   celular.csr` e a aprovação com o certificado de admin.
4. O app consulta `GET /api/enroll/<nonce>` a cada 10 s; aprovado, instala o certificado na entrada
   `painel-device` do Keystore (`setKeyEntry`) e passa a assinar as requisições.

O estado do enrollment (nonce, CSR, nome do aparelho e certificado) fica selado com AES-256-GCM no
Keystore (`Vault`); o arquivo de preferências só guarda o envelope. A 7 dias do vencimento (o
certificado dura 180), a aba Início volta a oferecer o enrollment: a chave do aparelho é a mesma e o
certificado novo substitui a cadeia no Keystore.

## TLS e CA

O build embarca a CA pública do painel como `res/raw/ca.pem` quando `ca_file` existe (`~/.config/painel/ca.pem`,
criada por `tools/painel-enroll/painel_enroll.py init`). Sem a CA, o APK usa a confiança do sistema e
o mTLS só passa a valer quando o build roda com a CA embarcada. Reinicie o build depois do `init`.

## Gerar

```sh
make apks                                  # os APKs da suíte (painel.apk)
python3 -I apps/painel/build.py            # só o painel (saída dist/painel.apk)
python3 -I apps/painel/build.py --ca ~/.config/painel/ca.pem
```

A chave de assinatura fica em `~/.config/painel-app/` (0700), criada na primeira vez. Guarde-a.

## Testes

```sh
python3 -m unittest discover -s apps/tests -p 'test_*.py'
```

`apps/tests/test_painel.py` cobre o manifesto (permissões, gate, enrollment), o contrato do cliente
(só a API do painel), o tema e o ícone gerados, a WebView (host do Authelia e cookie de sessão), o
CSR (compilado com `javac`, conferido pelo `openssl` e assinado pela CA de `tools/painel-enroll/`), o
envelope AES-GCM e o handshake mTLS real contra um servidor Python que exige certificado de aparelho.

## Inventário: apps/alertas → painel

O `alertas` sai do repo só quando tudo o que ele faz estiver coberto e testado (item próprio). Este
inventário diz, peça a peça, o que o `alertas` faz (`apps/alertas/android/src/stream/redemoinho/alerts/`),
o que o painel já cobre e o que falta. Regra de fonte: o painel só fala com a API do painel (mTLS), sem
WebView e sem endpoint direto de Beszel, ntfy ou Authelia.

| peça do alertas | o que faz | no painel |
|---|---|---|
| `AlertService` | serviço em primeiro plano com dois streams do ntfy (NAS com sessão do Authelia; tópico público no ntfy.sh), reconexão com espera crescente, uma notificação por mensagem | **substituído** pelo vigia (`WatchJob`): stream direto no ntfy é proibido pela fonte única. Polling de `GET /api/alerts?limit=50` com dedupe por `id`, sem endpoint novo |
| `WatchJob` | JobScheduler a cada 15 min; sem heartbeat há mais de 15 min, "NAS sem sinal"; quando volta, "NAS voltou" | **parcial**: o vigia de alertas está em `WatchJob`. O aviso de "NAS sem sinal" falta: o sinal de NAS vem de `GET /api/status` (`nas`), mas hoje esse valor vem do Beszel, não do heartbeat do ntfy. Decidir a semântica antes de usar |
| `Notifier` | quatro canais (alertas com som, central sem sinal, entrar de novo, conexão fixa), PendingIntent para abrir a tela | **parcial**: `AlertNotifier` tem o canal "alertas" (importância alta) e a notificação de alerta, com versão pública genérica na tela de bloqueio. Faltam os canais de sem sinal e de login |
| `BootReceiver` | em `BOOT_COMPLETED`, agenda o vigia e sobe o serviço | **coberto**: `BootReceiver` agenda o `WatchJob`. Não sobe serviço de primeiro plano |
| `Store` | heartbeat, "central fora", chaves já mostradas (dedupe de 10 min) em `SharedPreferences` | **parcial**: `AlertStore` guarda a primeira leitura e os ids vistos (última leitura bem-sucedida) em `SharedPreferences`. Heartbeat e "central fora" faltam com o aviso de sem sinal |
| `Feed` | `HttpURLConnection` sem redirecionamento, `Authorization: Bearer` quando há token | **coberto** em outra forma: `Api.java` faz mTLS com o certificado do aparelho, sem redirecionamento e com timeout |
| `Session`, `Oauth`, `Authenticator`, `AuthService`, `LoginActivity`, `CallbackActivity`, `TokenLife` | conta "Redemoinho", PKCE com PAR no Authelia, refresh do access token, tela "Entrar de novo" | **não se aplica**. O painel usa certificado de aparelho e o gate biométrico; sai junto com o `alertas` |
| `Machines` | parse e cores de CPU, RAM, disco e temperatura por máquina, lidas do hub do Beszel | **falta**. `GET /api/status` devolve só `nas` e `services`. Depende de endpoint (ver abaixo) |
| `MainActivity` (tela de estado) | uma linha por máquina, conta e heartbeat em letra pequena, atualiza a cada 30 s | **parcial**: `HomeTab` mostra NAS e serviços e a hora da leitura (`updated_at`). Faltam as métricas por máquina e o estado da conta, que some |
| `BarView`, `Bars` | barra de porcentagem e ajuste para as barras do sistema | **falta** junto com as métricas por máquina |
| `Json` | leitor JSON mínimo para a JVM de teste | **não se aplica**: o painel usa `org.json` do Android, e os testes de sonda não parseiam JSON |
| (sem peça do alertas) | aba Alertas: lista do histórico persistido | **coberto** por `AlertsTab` com `GET /api/alerts`. O nível vem como texto (`min`, `low`, `default`, `high`, `max`) e `AlertLevel` converte para a escala de 1 a 5 (item 419) |

### Dependências de endpoint da API (`hosts/vps/host/painel/painel.py`)

Nada disso existe hoje. Não foi criado endpoint sem teste; cada um entra como item próprio.

1. **Métricas por máquina** (CPU, RAM, disco, temperatura, status e último contato por máquina):
   `GET /api/status` só traz `nas` e `services`. Necessário para `Machines`, `BarView` e a aba de
   estado das máquinas.
2. **Cursor do histórico** (`since` ou `after` por id) em `GET /api/alerts`: opcional. Com
   `limit` e dedupe local o vigia já funciona; o cursor só poupa banda.
3. **Heartbeat de "central sem sinal"**: se o vigia precisar do sinal de heartbeat (e não do estado
   do Beszel), a API precisa expor esse instante. Decisão de semântica antes do endpoint.

Não há push da API para o aparelho: o vigia é polling do próprio aparelho.

### Fatias migradas

1. **Núcleo do vigia** (`AlertWatch.java`): regra pura, dos ids que `GET /api/alerts` devolve,
   quais ainda não foram vistos. Antes da primeira leitura, nenhum.
2. **Vigia e notificação** (`WatchJob`, `BootReceiver`, `AlertNotifier`, `AlertStore`): a cada 15 min
   e depois do boot, o aparelho lê o histórico com o certificado de aparelho e notifica os novos.
   - Primeira leitura: o histórico inteiro vira visto sem notificar, para não chegar tudo de uma vez.
   - Os ids vistos são os da última leitura bem-sucedida, então a lista fica limitada a `ALERT_LIMIT`.
   - Notifica antes de gravar os vistos: se o processo cair no meio, um alerta pode repetir; nunca some.
   - Sem certificado ou sem resposta da API, a rodada não muda o estado.
   - Permissões: `RECEIVE_BOOT_COMPLETED` (boot), `POST_NOTIFICATIONS` (Android 13 em diante, pedida
     ao abrir o app) e `BIND_JOB_SERVICE` no serviço.
3. **Nível em texto** (`AlertLevel`, item 419): a aba Alertas lê o nível como texto.

### Exceção ao gate (alerta somente leitura)

O gate biométrico protege o app inteiro. A notificação do vigia é uma exceção documentada (ARCH.md,
Decisões): é somente leitura, fica dentro do mTLS e dispensa a biometria. O vigia lê só
`GET /api/alerts` com o certificado do aparelho, e a notificação mostra título e mensagem; na tela de
bloqueio, a versão pública mostra só "Novo alerta no painel". Tudo que não é alerta segue com
biometria: a aba Início, a aba Alertas aberta no app, as WebViews e o que vier depois mais sensível
(como o opencode aberto para uso). A exceção é do vigia, não do app; `WatchJob.java` não usa o gate.

### Pendências do inventário

- Métricas por máquina (CPU, RAM, disco, temperatura, status e último contato) em `GET /api/status`:
  endpoint ausente; necessário para `Machines`, `BarView` e a aba de estado das máquinas. Item próprio.
- Aviso de "NAS sem sinal" e "NAS voltou": a semântica (heartbeat do ntfy ou `nas` do Beszel) precisa
  de decisão antes de usar.
- Cursor do histórico (`since` ou `after` por id): opcional, o `limit` com dedupe já funciona.
- Remoção do `apps/alertas`: item próprio, depois que tudo acima estiver coberto e testado.
