# Entrada do Redemoinho

Análise da entrada do aplicativo Redemoinho: o que acontece hoje, por que não há SSO, as opções de
autenticação e o onboarding aprovado. A decisão é a opção B, inscrição do aparelho primeiro e
biometria explicada e obrigatória no fim; o fluxo está implementado em `EntryState.java` e
`MainActivity.java`. O contrato do app e da API continua em [`redemoinho.md`](redemoinho.md) e em
[`docs/ansible/vps/host/api.md`](../ansible/vps/host/api.md).

## 1. Comportamento implementado

### Ordem da abertura

`MainActivity.onCreate` monta a casca, a tela de entrada e a tela de bloqueio, e chama
`applyEntryState`. Nenhum `BiometricPrompt` abre antes de o estado estar claro. A máquina em
`EntryState.java` decide o estado a partir do certificado, da biometria, do pedido selado no `Vault`
e da marca de revogação.

Sem certificado, a tela de entrada explica a inscrição e oferece **Inscrever este aparelho**. O
secundário **Abrir Apps** entra na aba Apps, que não usa o certificado do aparelho. Início e Alertas
explicam por que dependem dele e levam ao enrollment.

Com certificado e sem biometria, a tela de entrada explica que a biometria destrava o app e que a
chave do aparelho só assina depois dela; o botão **Ativar biometria** abre o `BiometricPrompt` com
título próprio. Sem biometria cadastrada, o botão vai às configurações do sistema; sem leitor, a tela
diz que o Redemoinho não abre e mantém o vigia. Depois do primeiro desbloqueio, `gate_ready` fica no
`Vault` e o gate abre as próximas entradas; a tela de bloqueio tem uma linha de motivo e o botão
**Desbloquear**.

### Gate e chaves

| alias | papel | biometria |
|---|---|---|
| `redemoinho-gate` | destrava a interface; assina o desafio fixo `redemoinho-unlock-v1` dentro do `CryptoObject` | `setUserAuthenticationRequired(true)`, `AUTH_BIOMETRIC_STRONG`, por operação |
| `redemoinho-device` | assina o handshake mTLS com o certificado emitido no enrollment | não; o handshake TLS assina fora do callback da biometria |

A assinatura do gate é produzida e descartada: o servidor não a verifica. O que o gate prova é
local, que alguém confirmou a biometria naquele aparelho. A autorização da API continua sendo só o
certificado de aparelho (mTLS), como em `sec-067` e `sec-071`. O `Identity` usa
`setInvalidatedByBiometricEnrollment(false)`, então cadastrar uma biometria nova não invalida a
chave do gate. Quando o bloqueio seguro do aparelho é redefinido ou a autenticação forte deixa de
existir, o `catch` de `KeyPermanentlyInvalidatedException` apaga e recria a chave sozinho; sem
biometria, porém, o app não chega a esse ponto porque `canAuthenticate` falha antes.

Observação: `sec-069` e `arch-134` descrevem a chave do aparelho como presa à biometria. O código
faz o contrário, e `redemoinho.md` já documenta a separação: a chave que vai ao servidor não pode exigir
`BiometricPrompt` por operação porque o handshake assina fora do callback. Ou o texto canônico
descreve a chave do gate, ou a decisão precisa reconhecer a separação. Isso não muda o resultado
prático, mas muda o que a biometria prova.

### O que acontece em cada falha

| situação | estado | o que o app faz |
|---|---|---|
| certificado ausente | `NO_CERTIFICATE` | explica a inscrição, oferece **Inscrever este aparelho** e **Abrir Apps**; Início e Alertas explicam a dependência |
| pedido gerado, aguardando o desktop | `PENDING` | **Ver pedido** retoma a tela de enrollment e a consulta de 10 s |
| API fora, sem Tailscale ou API não aplicada | `REQUEST_ERROR` | diz o que conferir e oferece **Tentar de novo** |
| certificado aprovado, biometria ainda não ativa | `APPROVED_NEEDS_BIOMETRIC` | explica o papel da biometria e oferece **Ativar biometria** |
| aparelho sem biometria cadastrada | `NO_BIOMETRIC` | explica e oferece **Abrir configurações** |
| aparelho sem hardware biométrico | `NO_HARDWARE` | diz que o Redemoinho não abre e oferece **Só receber alertas**; o vigia continua |
| pessoa cancela o prompt | mesmo estado | volta com o motivo e a mesma ação; não perde dado |
| bloqueio seguro redefinido ou biometrias removidas | `NO_BIOMETRIC` ou `APPROVED_NEEDS_BIOMETRIC` | `gateSignature` recria a chave quando houver biometria; sem cadastro, abre Configurações |
| certificado vencendo | `EXPIRING` | a tela de bloqueio avisa os dias restantes e oferece **Renovar** |
| certificado vencido | `EXPIRED` | explica e oferece **Renovar** |
| certificado revogado (401 com certificado) | `REVOKED` | **Inscrever de novo** limpa a chave e o pedido e volta ao enrollment |
| API fora com certificado | erro na aba | Início e Alertas mostram o erro e mantêm **Atualizar** |

A permissão de notificação não sai mais na abertura. Ela é pedida quando o app fica pronto ou no
estado sem leitor, que é quando os alertas passam a importar.

### O que a aba Apps faz

A aba Apps abre o portal da casa numa WebView presa ao host configurado. Ela **não** exige
certificado de aparelho (o portal identifica a tailnet pelo IP de origem), então abre a partir do
estado sem certificado. Ela não fura o onboarding de quem já tem certificado: depois da inscrição, a
biometria é obrigatória antes de o app ficar pronto. Com o app pronto, Apps passa pelo mesmo gate das
outras abas.

## 2. Autenticação: por que não aparece SSO

O modelo do Redemoinho é certificado de aparelho. O celular gera o par no Keystore, manda um CSR
PKCS#10 com nonce de uso único, o desktop aprova e assina o X.509 com a CA local, e a API só verifica
cadeia, validade e revogação (`sec-068`). A aprovação do desktop é o segundo fator. Toda leitura é
mTLS; o enrollment é a única rota sem certificado, e o nonce é a capacidade.

Não há SSO no APK porque:

- a API do Redemoinho não fica atrás do Authelia e não valida token OIDC; ela valida o certificado no
  handshake TLS;
- o portal de apps também não usa Authelia: o Caddy da VPS repassa o IP da tailnet num header e o
  front filtra por ele;
- o app antigo `alertas.apk` usava OIDC com PKCE pelo navegador e um cliente `alerts-app` no
  Authelia, com a ponte `/oauth2/app/alerts` no Caddy para transformar o `form_post` em 303. Esse
  cliente e essa ponte ainda existem, mas o Redemoinho não os usa. É por isso que a pessoa não vê login
  nenhum: a autenticação que sobrou é o certificado do aparelho, e a biometria é uma trava local da
  interface.

Resumindo o que cada coisa prova:

| etapa | prova | a quem |
|---|---|---|
| inscrição com CSR e aprovação no desktop | posse da chave do aparelho e aprovação humana no desktop | ao servidor, no momento da emissão |
| mTLS em cada requisição | posse contínua da chave e cadeia válida | ao servidor, em cada leitura |
| `BiometricPrompt` | presença humana no aparelho | só ao app; não vai para o servidor |
| SSO OIDC, se adotado | conta Authelia (um fator, sec-207) | ao Authelia; à API só se ela validar o token |

### Opções reais

| opção | o que prova | o que fica exposto | custo | veredito |
|---|---|---|---|---|
| **A. SSO do Authelia antes da biometria** (navegador com OIDC PKCE e volta por deep link), depois mTLS e biometria | conta Authelia (um fator, sec-207), aparelho e presença local | token e refresh no aparelho; cliente OIDC novo; ponte de retorno no Caddy; se a API não validar o token, o SSO é só cosmético e um APK alterado o ignora; se validar, a API ganha uma segunda forma de autenticação e uma dependência do Authelia | alto | não agora |
| **B. Inscrição do aparelho primeiro, biometria explicada e obrigatória no fim** | posse da chave, aprovação no desktop e presença local, cada uma na sua camada | quem tiver o aparelho desbloqueado e a biometria cadastrada abre o app; revogação não é detectada localmente | médio, só UI e estados; nenhuma rota nova, no máximo um motivo de erro estável para separar revogação de outra falha | **recomendada** |
| **C. Biometria primeiro, com "pular" temporário e inscrição depois** | presença local apenas | a aba Apps e o portal ficam abertos para quem tiver o aparelho, antes de qualquer vínculo; o enrollment continua escondido atrás do gate | baixo | não |
| **D. Inscrição sem biometria, biometria opcional** | só o certificado | a interface não tem trava local; contraria `arch-134` para o que é mais sensível | baixo | não |
| **E. Só OIDC, sem mTLS** | conta Authelia | quebra `sec-067` e `sec-068`: o certificado de aparelho e a aprovação do desktop deixam de ser a identidade | alto | não |

A opção A é tecnicamente compatível com o mTLS, no sentido de que as duas camadas podem coexistir.
O problema é o valor: como a API já identifica o aparelho e o desktop já diz a qual admin ele
pertence (`sec-071`), o SSO só acrescenta uma conta humana se a API passar a validar o token. Sem
isso, ele vira uma tela de login que qualquer cliente modificado ignora. Se um dia houver mais de
uma pessoa por aparelho, ou necessidade de atribuição por pessoa, o caminho é uma decisão própria:
incluir o `sub` do Authelia no certificado ou autorizar um token na API, não colocar o SSO na frente
da biometria só para explicar a entrada.

## 3. Onboarding implementado

Princípios: nada de prompt antes de o estado estar claro; cada tela explica o que vai acontecer
antes do diálogo do sistema; a biometria é a última etapa e tem motivo visível; todo estado de falha
tem uma ação; a exceção do vigia (`arch-134`, item 409) continua valendo. A máquina é
`EntryState.java`, Java puro sem Android, coberta pela sonda `tests/apps/redemoinho/java/EntryStateProbe.java`.

### Estados

| estado | quando | o que a pessoa vê | ação |
|---|---|---|---|
| `checking` | abertura | "Conferindo este aparelho…" | nenhuma; resolve sozinho |
| `no-certificate` | sem certificado | "O Redemoinho não usa senha. O certificado deste aparelho é a identidade, e a inscrição é aprovada no desktop." | **Inscrever este aparelho**; secundário **Abrir Apps** |
| `requesting` | gerando CSR e postando | "Gerando a chave no aparelho e falando com a API…" | nenhuma; erro volta para `request-error` |
| `pending` | pedido aceito, aguardando desktop | "Aprove este aparelho no desktop. O app confere sozinho a cada 10 segundos." | **Ver pedido** |
| `approved-needs-biometric` | certificado instalado, gate ainda sem biometria | "Agora proteja o app: a biometria destrava esta tela e a chave do aparelho só assina depois dela. A biometria não vai para o servidor." | **Ativar biometria** |
| `ready` | biometria ativa | "Tudo pronto. O app pede biometria ao abrir; os alertas chegam com ele fechado." | **Abrir o Redemoinho** |
| `expiring` | certificado a 7 dias ou menos do fim | "O certificado deste aparelho vence em N dias. Renove para não perder o acesso." | **Renovar** |
| `expired` | certificado vencido | "O certificado venceu. O Redemoinho não abre até renovar." | **Renovar** |
| `revoked` | API responde 401 de revogação ou o desktop recusa | "O desktop revogou este aparelho. Inscreva de novo ou fale com o admin." | **Inscrever de novo** |
| `request-error` | API fora do ar, sem Tailscale ou API não aplicada | "Sem resposta da API do Redemoinho. Confira o Tailscale e se a API está no ar." | **Tentar de novo** |
| `no-biometric` | sem biometria cadastrada | "Este aparelho não tem biometria cadastrada. Cadastre em Configurações e volte." | **Abrir configurações** |
| `no-hardware` | sem leitor biométrico | "Este aparelho não tem leitor biométrico. O Redemoinho não abre aqui; os alertas continuam chegando." | **Só receber alertas** |

### Fluxo

1. **Primeiro uso, sem certificado.** A tela inicial é a explicação, não o `BiometricPrompt`. Ela
   diz que não há senha, que o certificado é a identidade e que a aprovação é no desktop. O botão
   principal é **Inscrever este aparelho**. O secundário **Abrir Apps** entra na aba Apps, que não
   usa o certificado; Início e Alertas explicam a dependência e levam ao enrollment.
2. **Pedido.** O app gera a chave e o CSR, mostra o nonce curto e o botão de copiar. O texto diz
   para levar o código ao desktop e aprovar. A tela confere a cada 10 s.
3. **Aprovação.** Instalado o certificado, o app não abre o Redemoinho ainda: mostra a etapa da
   biometria. "A biometria destrava esta tela; a chave do aparelho só assina depois dela. A
   biometria não vai para o servidor." Só então o `BiometricPrompt` aparece, com título
   **Proteja o Redemoinho** e subtítulo **Confirme para criar a chave de desbloqueio**.
4. **Sem biometria.** Se `canAuthenticate` devolver `NONE_ENROLLED`, o app explica e oferece
   `Settings.ACTION_BIOMETRIC_ENROLL` (ou a tela de segurança do sistema). Se não houver hardware,
   explica e mantém o vigia, sem prometer uma tela que o aparelho não abre.
5. **Pronto.** A tela final diz o que muda no dia a dia: biometria na abertura, alertas sem abrir o
   app. O app grava `gate_ready` no `Vault` e só então vira pronto.
6. **Abertura seguinte.** A tela de bloqueio tem uma linha de motivo: "A chave deste aparelho só
   assina depois da biometria." Cancelar volta para a mesma tela, com o botão de tentar de novo;
   não é um beco sem saída.
7. **Renovação, vencimento e revogação.** Cada um é um estado próprio, com ação própria. A
   renovação usa a mesma chave do aparelho e um certificado novo; a revogação pede nova inscrição
   ou contato com o admin. O vencimento a 7 dias avisa na tela de bloqueio e oferece **Renovar**.
8. **Notificação.** O pedido de permissão sai quando o app fica pronto ou no estado sem leitor, com
   o motivo na tela. Não sai na abertura.

### O que cada etapa prova

| etapa | o que fica provado | o que não fica |
|---|---|---|
| inscrição e aprovação no desktop | a chave deste aparelho foi aceita por uma pessoa no desktop | que a pessoa que abriu o app agora é a mesma |
| mTLS em cada leitura | este aparelho tem a chave privada e a cadeia válida | que a tela está desbloqueada |
| biometria no fim | alguém presente no aparelho destravou a interface | identidade perante o servidor |
| vigia sem biometria | o aparelho inscrito leu o histórico e notificou | que alguém abriu o app |

## 4. Alertas que não sobem

O caminho é: certificado instalado, confiança TLS correta (CA embarcada no build ou confiança do
sistema), API aplicada e alcançável pela tailnet, `GET /api/alerts` respondendo 200, permissão de
notificação concedida, canal criado, `JobScheduler` rodando de 15 em 15 min, e `BootReceiver` depois
do boot. O `WatchJob` agenda mesmo sem certificado, mas `check()` retorna em silêncio quando
`identity.enrolled()` é falso. Na primeira leitura, `AlertWatch` marca o histórico existente como
visto e não notifica nada; a partir da segunda, notifica só os ids novos. Isso pode parecer "não
subiu" na primeira rodada.

Este documento não repete o diagnóstico do item 471. O que depende dele: saber em qual das etapas
acima o aparelho para (certificado, API aplicada, DNS, CA ou permissão). Sem essa resposta, o
onboarding consegue mostrar o estado, mas a validação no A17 continua bloqueada.

## 5. Decisões resolvidas e pendências

1. **Ordem da entrada:** opção B aprovada e implementada. SSO fica fora agora.
2. **Sem biometria:** o app não abre e mantém só o vigia, coerente com 409. É o estado
   `NO_HARDWARE`, com a ação **Só receber alertas**.
3. **SSO:** fora do APK. OIDC continua decisão futura se a API passar a validar token.
4. **Vínculo da biometria:** em aberto. O código mantém
   `setInvalidatedByBiometricEnrollment(false)`, e o app se recupera sozinho quando o bloqueio
   seguro é redefinido. Invalidar a chave do gate a cada biometria nova é mais restritivo e ainda
   não foi decidido.
5. **Texto canônico:** em aberto. `sec-069` e `arch-134` falam da chave do aparelho como presa à
   biometria; o código separa `redemoinho-gate` (biométrica) de `redemoinho-device` (mTLS). Falta corrigir
   o texto ou registrar a separação como decisão.

## Validação

`python3 -m pytest -q tests/apps/shared` passou com 57 testes e 137 subtestes. A sonda nova
`EntryStateProbe` cobre os 12 estados e suas ações. Os testes de manifesto e de gate leem
`AndroidManifest.xml`, `Gate.java`, `Identity.java` e `MainActivity.java`. `python3 -I
apps/redemoinho/build.py` compilou o APK com rc 0. A validação no aparelho A17 continua sendo da pessoa e
depende do item 471.
