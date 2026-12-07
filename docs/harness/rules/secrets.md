# Segredos

Detalhe do que o `HARNESS.md` resume na seção **Segredos**.

O porquê: a definição do ambiente é pública, e a proteção está na chave, não no código (princípio de
_Kerckhoffs_, item 3 do `MANIFESTO.md`). O que só a pessoa sabe ou tem fica fora do repositório, e ela
precisa saber onde cada item está; o mapa, quando o repo o tem, mora no `SECURITY.md` dele.

- **Segredo em claro não mora na pasta de trabalho, nem ignorado pelo git.** Ele vai para um de dois
  lugares: cifrado dentro do repo (por exemplo com sops), ou em claro fora dele, em diretório de
  configuração do usuário.
- **Estado derivado** (perfil de navegador, cache) não se versiona. Mora em diretório de cache.
- **Segredo novo entra por canal seguro:** entrada protegida ou cofre cifrado. A sessão não pede para a
  pessoa colar segredo no chat, não passa segredo em variável de ambiente na linha de comando e não
  grava segredo em arquivo em claro.
- **Chave de acesso nunca vive dentro do ambiente.** Chave de API, token de provedor e credencial
  equivalente não moram em arquivo do ambiente: nem na pasta de trabalho, nem em repo, nem nas settings
  que o workspace gera ou gerencia para a pessoa. Essas settings podem apontar para onde a chave está
  (um cofre ou um canal externo ao ambiente), nunca conter o valor. A chave entra no processo só na
  hora de subir o agente, vinda de fora.
- O valor não passa pela sessão, nem por argumento de processo, nem pelo histórico do shell. Chave que
  já existe pode ser reescrita pelo mesmo caminho.
