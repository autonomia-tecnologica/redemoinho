# Acesso emergencial de agente

## Proposta

O modo normal continua sem credencial SSH de agente. Para uma sessão de diagnóstico que a pessoa
decidiu executar fora da sandbox, usar uma chave Ed25519 separada da chave pessoal, guardada fora do
repo em `~/.ssh/redemoinho-emergency` e protegida por frase-senha. A chave pública só fica no
`authorized_keys` do usuário administrativo da VPS e do NAS durante a janela autorizada.

A CLI deve oferecer `redemoinho access emergency activate` e
`redemoinho access emergency revoke`. A ativação instala a mesma chave nos hosts configurados; a
revogação a remove de cada host e informa falhas por host para que a pessoa saiba onde ainda pode
estar ativa. A VPS está configurada para aceitar chave SSH, não senha de login: a ativação deve usar a
chave pessoal que já funciona e pedir a autenticação administrativa necessária no host. Não se deve
habilitar login SSH por senha para simplificar o comando. Os comandos pedem a autenticação interativa
necessária; segredo não passa por argv,
variável de ambiente, log nem arquivo temporário. A CLI nunca inicia uma sessão de agente nem troca
as permissões da ferramenta: a pessoa também precisa escolher explicitamente a sessão sem sandbox.

## Limite de expiração

Uma chave comum em `authorized_keys` não expira sozinha. A primeira versão pode oferecer revogação
manual, mas não deve chamar isso de acesso temporário automático. Para expiração confiável, o comando
de ativação precisa instalar uma remoção agendada em cada servidor e confirmar que o timer ficou
ativo; se a ativação parcial falhar, deve remover o que já instalou. A alternativa mais forte é uma
CA SSH e certificados curtos, mas exige configurar e manter `TrustedUserCAKeys` nos hosts e um
processo seguro de assinatura. A chave da CA nunca deve ser entregue à sessão.

Recomendação: manter a chave de agente persistente e protegida por frase-senha, mas deixá-la fora dos
servidores até ativação. A revogação manual é simples, porém depende de lembrar de executá-la e de
alcançar cada host. O controle deve mostrar os hosts ativos e recomendar uma duração com revogação
automática antes de considerar a primeira versão concluída.

## Estado

Esta é a especificação de arquitetura proposta. O subcomando, a configuração dos hosts, a instalação
e remoção remotas da chave, a expiração automática e a mudança coordenada das permissões locais da
ferramenta ainda não estão implementados. A chave criada durante uma sessão anterior precisa ser
localizada e conferida pela pessoa; este documento não presume seu caminho nem imprime seu conteúdo.
