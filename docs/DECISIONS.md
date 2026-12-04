# Decisões

Por que cada decisão de arquitetura foi tomada. O `ARCH.md` diz **o quê**; este arquivo diz **por quê**.

Como funciona:

- O arquiteto diz o ponto e a decisão; a sessão escreve o "Motivo da escolha" em um parágrafo, só com o
  que o arquiteto disse, sem inventar razão.
- O arquiteto revisa depois: o motivo respeita o `MANIFESTO.md`, ou é algo que ele ainda não sabe
  implementar? Enquanto não revisou, a decisão fica como **Rascunho**.
- Decisão em aberto fica em **Fila**, com a pergunta e a recomendação. Quando o arquiteto decide, ela
  sobe para **Decididas** e entra no `ARCH.md`.

Formato de cada item: decisão, motivo da escolha, risco aceito, estado (`Rascunho` ou `Revisada`).

## Decididas

### 1. O repositório é o estado da rede, e tudo é público menos os dados do dono

**Decisão.** Máquinas, regras, lógica, travas de segurança, configuração de sistema, ferramentas, apps,
regras de IA, firmware do que construímos e identidade visual ficam no repositório público, inclusive o
código administrativo com `sudo`. Só os dados do dono ficam fora: dado pessoal, chaves, senhas e os
valores da casa (IP, usuário, disco, domínio).

**Motivo da escolha.** Não existe estado de rede publicado sem o código que o aplica; esconder o código
administrativo faria o repositório descrever só uma parte da rede. O dono quer um lugar só onde saber
tudo e entende que expor a definição é expor a rede.

**Risco aceito.** Quem ler o repo vê como a rede é montada. Os valores e as chaves não estão lá.

**Estado.** Rascunho.

### 2. A proteção está na chave, não no código

**Decisão.** A segurança depende só do que o dono sabe ou tem (chaves, senhas, frases-senha). Coação
física contra o dono fica fora do modelo de ameaça.

**Motivo da escolha.** O dono gosta de criptografia e da ideia de que a proteção está na chave
(princípio de Kerckhoffs). Se o sistema só é seguro enquanto o código é secreto, publicar o estado da
rede o enfraqueceria; sendo seguro com o código aberto, publicar é possível.

**Risco aceito.** Quem obtiver uma chave abre o que ela protege; por isso o `SECURITY.md` lista onde
fica cada uma e o que acontece se for perdida.

**Estado.** Rascunho.

### 3. `sudo` é normal; a pessoa decide quando rodar

**Decisão.** O repo pode ter comando com `sudo`. A IA nunca executa `sudo` nem acessa as máquinas solta;
quem roda é a pessoa, sabendo o risco.

**Motivo da escolha.** Comando administrativo faz parte de definir uma máquina. O que importa é que o
risco seja apresentado antes e que a pessoa escolha o momento de aplicar. O dono quer que a IA ajude
sem receber acesso solto.

**Risco aceito.** Cada aplicação exige a presença da pessoa.

**Estado.** Rascunho.

### 4. O opt-in é a instância listar o role; `never` só onde pode tirar o acesso

**Decisão.** Um role roda no deploy inteiro quando a instância o lista. Tag só estreita a execução. A
tag `never` fica só em `bootstrap`, `tailnet` e `ssh_lock`.

**Motivo da escolha.** O dono quer rodar só `redemoinho deploy <máquina>` e que a definição declarada
valha, sem lembrar de tags. As ações que podem fazer perder o acesso à máquina (principalmente na VPS,
onde o SSH só ouve na tailnet) continuam pedindo a tag.

**Risco aceito.** O deploy inteiro aplica firewall e NUT quando a instância os lista; o firewall tem
reversor automático.

**Estado.** Rascunho.

### 5. Um repositório de extras só

**Decisão.** Em vez de um repo por assunto (`redemoinho-media`, `redemoinho-games`), existe só o
`redemoinho-extras`, para o que é útil mas não é a definição da rede.

**Motivo da escolha.** O dono acha que um repo para cada coisa não vale a pena. O Lauda, por exemplo, é
um ótimo programa de escrita, mas não tem relevância para a rede.

**Risco aceito.** Mover o conteúdo atual de mídia, jogos e Lauda para o repo novo mexe em histórico e é
irreversível; fica como item de backlog, depende do dono.

**Estado.** Rascunho.

### 6. Design: azul claro e escuro, com cores de estado suaves

**Decisão.** A identidade é azul claro e azul escuro. Vermelho, verde e âmbar entram só como cor de
estado, dessaturados, sem brilho extremo nem branco puro e nunca como decoração. O design é definido
por completo no repo e a IA decide onde cada coisa fica.

**Motivo da escolha.** O dono gostou do azul claro e azul escuro, mas não quer uma regra tão rígida que
proíba outras cores, e não quer decidir design de novo, porque vai aplicá-lo em muitas superfícies
(janelas, navegadores, celulares, camisetas).

**Risco aceito.** Os valores exatos das cores de estado e os tamanhos mínimos impressos foram escolhidos
pela IA; o dono pode trocá-los depois pelo arquivo de tokens.

**Estado.** Rascunho.

### 7. O dono só usa tecnologia em cima da pasta redemoinho

**Decisão.** Tudo que o dono usa parte da pasta `redemoinho`: configuração, ferramentas, login, dados.
O que for novo entra primeiro no repositório.

**Motivo da escolha.** O dono quer saber onde está cada coisa: onde estão os dados, onde está o login e
o que precisa fazer. O histórico do Bill e do AT (`atchi`) mostrou que gerenciar um sistema web grande
sem conhecimento completo não se sustentou; o Redemoinho orquestra ferramentas que já existem.

**Risco aceito.** Enquanto a base não está definida, a evolução é lenta.

**Estado.** Rascunho.

### 8. A lógica de provedor de nuvem e os playbooks são públicos; só os valores ficam na instância

**Decisão.** Cloud-init, bootstrap da VPS e playbooks por máquina ficam no `ansible/` público. O nome do
provedor, o domínio, o IP e a credencial são valores da instância; inventário e `host_vars` também.

**Motivo da escolha.** O dono concordou em publicar a lógica e deixar o nome do provedor como valor da
instância: a lógica é parte da definição da rede, e o que a identifica é só o valor.

**Risco aceito.** O repo mostra como a VPS é preparada, sem mostrar qual provedor nem as credenciais.

**Estado.** Rascunho.

### 9. A CLI `redemoinho` é inteira em inglês

**Decisão.** Comandos, subcomandos, ajuda, mensagens e erros da CLI são em inglês. O comando de
pendências e tarefas é `redemoinho backlog` (`redemoinho pending` é apelido na transição). Traduzir subcomandos fica para uma revisão futura.

**Motivo da escolha.** O dono já tinha clareza de que a CLI vai ser em inglês e tinha pensado em traduzir
subcomandos, mas essa ideia precisa ser revisada depois; por enquanto fica tudo em inglês.

**Exceção.** A tela de pendências e tarefas (`redemoinho backlog`) é interface para a pessoa e fica em português,
como o resto do que é feito para ele ler; o dono pediu isso ao ver a tela em inglês.

**Risco aceito.** A ajuda da CLI deixa de estar em português; a tela de pendências e o texto que a sessão
escreve para ele continuam em português.

**Estado.** Rascunho.

## Fila

Pontos abertos. Cada um traz a pergunta, o que o dono disse e a recomendação da sessão. Só sobem para
"Decididas" quando o arquiteto decidir.

### A. Tipos de entidade da rede e seus nomes

**Pergunta.** O repo chama a máquina da casa de `nas` porque é um NAS, mas o mesmo papel pode ser outro
servidor, uma máquina na nuvem ou um roteador com AdGuard (OpenWrt, que vai existir). Quais são os tipos
de entidade e como se chamam?

**O que o dono disse.** O `desktop` parece válido como tipo; talvez com outro nome, como `notebook`. Dúvida
sobre `personal_endpoint` (pode ser celular) e sobre a grafia de `mobile_phone` ou `mobile-phone`. Um
cyberdeck também poderia ser o ponto de partida. O celular não pode ser o ponto de partida porque o
Redemoinho ainda não tem aplicativo de controle bom no celular, e o Termux não é completo. O servidor
interno talvez seja um tipo só (não vale permitir qualquer serviço em qualquer lugar). Não quer tratar
cada marca de roteador ou modem: só uma definição Ansible simples das configurações (fixar IP, DNS do
AdGuard e semelhantes). KVM é dele.

**Recomendação da sessão.** Decidir primeiro quais papéis existem (ponto de partida, servidor interno,
gateway público, roteador, modem, KVM, celular), depois os nomes. Só depois renomear o role `nas`. Até lá
nada é renomeado.

### B. Arquivo único de configuração

**Pergunta.** O que exatamente é "o arquivo único de config"?

**O que o dono disse.** Quer reforçar um arquivo único de configuração para simplificar; se ficar grande,
ele quebra, porque é melhor quebrar um arquivo do que unificar vários. Tudo que é persistência é
persistência de estado, definição e configuração; dado é outro lugar (um futuro `redemoinho data`, mais
`redemoinho backup`).

**Dúvida da sessão.** Hoje a configuração está em vários arquivos (`instance/values.yaml`, `features.yml`
por máquina, `deploy.yaml` por máquina, `~/.config/ai-workspace/config.yaml`). Um único arquivo por
instância, que o dono quebra quando crescer, é o que ele quer?

**Recomendação da sessão.** Um arquivo único da instância (valores e funcionalidades de cada máquina),
com o formato estável, e `redemoinho set` como a forma de editar. Só decidir depois que o dono confirmar
esta leitura.

### C. Sincronização de pastas (Syncthing) pela CLI

**Pergunta.** A CLI deve gerenciar as pastas do Syncthing (incluir e remover)?

**O que o dono disse.** Hoje é manual e contraintuitivo; é bom ter na CLI, porque a IA usando a CLI é
muito melhor do que ela sozinha. Não sabe se libera acesso para a IA ou se fica no "shell hell".

**Recomendação da sessão.** Não liberar acesso. Criar `redemoinho sync` sobre a API do Syncthing, com a
chave de API só com o dono; a IA escreve e confere o comando e o dono executa.
