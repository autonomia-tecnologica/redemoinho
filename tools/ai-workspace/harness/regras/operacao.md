# Operação e infra

Detalhe do que o `HARNESS.md` resume na seção **Operação**.

## Operação

- **Antes de criar pasta, ver se já existe uma** (`ls` ou `find` no disco de destino) e usar a que está
  lá.
- **Antes de baixar algo grande, conferir o espaço livre** (`df -h`). O disco do sistema é pequeno:
  download, build, cache grande e dado pesado vão para o disco de dados, não para o do sistema.
- **Serviço novo é de usuário** (`systemd --user`) por padrão. Serviço de sistema só com pedido
  explícito. Se precisar rodar sem sessão de login ativa, habilitar linger, não subir como serviço de
  sistema.
- **Job longo roda com limite de memória** (`systemd-run --user -p MemoryMax=...`), não com `nohup`
  ou `setsid`. Sem swap, o OOM pode matar o cgroup do terminal inteiro, com as sessões dentro.
- **Comando administrativo:** a sessão pede fora do painel do agente, mostra o comando completo e
  espera a autorização explícita da pessoa; nunca executa por conta própria. O detalhe da categoria
  fica em `permissions.md`.

## Tela principal

Detalhe do que o `HARNESS.md` resume na seção **Código**.

- **A superfície principal mostra o mínimo.** Herdr, desktop e launcher Android mostram busca, estado
  e o essencial.
- **O resto vive fora da tela principal:** plugin, menu, comando ou app drawer. Sem painel, widget nem
  grade de ícones fixa na tela principal.
- **O mínimo é escolha da pessoa.** Ela decide o que fica à mão; o que não é escolha dela não ocupa a
  tela principal.
- **A regra é da tela principal, não do painel sob demanda.** Painel, popup e plugin abrem quando
  pedidos e podem mostrar o que a tela principal não mostra.
- **Estado no Herdr é discreto:** a superfície pode mostrar estado, desde que não vire painel nem
  dispute espaço com a busca e o essencial.

## Infra

- **Definição de infra** (por exemplo um compose) fica em pasta própria por stack, versionada. Nada de
  arquivo de definição solto fora do repo.
- **Dado pesado** (biblioteca de mídia, banco de dados, downloads) fica onde faz sentido no disco. Só a
  definição vem para o repo.
- **`.env` com segredo** fica fora do repo, em diretório de configuração (`~/.config/<stack>/.env`), e
  entra no compose por `--env-file`. A varredura de segredos lê a pasta crua, e um `.env` ignorado
  ainda aparece nela.
- **Imagem sempre com tag exata de versão** (ex.: `4.1.3`, `6.8`), para evitar que uma tag que muda por
  baixo traga código de terceiro sem aviso. Nunca `latest`, `release`, nem tag só de major
  (`caddy:2`). Digest (`@sha256:`) é bem-vindo além da tag, nunca no lugar dela.
- Tag com incompatibilidade conhecida se testa antes de fixar.
