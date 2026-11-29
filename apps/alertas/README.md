# alerts-app (APK de alertas, )

O front único das notificações da casa no A17. Um app só, com ícone: assina o ntfy do NAS (com o login do
Authelia, por Bearer) e o tópico de fora no ntfy.sh, tira duplicata, e vigia o heartbeat do NAS. Se o
heartbeat para, o próprio app avisa "NAS sem sinal" (sem depender de nada do NAS para isso). Só FOSS; sem
Firebase.

Texto que o Fulano Exemplo vê fala o nome da coisa: "NAS", "VPS", "conta Redemoinho". Nunca "central" (não é termo dele).

Molde: `apps/apps/` (Java puro, sem AndroidX, sem Gradle, assinatura e ícone do mesmo jeito). O
código mora aqui (`apps/`, regra do `README.md` da raiz).

## Login: conta "Redemoinho" (SSO pelo Firefox)

O app não tem tela de login nem guarda senha. A entrada é uma conta no Android (Configurações > Contas >
"Redemoinho", tipo `stream.redemoinho`):

- Entrar: o app faz um PAR no Authelia (`alerts-app`, cliente público, PKCE S256) e abre o Firefox, que já está
  logado no Authelia (2FA). O Authelia pede o consentimento (`consent_mode: explicit`) e devolve o código por
  `form_post` ao `auth.` (ponte no Caddy da VPS: `/oauth2/app/alerts`), que responde 303 para
  `stream.redemoinho.alerts:/oauth2redirect?code=...&state=...`. O app abre de volta (`CallbackActivity`), confere
  o `state`, troca o código com o verificador PKCE e grava a conta.
- Token: o refresh fica na conta (senha da conta no `AccountManager`); o access token (1 h) sai por
  `AccountManager.getAuthToken` (`Authenticator` + `Oauth.accessToken`) e é renovado sozinho. O Authelia gira o
  refresh a cada uso: o app grava o novo antes de qualquer outra coisa. Validade do refresh: 30 dias.
  `authenticator.xml` tem `customTokens="true"`: sem isso, o AccountManager devolve o token em cache sem chamar o
  `Authenticator` (a validade não era conferida) e o app caía em 401 de hora em hora. Agora todo pedido passa por
  `Oauth.accessToken`, que decide cache ou refresh (renova 60 s antes de vencer, `SKEW_MS`). Refresh em voo único:
  `Oauth.accessToken` e `Oauth.complete` são `synchronized`, e stream, heartbeat e vigia passam por `Session.open`.
- Negado pelo NAS (401, ou 302 para o auth, com o token ainda válido na conta): `Session.open` invalida o token
  (`invalidateAuthToken`), pega outro pelo refresh e tenta uma vez mais (`TokenLife.MAX_ATTEMPTS`). Se ainda negar, não
  pede login: é uma falha de rede/NAS, a rodada espera e tenta de novo. "Entrar de novo" só quando o Authelia
  recusa o refresh (400/401 do `/api/oidc/token`, `Session.open` devolve null).
- Stream do NAS aberto: a cada linha (keepalive de ~30 s) confere se a sessão está a menos de 60 s de vencer
  (`Session.refreshIfNearExpiry`); se estiver, reconecta já com um token novo, sem esperar o 401.
- Sem refresh válido (o Authelia recusa, 400/401): notificação "Entrar de novo" que abre o Firefox. Sem rede
  (Tailscale desligado, NAS fora): não é sessão vencida; o app espera e tenta de novo.
- Escopos: `offline_access authelia.bearer.authz`, `audience` `https://ntfy.example.org`. Sem `openid`
  (o nome da conta é fixo, "Redemoinho"). Política `admins_2fa`: só admin, com 2FA.
- Stream do ntfy: `Authorization: Bearer <access>`. O forward-auth do NAS aceita Bearer (Authelia); o Caddy do NAS
  troca pelo token interno do ntfy depois (`header_up`), o app não tem token do ntfy.
- Só com o Firefox instalado o login abre nele; sem ele, o navegador padrão (o login é o mesmo Authelia), mas a
  volta depende de o navegador abrir o esquema `stream.redemoinho.alerts` (testar no A17).

Antes (WebView de login com cookie `vpn_session`) saiu com esta fatia.

## Arquivos

- `android/AndroidManifest.xml`: pacote `stream.redemoinho.alerts`, `minSdk` 29, alvo 35, permissões de rede,
  notificação, serviço em primeiro plano (`specialUse`), boot e contas. `queries` do Firefox (Android 11+).
- `android/res/xml/authenticator.xml`: o autenticador da conta (tipo `stream.redemoinho`).
- `android/src/stream/redemoinho/alerts/`:
  - `MainActivity.java`: tela de estado (conta, sessão, último heartbeat, NAS ok ou sem sinal). Sobe o serviço e o vigia.
  - `Oauth.java`: PKCE, PAR, troca do código, refresh (com a conta e o cache do token). Constantes do OAuth em `Config`.
  - `Authenticator.java` e `AuthService.java`: o autenticador da conta (addAccount, getAuthToken; sem senha local).
  - `LoginActivity.java`: faz o PAR e abre o Firefox (também é o que o Android abre em Configurações > Contas).
  - `CallbackActivity.java`: a volta do Firefox (`stream.redemoinho.alerts:/oauth2redirect`).
  - `Session.java`: token da conta (`AccountManager.getAuthToken`), `open` (o pedido ao NAS com invalidar e renovar
    uma vez), `refreshIfNearExpiry`, "Entrar de novo" e o aviso de volta.
  - `TokenLife.java`: regras puras da sessão (vence em menos de SKEW? tenta de novo?), sem Android; testadas na JVM.
  - `AlertService.java`: serviço em primeiro plano; um stream para o NAS (Bearer) e outro para o ntfy.sh
    (tópico de fora). Reconecta com espera (5 s a 60 s); sem sessão, confere de novo a cada 5 min. Entrar de novo
    acorda a espera.
  - `WatchJob.java`: vigia do heartbeat, `JobScheduler` a cada 15 min, independente do serviço.
  - `Notifier.java`: canais "Alertas", "NAS sem sinal", "Entrar de novo" e "Conexão" (a fixa, prioridade mínima).
  - `Feed.java`: HTTP (`HttpURLConnection`) sem seguir redirecionamento; 401 ou 302 para o auth = negado (ver `Session.open`).
  - `Store.java`: estado no aparelho (SharedPreferences): último heartbeat, NAS fora, dedupe, entrada em curso (state e verificador).
  - `Bars.java`: espaço das barras do sistema (alvo 35 desenha atrás delas).
  - `BootReceiver.java`: depois do boot, sobe o serviço e o vigia.
- `config.json`: URLs do NAS, tópicos, cor do ícone, saída, SDK e o cliente OAuth (`oauth`). Sem segredo.
- `build.py`: gera recursos (ícone de sino adaptável e de notificação, textos), `Config.java`, compila, converte em dex, assina e confere.

Lado da VPS (fora desta pasta): `hosts/vps/host/authelia/configuration.yml` (client `alerts-app`, `alerts_app`
lifespan, Bearer no forward-auth) e `hosts/vps/host/caddy/Caddyfile` (ponte `/oauth2/app/alerts`). Testes do drift
em `hosts/vps/scripts/tests/test_host_drift.py`.

## Gerar

    python3 -I apps/alertas/build.py

Sai em `Apps/alertas.apk` (o Syncthing leva ao celular). Precisa do Android SDK em `sdk_dir` (build-tools e
platform do `config.json`), `javac` e Pillow. Confere a assinatura no fim (`apksigner verify`).

## Segredos (fora do repo, em `~/.config/alerts-app/`, diretório 0700)

- `release.keystore` e `keystore.pass` (0600): chave de assinatura, criada no primeiro build. Sem ela, o APK novo
  não instala por cima do antigo. Sem backup automático (mesma regra do `apps-launcher`).
- `public-topic` (0600): tópico aleatório do ntfy.sh, criado no primeiro build (`alerts-` + 32 hex). O APK o leva
  dentro; não aparece no repo. Quem publicar nele (slice 5: "NAS fora", "VPS fora") precisa desse nome.

O APK não leva segredo de login: o cliente do Authelia é público (sem senha), e os tokens ficam no aparelho, na conta.

## Fontes e regras

- NAS: `https://ntfy.example.org/alerts,alerts-heartbeat/json` com `Authorization: Bearer` (o token da conta).
  O Caddy valida no Authelia (2FA) e injeta o token interno do ntfy; o app não tem token do ntfy.
- ntfy.sh: `https://ntfy.sh/<public-topic>/json`, sem sessão.
- Heartbeat (`alerts-heartbeat`): nunca vira notificação. Só marca "último heartbeat" e alimenta o vigia.
- Duplicata: a chave é o `sequence_id` da mensagem (vem do cabeçalho `X-Sequence-ID` do publicador); sem ele, título
  e texto. Mesma chave em 10 min: aparece uma vez.
- Vigia (`WatchJob`): lê o heartbeat dos últimos 60 min; sem mensagem nova em 15 min, ou sem resposta do ntfy ou do
  Authelia (sem Tailscale, sem rede, NAS fora), "NAS sem sinal" uma vez; quando volta, "NAS voltou a responder".
- Sessão vencida (só quando o Authelia recusa o refresh): "Entrar de novo" uma vez; toque abre o Firefox para
  entrar. Um 401/302 do NAS com o token renovado não vira "Entrar de novo": a rodada espera e tenta de novo.
- Sem Firebase, sem senha local, sem token humano no app.

## Validado daqui (29/11/2026)

- Authelia (`authelia/authelia:4.39.28`, config real com segredos falsos): `validate-config` sem erros. VPS:
  `deploy.sh --com-testes` ok (authelia e headscale reiniciados, `vpn health` 200).
- Caddy (`caddy:2.11.9`): `validate` do Caddyfile ok; ponte testada num Caddy local (303 com o `Location` escapado).
  Na VPS, depois do deploy, o Caddy foi recarregado à mão (`caddy reload`): o deploy não recarrega.
- Pela tailnet (`--resolve`, sem browser): `https://auth.example.org/oauth2/app/alerts` POST devolve 303 com
  `Location: stream.redemoinho.alerts:/oauth2redirect?code=...&state=...`, `Cache-Control: no-store`; o PAR
  (`/api/oidc/pushed-authorization-request`) com os parâmetros do app devolve 201 e `request_uri`;
  `https://ntfy.example.org/alerts/json` sem token e com Bearer inválido dá 401 (Authelia), nunca 200.
- `pytest` em `hosts/vps/scripts/tests` e `host/apps`: 146 passando (2 testes novos do client e da ponte).
- `python3 -I build.py`: compila e assina. `apksigner verify`: `Verifies`, esquema v3. `aapt2 dump badging`:
  `stream.redemoinho.alerts`, `minSdk` 29, `targetSdk` 35, rótulo "Alertas". `classes.dex` sem `androidx`.
-  (29/11/2026, sessão): `python3 -I build.py` exit 0 (APK 36 KiB, sem `androidx`, `TokenLife` no dex);
  `aapt2 dump xmltree --file res/xml/authenticator.xml` do APK: `customTokens(0x0101033b)=true`;
  `TokenLifeTest`: 8 de 8 ok. Não testado daqui: o 401 real do NAS com a sessão renovada e a virada de hora no A17.
- Não testado daqui: o login de ponta a ponta (precisa do 2FA no Firefox), a volta do `stream.redemoinho.alerts` no
  Firefox do A17, a conta em Configurações > Contas, e o refresh que gira.

## Teste no A17 (do Fulano Exemplo)

Feito aqui: o build e os checks de cima. O resto é no celular e no NAS. Fazer nesta ordem:

1. Instalar: o Syncthing leva `Apps/alertas.apk` ao A17 (pasta Apps). Abrir o arquivo e instalar (liberar
   "instalar apps desconhecidos" para o gerenciador de arquivos, se pedir). Se o APK antigo (WebView) já estiver
   instalado, a atualização é por cima (mesma chave).
2. Abrir "Alertas". Aceitar as notificações quando pedir.
3. Bateria: Configurações > Apps > Alertas > Bateria > "Sem restrições" (senão o Android mata o serviço).
4. Tocar "Entrar na conta Redemoinho". O Firefox abre na tela do Authelia: se já estiver logado, cai no 2FA (se pedir) e no
   consentimento "Alertas" (aceitar). O Firefox volta para "Alertas" sozinho, que mostra "Conta Redemoinho: ok".
   Se o Firefox não voltar sozinho, avisar (é o ponto a confirmar no A17).
5. Em Configurações > Contas aparece "Redemoinho". Na tela de estado, "Sessão: ok" e o heartbeat em até 5 min.
6. A notificação fixa "Alertas" fica na barra (canal "Conexão"; pode esconder em Notificações > Conexão).
7. Heartbeat: em até 5 min, "Último heartbeat" mostra a hora (tocar "Atualizar"). No computador: `ssh nas`,
   depois `systemctl list-timers ntfy-heartbeat.timer`.
8. Alerta de teste (no desktop): `ssh nas 'T=$(tr -d "\n" < ~/.config/ntfy/alerts-test.token); curl -s -H "Authorization: Bearer $T" -H "Title: Teste" -d "Chegou no A17" http://127.0.0.1:8093/alerts'`.
   A notificação de título "Teste" tem de chegar em segundos. Repetir o mesmo comando: não chega de novo (dedupe, 10 min).
9. Vigia: `ssh nas 'sudo systemctl stop ntfy-heartbeat.timer'`. Esperar uns 20 min: "NAS sem sinal". Religar
   com `ssh nas 'sudo systemctl start ntfy-heartbeat.timer'`: em até 20 min, "NAS voltou a responder".
10. Sem Tailscale: desligar o Tailscale no A17, esperar uns 20 min: "NAS sem sinal" (sem a tailnet o app não alcança o NAS). Religar.
11. Sessão vencida (opcional): em Configurações > Contas > Redemoinho, apagar a conta; o app pede "Entrar de novo";
    tocar, entrar, e a conta volta.
12. Deslogar não pode acontecer (): deixar o app aberto 2 h (sem mexer). No NAS, `ssh nas`, depois
    o log `~/.local/state/caddy/access.log` (formato JSON do Caddy: conferir o campo do status e o User-Agent
    Dalvik antes de filtrar; o comando exato não foi testado no NAS). Não pode haver 401 do Dalvik, nem na virada
    da hora (20:30, 21:31 e similares UTC). Só 200. Se aparecer 401, anotar a hora.

Resultado esperado: os passos 4, 5, 7 a 10 e 12 passam. Se algum falhar, anotar o passo e a hora, e avisar.

## Testes na JVM

Só a lógica pura (sem Android), `tests/stream/redemoinho/alerts/TokenLifeTest.java`:

    javac -d /tmp/vida android/src/stream/redemoinho/alerts/TokenLife.java tests/stream/redemoinho/alerts/TokenLifeTest.java
    java -cp /tmp/vida stream.redemoinho.alerts.TokenLifeTest

Sai com 0 se os critérios passam. O resto da sessão (AccountManager, 401 real do NAS) só se prova no aparelho (passo 12).

## Em aberto

- Firefox e o esquema `stream.redemoinho.alerts`: se o Firefox do A17 não abrir o app na volta (pedir confirmação ou
  bloquear o redirecionamento para o esquema), o plano é o mesmo fluxo com o navegador padrão ou uma página de
  "Abrir o app" na ponte (o `respond 303` já pode virar um corpo com link).
- Deploy da VPS: o `deploy.sh` não recarrega o Caddy; a mudança do Caddyfile só entra com `caddy reload`.
- Publicadores no ntfy.sh ("NAS fora", "VPS fora") e o `alerts-test`: slice 5 ().
