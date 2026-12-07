# Arquivo morto das decisões

Aqui ficam os registros que saíram do estado ativo em `../data/`: fatos, perguntas e detalhes de
extração que não são decisão, além das duplicatas das duas extrações de camada. O validador e a tela
leem só `../data/*.jsonl`, então nada daqui entra na revisão nem no relatório.

O arquivo é consulta e restauração: para trazer um nó de volta, copie a linha para o arquivo ativo
correspondente, acerte `source.file` e `source.lines` e rode `python3 tools/decisions/validate.py --check`.
