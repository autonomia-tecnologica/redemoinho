# 7. Caminho container: os passos [normativo]

### Passos de configuração

- Os passos abaixo são o caminho container. Eles não são requisito para usar o AT: sem eles, o que se tem é o caminho hospedado (§6), que também é suportado. "Obrigatório" aqui quer dizer obrigatório para este caminho.

#### a. Criar ambiente container (obrigatório)

- Aqui é a virada principal do ambiente. A pessoa precisa ter o Podman instalado. O **`at-deploy`** verifica se ele existe e, se não existir, oferece as duas saídas: instalar o Podman, ou seguir no caminho hospedado. Ele não instala o Podman sozinho. A partir daí, o **`at-deploy container up`** sobe o WebApp como container de imagem fixada.

- **O ambiente é um segundo artefato, e ele só cuida de serviço em container.** O `at-deploy` cuida do container do WebApp e do Podman que o roda. Ele não instala proxy, não instala provedor de identidade, não configura rede privada e não eleva privilégio para nada disso. O `at-cli` fica com a pasta e com o app: ele lê a mesma Pasta de Trabalho e a serve com a ferramenta de deploy ausente. A fronteira entre os dois é o **estado** da pasta e não uma API — os dois a leem, e a ferramenta de deploy é a que escreve o estado do ambiente (`App/services/`, o pino das imagens) —, e o núcleo compartilhado (paths, `i18n`, files, o motor de tabelas) é uma fonte só e não duas. Por isso o `at-cli` pode prometer, pelo que ele é, que nunca pede permissão de administração: o código que pede não está nele.

- É uma função complexa com muita possibilidade de erro e de falha de segurança. As decisões de segurança que a cercam estão em [Segurança](rules.md#segurança).

- Podman é o escolhido para containers. O WebApp é o serviço que vai para container, e ele escuta na rede desse container (item c).

- **O nome pelo qual o AT é alcançado não é do AT.** O AT não resolve nome, não tem DNS e não sabe o domínio em que está. Quem dá nome e acesso é a rede privada ou o proxy da instância; o AT escuta o endereço que a pasta diz (`webapp_host`, em `127.0.0.1` por padrão).

- **A notificação não tem nome nem porta própria.** Ela é o Web Push do PWA (§7f): a pessoa abre o MESMO `https://<nome>` do site e liga as notificações ali, e o push service do navegador é quem entrega. Não há um segundo nome a resolver nem uma segunda porta a separar.

- **O certificado não é do AT.** O AT não instala CA, não tem fluxo de entrega de certificado e não termina TLS. Quem serve a conexão segura é a infraestrutura da instância: um proxy na frente — um Caddy com forward-auth, por exemplo, é da instância — ou um recurso como o `tailscale serve`, na máquina da pessoa. O `at-deploy` não gerencia a rede privada e não lê o estado dela.

- **O container enxerga a Pasta de Trabalho, montada no mesmo caminho absoluto que ela tem fora.** Esse é o único volume do ambiente: o banco do app grava caminhos absolutos, e sem o mesmo caminho dentro do container toda linha da biblioteca apontaria para lugar nenhum. O container roda o que a pasta é, e nada da máquina além desse volume é alcançável de dentro. A pasta continua sendo a fonte, e o `down` não a toca. **E o AT não conserta a pasta**: um caminho do estado com a forma trocada — um arquivo onde o serviço monta uma pasta, uma pasta onde o AT escreve um arquivo — é uma **RECUSA dita**, com o caminho e o que ele deveria ser, e nunca um conserto silencioso; o caminho pode ser da pessoa, e o AT não mexe no que não é dele. A conferência vem antes de qualquer subida, porque a subida que não pode dar certo não chega a começar.

- **O segredo do portão não é sorteado nem copiado pelo AT.** Quem o escreve é a infraestrutura da instância, em `App/gate`, dentro da Pasta de Trabalho que já está montada. O `at-deploy` só entrega a variável `AT_GATE_FILE`, apontando para esse arquivo quando ele existe, e o WebApp o lê dali (item b). Além da pasta, o `up` entrega ao WebApp as chaves derivadas do próprio WebApp e do cofre — uma por escopo, derivadas da Chave Principal quando a subida a tem —, e a Chave Principal em si nunca entra no container.

#### b. Identidade vinda de fora (obrigatório)

- **O AT não instala nem sobe provedor de identidade.** Ele tem autenticador próprio — Forms e Basic, com a credencial hasheada na linha do ator —, e, quando a identidade chega de fora, ela vem da infraestrutura da instância: um proxy na frente do AT que já provou a pessoa, por OIDC, por forward-auth ou pelo meio que a instância escolher. Um provedor como o Authelia, com forward-auth, por exemplo, é da instância. O AT entra atrás dele como mais um app, e não como exceção.

- **O que o AT lê dessa identidade é o cabeçalho de quem chega**: o nome em `Remote-User`, e os grupos, o nome e o endereço de correio em `Remote-Groups`, `Remote-Name` e `Remote-Email`. Uma identidade só vale com o cabeçalho `X-AT-Gate` certo: o proxy o põe em toda requisição que carrega identidade, e o AT o confere contra o segredo do portão. Sem ele, o nome é um cabeçalho que alguém escreveu, e é recusado.

- **O segredo do portão é só LIDO.** Ele vem de `AT_GATE_FILE` (um caminho) quando o ambiente entrega uma cópia, ou do arquivo `App/gate` da Pasta de Trabalho. O AT não o desenha, não o escreve e não o rotaciona. **Falha fechado**: sem o arquivo, ou com ele vazio, não há segredo, e o AT recusa a identidade que o cabeçalho diz trazer — e a recusa é dita, não silenciosa.

- **O nome que chega é procurado entre os atores da própria pasta.** Quem é ator é do AT (§4): a identidade de fora prova a pessoa, e a linha do ator diz o papel dela. Uma pessoa sem linha de ator não entra por identidade nenhuma. O AT não guarda nem escreve a credencial que o proxy prova — essa é da instância.

#### c. Instalar WebApp como container (obrigatório)

- O WebApp, principal forma de usar o AT, é instalado como um container. Visa diminuir o raio de explosão em uma aplicação web comprometida.

- **O WebApp responde na rede do container, e o proxy da instância o alcança pelo nome.** Isto é medido e não preferência: um app escutando no laço do próprio container não é alcançado por ninguém — a porta publicada entrega no endereço de rede do container e não encontra nada lá, e o proxy é outro container, cujo `127.0.0.1` é ele mesmo. Então o app escuta nos endereços do container, e o que impede isso de ser uma exposição é o segredo do portão (item b): quem o alcança sem trazer o segredo leva `403`.

- **A rede do ambiente é uma, e o que decide o lugar de um serviço nela é com quem ele precisa falar.** O `127.0.0.1` de um container é ele mesmo e mais ninguém, e duas redes não se alcançam de forma alguma — medido, não há rota nem nome. Por isso o proxy da instância e o WebApp precisam estar na rede que os dois dividem, e essa rede é da instância.

- **A porta do WebApp é a que o AT serve por padrão, e ela não é publicada pelo AT.** Expor move o endereço que a pessoa alcança, nunca o que o WebApp escuta — e quem o alcança é o proxy, na rede que os dois dividem, ou ninguém.

#### d. Corretor ortográfico e gramatical (processo do AT)

- O padrão do AT para correção de textos é LanguageTool, hoje a ferramenta que cumpre o serviço `spelling-checker` (§4). Ela serve para sublinhar os erros na tela de edição e para a correção de texto do chat. Bem útil.
- **A correção do chat é só caixa e acento.** Ao criar por frase, o texto de prosa recebe a maiúscula inicial e, com o serviço no ar, só os achados de sugestão única que são a mesma palavra sem caixa e sem acento (`nao` → `não`). Palavra trocada, sugestão múltipla, sigla e nome já em maiúscula ficam como escritos; serviço fora do ar, o texto segue só com a maiúscula. No editor ainda não há autocorreção.

- **Não é container, nem neste caminho.** O corretor é um processo que o próprio AT sobe, como o gitleaks: o `at-cli webapp` o desempacota em `App/services/spelling-checker/`, o sobe em `127.0.0.1` numa porta que ele escolhe e lembra enquanto o corretor vive, e o derruba quando o WebApp cai. Vale nos dois caminhos, e o `at-deploy` não o orquestra.

- **Vendorizado com JRE mínimo.** O que viaja é um tarball só, montado por `python3 -m release.spelling_checker`: um JRE cortado com `jlink` (Temurin 21) e o servidor do LanguageTool 6.6, só com inglês e português. As duas origens têm o `sha256` pinado em `at/vendor/spelling-checker/manifest.json`, e o AT recusa desempacotar um tarball que não bata com o pino do manifesto. O tarball não é versionado: `python3 -m release.fetch` o monta (chamando esse mesmo gerador) quando falta, e o `release.build` o exige antes de empacotar. O corretor roda sem rede: um servidor local, sem tabelas de sequências de palavras e sem envio de nada. O preço é o tamanho: o tarball tem uns 105 MB (o release cresce isso) e ocupa uns 160 MB desempacotado na Pasta de Trabalho.

- **Aquecido na subida.** O LanguageTool só carrega as regras de um idioma na primeira consulta (segundos); por isso, depois de subir o corretor, o WebApp manda em segundo plano uma consulta à toa por idioma suportado, e a primeira correção do chat não paga isso. O aquecimento nunca trava a subida, nunca escreve nada e falha em silêncio.

- **Indisponível nunca derruba nada.** Sem tarball para a plataforma, com um que não bate com o pino, ou com um processo que não sobe, o AT segue e diz uma linha; quem pergunta ao corretor recebe "indisponível". Hoje o tarball existe só para Linux x64; em Windows e macOS o corretor fica indisponível ([paths](paths.md)).

- Este é o corretor do **texto da pessoa**, em tempo de execução. O corretor dos documentos do repositório é outro, e é ferramenta de desenvolvimento ([derivation §2](derivation.md)).

#### e. Rede privada (fora do AT)

- O AT não instala, não configura e não lê a rede privada. Aqui ela é relevante, pois permite que múltiplos dispositivos conversem entre si: se o WebApp roda na sua máquina pessoal, a rede privada o deixa acessível, com segurança, do seu celular, em qualquer lugar. Aqui estou utilizando Tailscale. É proprietário, mas evita que seja necessário um servidor na nuvem. Suporte a Headscale no futuro. A escolha é da instância, e o AT só diz o endereço que escuta.

#### f. Notificação: o Web Push do PWA (sem container)

- **O notificador não é um serviço do ambiente: é o Web Push do próprio PWA.** A notificação do AT é a do navegador — o service worker do PWA se inscreve no *push service* (o FCM no Chrome/Android, o Mozilla no Firefox), e o sistema operacional desenha o aviso. Não há container a instalar, conta a criar, tópico a configurar nem segunda porta a separar.

- **Quem cumpre o serviço `notifier` (§4) é `at/core/push.py`**, dentro do `at-cli` que serve o WebApp, nos DOIS caminhos. Ele sorteia o par **VAPID** (P-256) na pasta — `App/services/push/` —, guarda as inscrições que os navegadores mandam, e cifra cada aviso por `aes128gcm` (RFC 8291) com o JWT `ES256` (RFC 8292) na entrega ao push service. O par privado nunca sai da pasta; do lado da página viaja só a chave PÚBLICA.

- **A página nunca segura segredo.** Para se inscrever ela pede a chave pública (`/api/push/key`) e devolve a inscrição (`/api/push/subscribe`); os avisos que ela lista vêm por dentro, da rota que o `notifier:read` cobre (§4), e nunca de uma credencial que o navegador guarde.

- **O celular não alcança porta nenhuma além da 443.** Ele abre o mesmo `https://<nome>` do site, instala o PWA e liga as notificações em Configurações; daí em diante quem fala com ele é o push service do próprio navegador. A única porta que sai da máquina é a do site.

- **A entrega é de melhor esforço.** Um aviso que não saiu não é uma exceção que a rodada do relógio tenha de sobreviver por nome; a inscrição que o push service aposentou (`404`/`410`) é descartada em vez de insistida, e o aviso se repete na próxima passada.
