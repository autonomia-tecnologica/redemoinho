# Roteiro

O roteiro é um markdown curto, impresso em A4 em fonte sem serifa (até 2 páginas). Ele não é o
fluxo da aula nem uma lista do que fazer: é o lembrete do que você estudou e de como quer contar.
Ele sai do `texto.md` da lesson, onde a pessoa escreve o storytelling com a IA como assistente de
roteiro (fact-checking, referências e blanks sem mudar o tom).

## Fluxo

```sh
redemoinho teach script new minha-aula
redemoinho teach script check scripts/minha-aula/script.md
redemoinho teach script print scripts/minha-aula/script.md
redemoinho teach script open scripts/minha-aula/script.md
redemoinho teach script open --article scripts/minha-aula/script.md   # o artigo
```

O `open` gera o PDF e abre no visualizador padrão. Sem caminho, usa o roteiro
mais recente.

## Formato

```text
# 1. Bloco
## 1.1. Tópico
- Frase técnica curta, com data ou pessoa quando couber.
  ELI5: A mesma ideia para uma criança de cinco anos.
> Mídias: anim:exemplo (nota opcional)
> Lembrar: o que é difícil de decorar e não coube na frase
```

- Só bloco (`x`) e tópico (`x.x`) levam número; bullets não, e não aninham.
- Todo bullet é uma frase técnica; a frase `ELI5:` logo abaixo é opcional, só para aula complexa.
- Mídias ficam numa caixa no fim do tópico, só para lembrar que existem; nunca no meio dos bullets.
- Nada de `[CÂMERA]`, `[DESENHO]` ou `[MÍDIA]`: isso é cena, não memória.
- O `lesson.json` ao lado guarda interlúdios, stages, assets e seed.

O contrato completo para a IA está em `harness.md`.
