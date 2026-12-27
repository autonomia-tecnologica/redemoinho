# Redemoinho

App único da suíte: um APK com três abas (Início, Alertas e Apps), gate biométrico e o enrollment
do aparelho contra a API do Redemoinho. Java puro, sem AndroidX e sem Gradle; `build.py` compila,
assina e confere.

| aba | o que é |
|---|---|
| Início | `GET /api/status` nativo: NAS (`up`/`down`), serviços e a hora da leitura |
| Alertas | `GET /api/alerts?limit=50` nativo: título, mensagem, nível e hora |
| Apps | WebView do portal de `services/local-server/apps/`, atrás do login do Authelia (arch-328) |

O app nativo só fala com a API do Redemoinho. A aba Apps abre o portal numa WebView presa ao host
configurado; link para outro host vai para o navegador. O portal não pede senha: o Caddy repassa o
IP da tailnet e o front filtra por ele. O app não guarda credencial de serviço nenhum.

## Entrada e onboarding

A entrada é uma máquina de estados em `EntryState.java`, Java puro sem Android, alimentada pelo
certificado, pela biometria e pelo pedido selado no `Vault`. `MainActivity` só abre
`BiometricPrompt` quando o estado é `READY` ou `EXPIRING`, e a tela de bloqueio explica o motivo
antes do diálogo do sistema.

Sem certificado, a tela de entrada oferece **Inscrever este aparelho** e o secundário **Abrir Apps**;
Início e Alertas explicam que dependem do certificado e levam ao enrollment. Com certificado e sem
biometria, a tela explica que a biometria destrava o app e que a chave do aparelho só assina depois
dela; **Ativar biometria** cria a chave do gate e só então o app fica pronto. Sem biometria
cadastrada, o botão vai às configurações do sistema; sem leitor, o app não abre e o vigia continua.
Os estados de pedido, vencimento, vencido, revogado e API fora têm texto curto e uma ação cada, na
tabela de [`redemoinho-entry.md`](redemoinho-entry.md).

## Gate e chaves

Duas chaves ECDSA P-256 no AndroidKeyStore, com papéis diferentes:

| alias | papel | biometria |
|---|---|---|
| `redemoinho-gate` | desbloqueio do app: uma assinatura por `BiometricPrompt` | `setUserAuthenticationRequired(true)`, `AUTH_BIOMETRIC_STRONG`, por operação |
| `redemoinho-device` | chave do certificado de aparelho no handshake mTLS | não (o handshake assina fora do callback; o app não monta o `SSLContext` sem o gate) |

A autorização por operação da chave de aparelho não serve para o handshake TLS (cada conexão
assina sem passar pelo `BiometricPrompt`); por isso ela é separada da chave do gate. A chave do gate
é criada na etapa que explica a biometria, depois do certificado aprovado, e o app só vira pronto
quando ela assina. A chave privada nunca sai do Keystore. A separação está em `Identity.java` e o
gate só é aberto por `Gate.java`.

## Enrollment

1. A tela de entrada, sem certificado, oferece **Inscrever este aparelho**; a aba Início repete o
   convite com a explicação.
2. O pedido gera o nonce e o CSR PKCS#10 com o CN do aparelho (`Enroll`/`Csr`, DER montado à mão,
   assinado com a chave `redemoinho-device`) e posta em `POST /api/enroll` sem certificado.
3. A tela mostra o CSR e o nonce. No desktop:
   `apps/redemoinho/backend/admin.py approve <nonce> --csr celular.csr --url https://api.<dominio>:8710`
   assina o CSR e entrega o certificado pela API com o certificado de admin.
4. O app consulta `GET /api/enroll/<nonce>` a cada 10 s; aprovado, instala o certificado na entrada
   `redemoinho-device` do Keystore (`setKeyEntry`) e passa a assinar as requisições.

O estado do enrollment (nonce, CSR, nome do aparelho e certificado) fica selado com AES-256-GCM no
Keystore (`Vault`); o arquivo de preferências só guarda o envelope. A 7 dias do vencimento (o
certificado dura 180), a aba Início volta a oferecer o enrollment: a chave do aparelho é a mesma e o
certificado novo substitui a cadeia no Keystore.

## TLS e CA

O build embarca a CA pública do Redemoinho como `res/raw/ca.pem` quando `ca_file` existe (`~/.config/redemoinho-api/ca.pem`,
criada por `apps/redemoinho/backend/admin.py init`). Sem a CA, o APK usa a confiança do sistema e
o mTLS só passa a valer quando o build roda com a CA embarcada. Reinicie o build depois do `init`.

A API fala TLS direto na tailnet, sem Caddy na frente: o certificado de dispositivo é verificado no
próprio serviço. O DNS `api.<dominio>` precisa apontar para o IP da tailnet da VPS; o curinga
`*.<dominio>` aponta para o NAS e não serve para esta rota. Detalhe em
[`ansible/files/border-server/host/api.md`](../ansible/vps/host/api.md).

## Gerar

```sh
make apks                                  # o APK da suíte (redemoinho.apk)
python3 -I apps/redemoinho/build.py             # só o Redemoinho (saída dist/redemoinho.apk)
python3 -I apps/redemoinho/build.py --ca ~/.config/redemoinho-api/ca.pem
```

A config real fica em `instance/apps/redemoinho/config.json`; o modelo público, com placeholders, é
`apps/redemoinho/config.example.json`. A chave de assinatura fica em `~/.config/redemoinho-app/` (0700),
criada na primeira vez. Guarde-a.

## Testes

```sh
python3 -m pytest -q tests/apps/shared
```

`tests/apps/shared/test_api.py` cobre o manifesto (permissões, gate, enrollment), o contrato do
cliente (só a API do Redemoinho), o tema e o ícone gerados, a WebView (host do portal e link externo), o
CSR (compilado com `javac`, conferido pelo `openssl` e assinado pela CA de `apps/redemoinho/backend/`), o
envelope AES-GCM e o handshake mTLS real contra um servidor Python que exige certificado de aparelho.

## Exceção ao gate (alerta somente leitura)

O gate biométrico protege o app depois que ele fica pronto. Enquanto não há certificado, a aba Apps
abre sem gate, porque o portal não usa o certificado do aparelho; Início e Alertas só explicam o
enrollment. A notificação do vigia é uma exceção documentada (ARCH.md, Decisões): é somente leitura,
fica dentro do mTLS e dispensa a biometria. O vigia lê só `GET /api/alerts` com o certificado do
aparelho, e a notificação mostra título e mensagem; na tela de bloqueio, a versão pública mostra só
"Novo alerta no Redemoinho". Com o app pronto, tudo que não é alerta segue com biometria: a aba Início,
a aba Alertas aberta no app e a aba Apps. A exceção é do vigia, não do app; `WatchJob.java` não usa o
gate.

## Histórico

O `alertas.apk` e o `apps.apk` saíram do repo: o Redemoinho cobre as duas telas (Início/Alertas nativos
e Apps em WebView). O histórico do git guarda o código antigo.

## Linguagem visual

A referência da pessoa é o Kvaesitso, launcher Android FOSS com busca primeiro. A comparação foi
feita pela página do F-Droid (versão 1.41.0, capturas de tela), pelo repositório público do projeto
e pela documentação dele, que declara Material Design 3. Nada de código foi copiado: o que entrou
foi o padrão visual, traduzido para o token Luna. A licença do Kvaesitso é GPL-3.0, então copiar
código contaminaria o app; o desenho não.

### O que o Kvaesitso mostra

| padrão observado | como aparece | o que o Redemoinho fez |
|---|---|---|
| busca grande no topo | campo alto, cantos muito arredondados, lupa à esquerda | não adotou a busca, porque o Redemoinho não tem o que buscar; manteve a hierarquia de topo com `display` e margem de 20 |
| resultado em cartão de largura cheia | raio amplo, ícone de 48, título grande e apoio curto | adotou cartão `surface` com borda de 1, raio 16 e padding 16; sem ícone porque o Redemoinho não tem ícone de serviço |
| tipografia em camadas | título grande, apoio menor e esmaecido, número de métrica dominante | adotou `display` no título da tela, `title` no título do cartão, `body` no texto, `caption` no apoio e `state` no estado |
| navegação inferior | barra em superfície, item selecionado com pílula e acento | adotou barra inferior de 48 dp, pílula `active` no item atual e texto `state`; a inativa fica só com `muted` |
| estados vazio e erro | frase curta com apoio, sem spinner decorativo | adotou vazio centralizado com `title` e `body`, carregando e erro em `state` com ponto e palavra |
| densidade | margem lateral generosa, cartões separados por 8 a 12 | adotou margem 20, gap 8 entre cartões e 16 dentro do cartão |

### O que foi recusado e por quê

- **Material You / cor dinâmica do papel de parede**: o Redemoinho é dark-only e a paleta Luna é
  fixa; aceitar cor do sistema quebraria contraste e a identidade.
- **Campo de busca e sugestões**: o Redemoinho lê estado e histórico, não busca; um campo sem função
  seria decoração e alvo de toque morto.
- **Grade de apps, favoritos e widgets**: o Redemoinho tem três abas fixas; grade e widget são do
  launcher, não desta tela.
- **Sombra, elevação tingida e gradiente**: a interface Luna é chapada, com borda de 1 e superfície
  própria; sombra no escuro vira 3D.
- **Cartão de clima e número gigante**: o papel `metric` existe em Luna, mas nenhuma tela do Redemoinho
  tem número para mostrar; inventar um contador seria dado falso.

### Papéis usados

| uso no Redemoinho | papel Luna |
|---|---|
| título da tela (Início, Alertas, Inscrever) | `display` 24/600 |
| título da tela de bloqueio | `heading` 20/600 |
| título de cartão e de alerta | `title` 17/500 |
| explicação, mensagem de alerta, nome de serviço | `body` 15/400 |
| rótulo de seção (NAS, Serviços, CSR) | `label` 12/600, caixa alta, tracking 0,08 |
| apoio, hora, "atualizado às" | `caption` 13/400 |
| estado com ponto e palavra | `state` 13/500 |
| ação principal (Desbloquear, Atualizar, Gerar pedido) | `button` 15/500, fundo `primary`, texto `onPrimary` |
| ação secundária (Inscrever, Copiar, Verificar, Voltar) | `button` 15/500, fundo `elevated`, borda `line`, texto `accent` |

Todo tamanho, peso, entrelinha, espaço, raio e cor vem de `Luna.java` e de `colors.xml`; nenhuma
tela escreve valor literal. As telas chamam um papel por nome em `Ui.java`, e o teste de
`tests/apps/shared/test_android_theme.py` reprova quem voltar a montar tamanho ou peso no lugar.
O CSR continua em fonte mono porque é código, mas o papel tipográfico é `caption`.

### Proposta de token (não aplicada)

A barra inferior não tem papel próprio em `brand/tokens.json`: hoje ela usa `state` 13/500, que é o
mais próximo. O certo seria um papel `nav` de 12/500 em caixa de frase, para o rótulo da aba não
disputar com o estado da tela. Como o token é do desktop e a mudança exige decisão da pessoa, fica
registrada aqui e não foi feita.

### Tela de bloqueio

A tela de bloqueio só aparece quando o app está pronto: certificado instalado, biometria cadastrada
e a chave do gate criada. Ela tem um `heading` curto, uma linha em `body` explicando por que a
biometria é pedida (a chave do aparelho só assina depois dela) e a instrução em `caption`, com uma
única ação principal. Quando o certificado está vencendo, a mesma tela avisa os dias restantes e
oferece **Renovar**. Cancelar não é beco sem saída: o motivo volta em `state` na cor `bad` e o botão
tenta de novo. A tela não pede senha nem PIN.

