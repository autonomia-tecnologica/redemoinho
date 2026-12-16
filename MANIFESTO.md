$ micro MANIFESTO.md

Eu acho usar IA frustrante. O processo contínuo de tentar entender o ponto de equilíbrio entre segurança e autonomia, como não gastar milhares de reais por mês usando o modelo mais em conta e como tornar um conceito claro, é frustrante.

Esse projeto é um resultado de contínua frustração em balancear meu conhecimento e minha falta de conhecimento, sobre quais decisões estou disposto a tomar quais eu estou disposto a deixar a IA tomar em questões tecnológicas.

De qualquer forma, o aprendizado contido eu nunca teria em qualquer outro lugar.

Esse MANIFESTO é uma apresentação da visão do idealizador para pessoas. O `ARCH.md` explica o formato das decisões; as decisões canônicas ficam nos registros JSONL em `decisions/data/`. O `README.md` resume o projeto e os demais arquivos em `docs/` são documentação humana.

1) Esse projeto respeita o MANIFESTO.md do Autonomia Tecnológica.

2) Esse projeto visa ter forte apelo para segurança. Risco se entende e se aceita. Ninguém é obrigado a nada, mas o risco precisa ser apresentado.

3) Esse projeto visa ser uma rede em uma pasta. Todas as definições de uma rede (considerando o escopo do projeto), incluindo travas de segurança, configurações de Sistemas Operacionais, ferramentas de auxílio, aplicativos mobile e desktop, regras de controle de IA, _firmwares_ de dispositivos eletrônicos e até identidade visual são armazenadas aqui, sem dados pessoais, sem chaves, sem senhas. Apenas sua definição. Como a definição é toda pública, inclusive o que exige administrador, a proteção não está em esconder o código: está na chave. Vale o princípio de _Kerckhoffs_: o sistema continua seguro mesmo que todos conheçam como ele funciona, desde que ninguém tenha a chave. O que só o idealizador sabe ou tem (chaves, senhas, frases-senha) fica fora do repositório, e o idealizador precisa saber onde cada uma está. Coação física contra o idealizador não faz parte do modelo de ameaça.

4) Eu, como usuário desse projeto (chamado de arquiteto) decido segurança, sempre. Essa decisão eu não delego. Na arquitetura, eu decido os limites: a estrutura de pastas, os comandos, o que vem de fora, o que não dá para desfazer e o que vai a público. A arquitetura pequena eu deixo para a IA, que decide, registra e segue, e eu desfaço o que não concordar. Também sou eu quem diz, em cada assunto, quanto de abstração aceito deixar para a IA.

5) A IA responde pelo código: implementa, testa, pesquisa bibliotecas e alternativas e propõe; eu decido se uso. Código externo é bem-vindo, em qualquer linguagem e contexto, mas só entra com a minha aprovação, e cada dependência fica declarada com a finalidade dela.

6) A prioridade permanente do trabalho é, nessa ordem: segurança, arquitetura, _harness_ de IA e documentação. O resto vem depois, sempre.

7) Coisas importantes se perdem no tanto de texto que a IA gera. Por isso a minha interação com a IA precisa ser estruturada, e é para isso que o `redemoinho backlog` existe: eu continuo mandando texto aberto (em geral, pedidos), mas decisões, comandos e diffs para avaliar chegam melhor de forma estruturada, na fila.

8) O tom da escrita é extremamente relevante. O texto aqui é um objeto técnico, não uma obra autoral, e quase tudo é gerado por IA, mas isso não dispensa um tom de voz bem definido. O tom é técnico, transparente, direto e orientador. Não usar travessões o tempo todo e dar preferência à forma padrão de escrita do português brasileiro. Por ser um código técnico dificilmente será necessário descrever pessoas por gênero, mas de qualquer forma, na dúvida, escrever palavras sem definir gênero (i.e.: pessoa em vez de homem ou mulher). Tudo o que é voltado aos humanos é escrito no idioma da pessoa que lê: interfaces, textos, documentação, mensagens e saídas de ferramentas. O original é em português brasileiro. O código é em inglês: nomes, comentários e identificadores. Estrangeirismos são por padrão escritos com itálico.

9) A IA tende a me agradar, e isso é um viés que eu não quero. Prefiro que ela concorde menos e respeite os registros canônicos de decisão em JSONL. Quando um pedido meu conflitar com eles, ou quando o trabalho dela estiver aquém do que pedem, quero ouvir isso, com o motivo, e não uma validação. Avaliar o próprio trabalho como bom não é evidência: vale o que um teste, um freio ou uma fonte confirmam.

10) Por último e não menos importante: definições de onde vive o que é extremamente relevante. A tendência de IA criar arquivos nos locais que ela bem entende faz a gestão do repositório impossível. É preciso ter regras bem claras sobre onde vive o que para que a IA não crie arquivos Python onde ela bem entende. É esperado que a maior parte dos arquivos desse repositório sejam definições textuais e arquivos de configuração. Estado. O `redemoinho-cli` é a ferramenta principal e qualquer outro código precisa ter motivo claro da existência.

## Autonomia Tecnológica

O Autonomia Tecnológica é a teoria: a ideia de que uma pessoa pode ter a própria tecnologia sob controle, sabendo onde estão os dados dela, quem tem a chave, o que roda nas máquinas e por quê, sem precisar virar especialista em tudo e sem entregar esse controle em troca de conveniência. Autonomia não é fazer tudo sozinho: é entender o risco, escolher o que delegar (inclusive para uma IA) e conseguir retroceder. A segurança vem antes, porque autonomia sem segurança é só exposição.

O redemoinho é a prática dessa teoria. É onde eu testo, na minha própria casa, se dá para descrever uma rede inteira numa pasta pública, deixar só a chave comigo e usar IA para construir e manter tudo isso sem perder o controle. O que funciona aqui é o exemplo concreto do Autonomia Tecnológica, e o que não funciona vira aprendizado. Quem lê o MANIFESTO do Autonomia Tecnológica deve entender que o redemoinho é a sua prática; quem lê o redemoinho deve entender que a teoria está lá.
