# CA e admin do Redemoinho

CA local do Redemoinho no desktop e CLI de enrollment, dentro de
`apps/redemoinho/backend/`: `pki.py` é a biblioteca da CA e `admin.py` é a CLI fina.
O celular gera a própria chave e um CSR PKCS#10; o desktop confere o CSR e emite
o certificado X.509 de 180 dias que a API do Redemoinho aceita. A API não emite
certificado: ela só verifica cadeia, validade e revogação contra a CA pública. A
chave da CA fica cifrada em `~/.config/redemoinho-api/ca.key` e nunca chega à API.

## Fluxo do desktop

1. `admin.py init` uma única vez, digitando a passphrase da CA. A CA nasce em
   `~/.config/redemoinho-api/` com chave cifrada em `ca.key`.
2. O celular mostra o CSR (PEM ou DER) e o nonce. Salve o CSR num arquivo, por
   exemplo `celular.csr`.
3. `admin.py approve <nonce> --csr celular.csr --url https://api.<dominio>:8710`
   valida e assina o CSR, e entrega o certificado pela API com o certificado de
   admin. É o comando único de aprovação; `sign` sozinho não entrega o certificado ao aparelho.
4. O app consulta `GET /api/enroll/<nonce>`, recebe o PEM aprovado e instala no
   Keystore. A etapa e a conferência estão em
   [`docs/apps/redemoinho-enrollment.md`](redemoinho-enrollment.md).
5. `verify <certificado>.pem` confere a cadeia, a validade e a revogação antes
   de instalar o certificado fora do fluxo da API.
6. `revoke <serie>` quando o aparelho se perder ou for trocado. A série é a que
   o `sign` (ou o `openssl x509 -serial`) imprime.

O certificado é emitido para a chave que veio no CSR. O aparelho precisa gerar
uma chave nova se a antiga for revogada: o `sign` recusa qualquer CSR cuja chave
case com um certificado revogado.

O preparo do deploy usa a CLI só para o certificado de admin, sem `openssl` para
emitir certificado:

```sh
python3 apps/redemoinho/backend/admin.py admin
```

O certificado TLS do servidor não vem desta CA: é o curinga Let's Encrypt do
Caddy, o mesmo de todos os serviços. A CA local existe para o enrollment do
aparelho (e para o certificado de admin que aprova o pedido).

## Comandos

```sh
python3 apps/redemoinho/backend/admin.py init
python3 apps/redemoinho/backend/admin.py sign celular.csr
python3 apps/redemoinho/backend/admin.py sign celular.csr --out /caminho/celular.pem
python3 apps/redemoinho/backend/admin.py approve <nonce> --csr celular.csr \
  --url https://api.<dominio>:8710
python3 apps/redemoinho/backend/admin.py verify /caminho/celular.pem
python3 apps/redemoinho/backend/admin.py revoke 4F2A9C11D8E3706B5A1C0D9E8F7A6B5C
```

| comando | o que faz |
|---|---|
| `init` | cria a CA ECDSA P-256, a pasta `0700` e a chave cifrada `0600`; recusa se já existe CA |
| `sign CSR` | valida a assinatura do CSR, mostra subject e SAN antes de assinar, recusa chave de aparelho revogado e emite certificado de 180 dias com `clientAuth`. CSR com CN `redemoinho-admin` só é assinado com `--admin` |
| `approve NONCE --csr CSR` | assina o CSR como `sign` e envia o PEM para `POST /api/enroll/<nonce>/approve` com o certificado de admin; `--url` ou `--config` informam a API |
| `admin` | gera `admin.key`, `admin.csr` e `admin.pem` com CN `redemoinho-admin` e `clientAuth` |
| `revoke SERIE` | grava a série em `revoked.txt`; recusa série que esta CA não emitiu |
| `verify CERT` | confere cadeia, validade e revogação; `--ca` aponta outra CA pública |

Séries são hexadecimal, como o `openssl x509 -serial` imprime. O `verify` aceita
PEM e DER; `sign` também. `--ca-dir` troca a pasta da CA.

## Arquivos

| caminho | conteúdo | permissão |
|---|---|---|
| `~/.config/redemoinho-api/` | raiz da CA | `0700` |
| `ca.key` | chave privada ECDSA P-256, PKCS#8 cifrada pela passphrase | `0600` |
| `ca.pem` | certificado público da CA (raiz de confiança da API) | `0644` |
| `issued/<serie>.pem` | cópia dos certificados emitidos | `0644` |
| `admin.key`, `admin.pem` | chave e certificado de admin | `0600`, `0644` |
| `revoked.txt` | lista local de séries revogadas, uma por linha | `0600` |

A pasta só nasce no `init`. `sign`, `revoke` e `verify` não criam nada.

## Segurança

- A passphrase vem de `getpass`, no terminal. Nunca entra em argv, variável de
  ambiente, log ou arquivo.
- A chave da CA nunca é impressa nem descriptografada em arquivo. O `sign` a
  carrega em memória, assina e descarta.
- `ca.key` com permissão além de `0600` é recusada na leitura.
- CSR com CN `redemoinho-admin` é recusado sem `--admin`, para que nenhum pedido de
  aparelho vire admin por engano. A aprovação pela API exige o certificado de
  admin, que é o segundo fator.
- O subject e a SAN do CSR saem na tela antes da assinatura, depois da
  passphrase (o `sign` não tem confirmação interativa; a conferência é de quem
  roda o comando).
- A revogação é uma lista local de séries. O certificado revogado continua em
  `issued/` para auditoria, e o CSR com a mesma chave é recusado.
- A troca de CA (apagar a pasta e rodar `init` de novo) invalida todos os
  certificados emitidos; a API precisa receber o novo `ca.pem`.

## Testes

```sh
python3 -m pytest -q apps/redemoinho/backend
```

A suíte usa `HOME` temporário, passa a passphrase pelo stdin e confere a cadeia
com `openssl verify` quando o binário existe. O ciclo de aprovação sobe a API de
verdade numa porta efêmera e lê o certificado aprovado de volta. Nada abre no
desktop.
