# Pós

`thumbnail.py` gera a thumbnail do
YouTube. Ele não faz parte da aula ao vivo.

```sh
python3 post/thumbnail.py "Título curto" saida.png --photo rosto.jpg
```

O script usa o Chromium headless e as fontes em `post/public/fonts`; o resultado
é 1920×1080. O padrão da thumbnail do canal está no `Artigos/README.md` da
Biblioteca: rosto à esquerda, roxo à direita e 2 a 4 palavras.
