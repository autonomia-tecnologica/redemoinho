# painel-enroll

CA local do painel no desktop. O celular gera a própria chave e um CSR PKCS#10;
este script confere o CSR e emite o certificado X.509 de 180 dias que a API do
painel aceita (). A API não emite certificado: ela só verifica cadeia,
validade e revogação contra a CA pública.

## Fluxo do desktop

1. `init` uma única vez, digitando a passphrase da CA. A CA nasce em
   `~/.config/painel/` com chave cifrada em `ca.key`.
2. O celular mostra o CSR (PEM ou DER). Salve num arquivo, por exemplo
   `celular.csr`.
3. `sign celular.csr` no desktop. A passphrase é pedida no terminal. O
   certificado sai em `~/.config/painel/issued/<serie>.pem` e o caminho é
   impresso para levar ao celular.
4. `verify <certificado>.pem` para conferir a cadeia, a validade e a revogação
   antes de instalar o certificado no aparelho.
5. `revoke <serie>` quando o aparelho se perder ou for trocado. A série é a que
   o `sign` (ou o `openssl x509 -serial`) imprime.

O certificado é emitido para a chave que veio no CSR. O aparelho precisa gerar
uma chave nova se a antiga for revogada: o `sign` recusa qualquer CSR cuja chave
case com um certificado revogado.

## Comandos

```sh
python3 tools/painel-enroll/painel_enroll.py init
python3 tools/painel-enroll/painel_enroll.py sign celular.csr
python3 tools/painel-enroll/painel_enroll.py sign celular.csr --out /caminho/celular.pem
python3 tools/painel-enroll/painel_enroll.py verify /caminho/celular.pem
python3 tools/painel-enroll/painel_enroll.py revoke 4F2A9C11D8E3706B5A1C0D9E8F7A6B5C
```

| comando | o que faz |
|---|---|
| `init` | cria a CA ECDSA P-256, a pasta `0700` e a chave cifrada `0600`; recusa se já existe CA |
| `sign CSR` | valida a assinatura do CSR, mostra subject e SAN antes de assinar, recusa chave de aparelho revogado e emite certificado de 180 dias com `clientAuth`. CSR com CN `painel-admin` só é assinado com `--admin` |
| `revoke SERIE` | grava a série em `revoked.txt`; recusa série que esta CA não emitiu |
| `verify CERT` | confere cadeia, validade e revogação; `--ca` aponta outra CA pública |

Séries são hexadecimal, como o `openssl x509 -serial` imprime. O `verify` aceita
PEM e DER; `sign` também.

## Arquivos

| caminho | conteúdo | permissão |
|---|---|---|
| `~/.config/painel/` | raiz da CA | `0700` |
| `ca.key` | chave privada ECDSA P-256, PKCS#8 cifrada pela passphrase | `0600` |
| `ca.pem` | certificado público da CA (raiz de confiança da API) | `0644` |
| `issued/<serie>.pem` | cópia dos certificados emitidos | `0644` |
| `revoked.txt` | lista local de séries revogadas, uma por linha | `0600` |

A pasta só nasce no `init`. `sign`, `revoke` e `verify` não criam nada.

## Segurança

- A passphrase vem de `getpass`, no terminal. Nunca entra em argv, variável de
  ambiente, log ou arquivo.
- A chave da CA nunca é impressa nem descriptografada em arquivo. O `sign` a
  carrega em memória, assina e descarta.
- `ca.key` com permissão além de `0600` é recusada na leitura.
- CSR com CN `painel-admin` é recusado sem `--admin`, para que nenhum pedido de
  aparelho vire admin por engano. O `--admin` só entra no certificado de admin do desktop.
- O subject e a SAN do CSR saem na tela antes da assinatura, mas depois da passphrase
  (o `sign` não tem confirmação interativa; a conferência é de quem roda o comando).
- A revogação é uma lista local de séries. O certificado revogado continua em
  `issued/` para auditoria, e o CSR com a mesma chave é recusado.
- A troca de CA (apagar a pasta e rodar `init` de novo) invalida todos os
  certificados emitidos; a API precisa receber o novo `ca.pem`.

## Testes

```sh
python3 -m unittest discover -s tools/painel-enroll/tests
```

A suíte usa `HOME` temporário, passa a passphrase pelo stdin e confere a cadeia
com `openssl verify` quando o binário existe. Nada abre no desktop.
