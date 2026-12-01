# painel

App único da suíte: um APK com quatro abas (Início, Alertas, Apps e OpenCode), gate biométrico e o
enrollment do aparelho contra a API do painel (). Java puro, sem AndroidX e sem Gradle;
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
make apks                                  # os APKs da suíte (lauda.apk e painel.apk)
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
