# Pós

`thumbnail.py` veio do pipeline antigo e continua útil para a thumbnail do
YouTube. Ele não faz parte da aula ao vivo.

```sh
python3 post/thumbnail.py "Título curto" saida.png --photo rosto.jpg
```

O script usa o Chromium headless e as fontes em `post/public/fonts`; o resultado
é 1920×1080. O padrão da thumbnail do canal está no `Artigos/README.md` da
Biblioteca: rosto à esquerda, roxo à direita e 2 a 4 palavras.

O resto do pipeline antigo (transcrição, legenda, montagem por marcas) ficou
arquivado em `instance/backups/pipeline-de-producao-*.bundle` e no tar.gz da
worktree. O teach-helper não depende dele.
