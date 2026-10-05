# 7. Caminho container: os passos [normativo]

### Passos de configuração

- Os passos abaixo são o caminho container. Eles não são requisito para usar o AT: sem eles, o que se tem é o caminho hospedado (§6), que também é suportado. "Obrigatório" aqui quer dizer obrigatório para este caminho.

#### a. Criar ambiente container (obrigatório)

- Aqui é a virada principal do ambiente. A pessoa precisa ter o Podman instalado. O **`at-deploy`** verifica se ele existe e, se não existir, oferece as duas saídas: instalar o Podman, ou seguir no caminho hospedado. Ele não instala o Podman sozinho. A partir daí, o **`at-deploy` orquestra o ambiente e os serviços**, que sobem como containers de imagens fixadas.

- **O ambiente é um segundo artefato.** O §7 inteiro — o Podman, a VPN, os containers do portão, o Caddy da borda, a virada entre os dois caminhos e a única elevação do produto — mora no `at-deploy`, e o `at-cli` fica com a pasta e com o app: ele lê a mesma Pasta de Trabalho e a serve com a ferramenta de deploy ausente, recusando o Forms no caminho container e fechando quando o portão cai. A fronteira entre os dois é o **estado** da pasta e não uma API — os dois a leem, e a ferramenta de deploy é a que escreve o estado do ambiente (`App/services/`, os pinos, o segredo do portão) —, e o núcleo compartilhado (paths, `i18n`, files, o motor de tabelas) é uma fonte só e não duas. É por isso que o `at-cli` pode prometer, pelo que ele é, que nunca pede permissão de administração: o código que pede não está nele.

- É uma função complexa com muita possibilidade de erro e de falha de segurança. As decisões de segurança que a cercam estão em [Segurança](rules.md#segurança).

- Podman é o escolhido para containers. O Caddy é o primeiro serviço: a borda que publica o AT, agora em container, pelo isolamento.

- **O site é um NOME, e quem o resolve é a rede privada — não um DNS do ambiente.** O ambiente não tem `dnsmasq` nem domínio próprio (`at.local` morreu em TASK-187). Com uma rede privada de pé (§7e), o nome é o que ela dá à máquina (`vpn.name`, hoje o nome MagicDNS do Tailscale, ex. `host.example-tailnet.ts.net`), que o próprio agente da rede já resolve para todo dispositivo dela — a resolução que o ambiente construía para si e não precisa mais. Sem rede privada nenhuma, o nome é `at.localhost`, que todo navegador resolve para o laço sozinho, sem DNS por trás. Um nome, e não o laço, por duas medidas: o portão recusa um domínio de cookie sem ponto que não seja um IP, e o TLS precisa de um nome para o SNI — um cliente que se liga a um ENDEREÇO não manda nenhum, e a borda responde o handshake com erro porque não tem certificado que possa servir.

- **A notificação não tem nome nem porta própria.** Ela é o Web Push do PWA (§7f): a pessoa abre o MESMO `https://<nome>` do site e liga as notificações ali, e o push service do navegador é quem entrega. Não há um segundo nome a resolver nem uma segunda porta a separar — a regra de acesso do provedor nomeia o site, e é só essa que existe.

- **O certificado válido não é do AT: ele vem do `tailscale serve`, na máquina da pessoa.** O AT não instala CA nenhuma e não tem mais um fluxo de entrega de certificado (o comando `at-deploy ca install` morreu junto com `cert.at.local`, e com ele o `at_deploy/trust.py`). O Caddy continua com `tls internal` — é a borda que serve o nome —, e por cima dele a pessoa roda `tailscale serve`, um recurso do próprio Tailscale que emite um certificado Let's Encrypt válido para o nome MagicDNS da máquina e faz proxy para o Caddy. O `at-deploy` **nunca gerencia a VPN**: ele só LÊ o endereço e o nome (`ip -4`, `status --json`, §7e), e quem sobe o `tailscale serve` é a pessoa.

- **O container não lê a pasta: ele lê um diretório de execução fora dela.** O `up` materializa o que cada serviço lê num diretório de execução — o diretório de execução do usuário na máquina quando ele existe, o temporário do sistema quando não —, **fora da Pasta de Trabalho**, e o `--volume` de cada serviço aponta para lá. **A pasta de estado continua sendo a fonte**: o diretório de execução é a cópia que serve a subida, e ele morre com o ambiente — o `down` o apaga —, porque o que a pasta guarda é o que a cópia de segurança leva. O nome dele carrega o id da pasta, e nunca o nome dela: dois ambientes na mesma máquina não se cruzam, e o nome da pasta de ninguém aparece num diretório compartilhado. **O que o container ENCHE não sai da pasta**: o `data` do provedor e o `storage` do Caddy, onde a CA e os certificados moram, continuam dentro dela, que é a que sobrevive ao container. **E o AT não conserta a pasta**: um caminho do estado com a forma trocada — um arquivo onde o serviço monta uma pasta, uma pasta onde o AT escreve um arquivo — é uma **RECUSA dita**, com o caminho e o que ele deveria ser, e nunca um conserto silencioso; o caminho pode ser da pessoa, e o AT não mexe no que não é dele. A conferência vem antes da Chave Principal e da elevação, porque a subida que não pode dar certo não chega a pedir nada.

- **É esta estrada que responde como um arquivo selado volta a ser lido sem a Chave Principal no processo (§4).** Quem abre o envelope é o `up`, uma vez, com a Chave Principal digitada na subida, e o que o container monta é a cópia clara. Os leitores do caminho container são três, e cada um recebe o que precisa de um lugar nomeado: **o Caddy**, que lê o `Caddyfile` — e o segredo do portão dentro dele — na cópia do serviço dele; **o provedor**, que lê o `configuration.yml` e os três segredos que ele carrega na cópia dele, e que escreve as notificações dele num ARQUIVO da pasta de estado, onde elas sobrevivem ao container; e **o WebApp**, que alcança o segredo do portão pela montagem da pasta inteira que ele já tem (§7c) — e essa montagem é a da pasta —, recebendo por isso a cópia clara do portão numa montagem própria, com o ambiente dizendo onde ela está. **Nenhum processo de dentro do container abre o cofre**: quem o abre é quem sobe o ambiente.

- **O que o AT SORTEIA vai selado pela Chave Principal, e o container lê a cópia aberta.** O `up` pede a Chave Principal uma vez — §4: digitar quando o AT sobe é a nota `S` —, e ela é quem sela os valores que o ambiente sorteia: o segredo do portão, **do Caddy**, embutido no Caddyfile que ele lê do diretório de execução; e os três do provedor (`session`, `encryption` e `jwt`), que são dele. **O escopo da chave derivada é o nome do serviço dono do valor** (§4: uma por serviço ou finalidade), e ele vem da Chave Principal e de mais nada, a cada subida. A pasta guarda o ENVELOPE e o diretório de execução recebe o valor ABERTO: nem o `Caddyfile`, nem o `configuration.yml`, nem arquivo nenhum da pasta se lê sem a Chave Principal. **Sem ela o ambiente não sobe, e diz por quê**: sem terminal não se pergunta, e uma Chave Principal que não abre o que a pasta guarda não monta nada — o que não se abriu não se usa. **A Chave Principal é pedida quando há o que abrir, o que selar ou o que migrar**, e uma pasta que nasceu antes do selo — os valores que o AT sorteia escritos **em claro**, e nenhum envelope — é **MIGRADA** na primeira subida depois da troca: o `up` a pede, **re-sorteia** cada valor em claro e o sela. Selar sem rotacionar não bastaria: o `.gitignore` da pasta mantém os valores fora do git, mas não impede uma cópia, e um valor que já esteve no disco não volta a ser segredo por ser selado depois — quem tiver uma cópia antiga fica com o valor morto, que é o que a rotação compra. **O preço da rotação, dito**: tornar o `encryption` do provedor outro torna **ILEGÍVEL** tudo o que ele já cifrou; o `session` derruba as sessões abertas; o `jwt` invalida os tokens já emitidos; e o portão novo só vale quando o Caddy e o WebApp sobem juntos com ele — o que a própria subida faz. **E o reinício do provedor também a pede** (`at-deploy credential`), porque ele reescreve o `configuration.yml` e monta o diretório de execução de novo.

- **O que o container ENCHE fica FORA do alcance do cofre, e isso é uma decisão com preço declarado.** O `storage` do Caddy — a CA local e os certificados emitidos contra ela, com a chave privada de cada um — não é sorteado pelo AT: quem o escreve é o próprio Caddy, enquanto está de pé, na cadência da renovação dele, e nenhuma subida passa por ali para selá-lo. E a Chave Principal não chega lá dentro: esta seção diz que nenhum processo de dentro do container abre o cofre, e uma chave que o Caddy precisasse para cifrar o que ele mesmo escreve seria DELE e moraria ao lado do que ela cifra — na pasta que a cópia leva —, e uma chave guardada junto do próprio texto cifrado não compra nada. Sem um selo que o alcance, este objeto **não se sela: ele se declara**. **O preço, dito**: uma cópia da pasta carrega a chave privada da CA, e com ela qualquer um emite um certificado que o AT confia — a promessa do backup comprada ao contrário. **O mesmo vale para as outras pastas que o container enche** — o `data` do provedor —, e pelo mesmo motivo. O que o AT faz com o que ele não escreveu é o que a pasta já prometia: não escreve, não sela, não move, e não o tira da pasta de estado.

#### b. Instalar provedor de identidade como container (obrigatório)

- O AT tem autenticador próprio, e no caminho container ele é o portão: um provedor de identidade externo, aqui o Authelia, à frente de tudo. Ele fica responsável pela autenticação de todos os serviços existentes aqui, e o AT entra como mais um app — não como exceção.

- O Authelia fala **OIDC** com quem fala OIDC, e **forward-auth** com quem não fala. Series-manager, Movie-manager e Indexer não falam OIDC, e é o forward-auth que lhes dá a mesma experiência: um login no portal, o cookie valendo para todos. O AT também não fala OIDC com ele: entra por forward-auth, como os outros.

- A divisão é: **quem** é ator é do AT, e **como** se prova que é ele é do Authelia. A tabela `actor` (§4) guarda identidade, papel e a credencial hasheada — e no caminho container quem usa a credencial do Authelia é o Authelia.

- O que o Authelia **não** é: provedor de login com Google. Ele não faz o papel de relying party, e isso é decisão do projeto, não configuração. Login com terceiros não faz parte do AT.

- Aqui não há autenticação com a cara do AT. O portal é do Authelia, e o que o AT faz é pedir que ele seja o mais neutro possível, para não parecer o que não é (§5).

- O que o AT exige de quem chega com identidade é o **segredo do portão**: um valor sorteado pelo `at-deploy` na instalação, escrito no Caddyfile que ele mesmo gera, colado pelo Caddy em todo pedido que carrega identidade, e recusado por quem não o traz. É o M2M entre o Caddy e o WebApp do AT, e o Authelia nunca o vê. O arquivo é estado da pasta, então o `at` também o lê — no caminho container é ele que faz de uma identidade uma identidade, e a ferramenta de deploy é só quem o sorteou.

- **As pessoas da pasta são o que o portão prova, e o `at-deploy` é a porta que as mantém.** Quem é ator é do AT (§4) e como se prova é do Authelia, então trocar uma credencial é um ato sobre os dois: `at-deploy credential <nome>` escreve a credencial na linha do ator — hasheada, como o Forms e o Basic já a provam —, deriva o `users.yml` da mesma linha, e sobe o provedor de novo, porque o Authelia lê esse arquivo ao SUBIR, e uma derivação reescrita sob um container de pé é uma derivação que ninguém prova. Uma pessoa sem credencial não entra no arquivo, e dar a primeira a ela é o mesmo ato.

- **O registro de quem está logado é a MEMÓRIA do provedor, e é esse o preço declarado.** O segredo de sessão é sorteado uma vez e guardado na pasta, e é ele que cifra o cookie: o mesmo valor através de um reinício mantém o cookie ASSINADO — mas quem ele nomeia não atravessa, porque o provedor não guarda esse registro em lugar nenhum fora do próprio container. Um reinício do provedor — por uma troca de credencial, um `at-deploy update`, um crash, um `podman restart` avulso — zera a memória e devolve a pessoa ao login com um cookie que o provedor novo já não conhece. O caminho para encerrar toda sessão de propósito é o mesmo de sempre: um segredo de sessão novo.

#### c. Instalar WebApp como container (obrigatório)

- O WebApp, principal forma de usar o AT, é instalado como um container. Visa diminuir o raio de explosão em uma aplicação web comprometida.

- **O WebApp responde na rede do container, e a borda o alcança pelo nome.** Isto é medido e não preferência: um app escutando no laço do próprio container não é alcançado por ninguém — a porta publicada entrega no endereço de rede do container e não encontra nada lá, e a borda é outro container, cujo `127.0.0.1` é ele mesmo. Então o app escuta nos endereços do container, e o que impede isso de ser uma exposição é o segredo do portão (§7b): quem o alcança sem trazer o segredo leva `403`.

- **A rede do ambiente é uma, e o que decide o lugar de um serviço nela é com quem ele precisa falar.** O `127.0.0.1` de um container é ele mesmo e mais ninguém, e duas redes não se alcançam de forma alguma — medido, não há rota nem nome —, então o Caddy (que faz o proxy para o WebApp e pergunta ao portão a cada requisição), o WebApp (que pergunta ao portão se o portal dele está de pé) e o portão ficam juntos.

- **A porta do WebApp é a que o AT serve por padrão, e ela não é publicada.** Expor move o endereço que a pessoa alcança, nunca o que o WebApp escuta — e quem o alcança é a borda, na rede que os dois dividem, ou ninguém.

#### d. Instalar corretor ortográfico e gramatical como container (opcional)

- O padrão do AT para correção de textos é LanguageTool, hoje a ferramenta que cumpre o serviço `spelling-checker` (§4). Ela serve para sublinhar os erros na tela de edição. Bem útil.

- Este é o corretor do **texto da pessoa**, em tempo de execução. O corretor dos documentos do repositório é outro, e é ferramenta de desenvolvimento ([derivation §3](derivation.md)).

#### e. Instalar VPN (opcional)

- O AT permite configurar uma VPN. Aqui ela é relevante, pois permite criar uma rede privada para que múltiplos dispositivos conversem entre si. Logo se o AT WebApp roda na sua máquina pessoal, fica acessível de forma segura do seu celular, em qualquer lugar. Aqui estou utilizando Tailscale. É proprietário, mas evita que seja necessário um servidor na nuvem. Suporte a Headscale no futuro.

#### f. Notificação: o Web Push do PWA (sem container)

- **O notificador não é um serviço do ambiente: é o Web Push do próprio PWA.** A notificação do AT é a do navegador — o service worker do PWA se inscreve no *push service* (o FCM no Chrome/Android, o Mozilla no Firefox), e o sistema operacional desenha o aviso. Não há container a instalar, conta a criar, tópico a configurar nem segunda porta a separar.

- **Quem cumpre o serviço `notifier` (§4) é `at/core/push.py`**, dentro do `at-cli` que serve o WebApp, nos DOIS caminhos. Ele sorteia o par **VAPID** (P-256) na pasta — `App/services/push/` —, guarda as inscrições que os navegadores mandam, e cifra cada aviso por `aes128gcm` (RFC 8291) com o JWT `ES256` (RFC 8292) na entrega ao push service. O par privado nunca sai da pasta; do lado da página viaja só a chave PÚBLICA.

- **A página nunca segura segredo.** Para se inscrever ela pede a chave pública (`/api/push/key`) e devolve a inscrição (`/api/push/subscribe`); os avisos que ela lista vêm por dentro, da rota que o `notifier:read` cobre (§4), e nunca de uma credencial que o navegador guarde.

- **O celular não alcança porta nenhuma além da 443.** Ele abre o mesmo `https://<nome>` do site, instala o PWA e liga as notificações em Configurações; daí em diante quem fala com ele é o push service do próprio navegador. A única porta que sai da máquina é a do site.

- **A entrega é de melhor esforço.** Um aviso que não saiu não é uma exceção que a rodada do relógio tenha de sobreviver por nome; a inscrição que o push service aposentou (`404`/`410`) é descartada em vez de insistida, e o aviso se repete na próxima passada.

- É aqui que entra a primeira funcionalidade graduada: os níveis dela e o que cada um custa vivem em [funcionalidades](functionalities.md).
