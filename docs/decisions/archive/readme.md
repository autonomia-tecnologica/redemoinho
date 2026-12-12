# Arquivo morto das decisões

Aqui ficam os registros que saíram do estado ativo em `../data/`: fatos, perguntas e detalhes de
extração que não são decisão, além das duplicatas das duas extrações de camada. O validador e a tela
leem só `../data/*.jsonl`, então nada daqui entra na revisão nem no relatório.

Cada arquivo daqui leva o nome do arquivo ativo de onde o nó saiu. O nó arquivado na reorganização
em domínios traz o campo `archived`: `reason` (por que saiu), `merged_into` (o id que o absorveu,
quando era duplicata) e `reviewed` (a última revisão da pessoa, se havia).

O arquivo é consulta e restauração: para trazer um nó de volta, copie a linha para o domínio ativo
que o aceita, tire o campo `archived`, tire o id do `merged_from` de quem o absorveu, acerte
`source.file` e `source.lines` e rode `redemoinho decisions check`.
