# painel

App único da suíte: um APK com três abas (Início, Alertas e Apps), gate biométrico e o enrollment
do aparelho contra a API do painel. Java puro, sem AndroidX e sem Gradle; `build.py` compila,
assina e confere.

| aba | o que é |
|---|---|
| Início | `GET /api/status` nativo: NAS (`up`/`down`), serviços e a hora da leitura |
| Alertas | `GET /api/alerts?limit=50` nativo: título, mensagem, nível e hora |
| Apps | WebView do portal de `ansible/files/vps/host/apps/`, identificado pela tailnet |

O app nativo só fala com a API do painel. A aba Apps abre o portal numa WebView presa ao host
configurado; link para outro host vai para o navegador. O portal não pede senha: o Caddy repassa o
IP da tailnet e o front filtra por ele. O app não guarda credencial de serviço nenhum.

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
3. A tela mostra o CSR e o nonce. No desktop: `tools/panel-enroll/panel_enroll.py sign
   celular.csr` e a aprovação com o certificado de admin.
4. O app consulta `GET /api/enroll/<nonce>` a cada 10 s; aprovado, instala o certificado na entrada
   `painel-device` do Keystore (`setKeyEntry`) e passa a assinar as requisições.

O estado do enrollment (nonce, CSR, nome do aparelho e certificado) fica selado com AES-256-GCM no
Keystore (`Vault`); o arquivo de preferências só guarda o envelope. A 7 dias do vencimento (o
certificado dura 180), a aba Início volta a oferecer o enrollment: a chave do aparelho é a mesma e o
certificado novo substitui a cadeia no Keystore.

## TLS e CA

O build embarca a CA pública do painel como `res/raw/ca.pem` quando `ca_file` existe (`~/.config/painel/ca.pem`,
criada por `tools/panel-enroll/panel_enroll.py init`). Sem a CA, o APK usa a confiança do sistema e
o mTLS só passa a valer quando o build roda com a CA embarcada. Reinicie o build depois do `init`.

A API fala TLS direto na tailnet, sem Caddy na frente: o certificado de dispositivo é verificado no
próprio serviço. O DNS `painel.<dominio>` precisa apontar para o IP da tailnet da VPS; o curinga
`*.<dominio>` aponta para o NAS e não serve para esta rota. Detalhe em
[`ansible/files/vps/host/panel.md`](../ansible/vps/host/panel.md).

## Gerar

```sh
make apks                                  # o APK da suíte (painel.apk)
python3 -I apps/panel/build.py             # só o painel (saída dist/painel.apk)
python3 -I apps/panel/build.py --ca ~/.config/painel/ca.pem
```

A config real fica em `instance/apps/panel/config.json`; o modelo público, com placeholders, é
`apps/panel/config.example.json`. A chave de assinatura fica em `~/.config/painel-app/` (0700),
criada na primeira vez. Guarde-a.

## Testes

```sh
python3 -m pytest -q apps/shared/tests
```

`apps/shared/tests/test_panel.py` cobre o manifesto (permissões, gate, enrollment), o contrato do
cliente (só a API do painel), o tema e o ícone gerados, a WebView (host do portal e link externo), o
CSR (compilado com `javac`, conferido pelo `openssl` e assinado pela CA de `tools/panel-enroll/`), o
envelope AES-GCM e o handshake mTLS real contra um servidor Python que exige certificado de aparelho.

## Exceção ao gate (alerta somente leitura)

O gate biométrico protege o app inteiro. A notificação do vigia é uma exceção documentada (ARCH.md,
Decisões): é somente leitura, fica dentro do mTLS e dispensa a biometria. O vigia lê só
`GET /api/alerts` com o certificado do aparelho, e a notificação mostra título e mensagem; na tela
de bloqueio, a versão pública mostra só "Novo alerta no painel". Tudo que não é alerta segue com
biometria: a aba Início, a aba Alertas aberta no app e a aba Apps. A exceção é do vigia, não do app;
`WatchJob.java` não usa o gate.

## Histórico

O `alertas.apk` e o `apps.apk` saíram do repo: o painel cobre as duas telas (Início/Alertas nativos
e Apps em WebView). O histórico do git guarda o código antigo.
