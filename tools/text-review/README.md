# text-review

Corretor do fluxo de escrita: digitar cru no micro e sair corrigido só no que o Fulano Exemplo aprovou.

- Aplica sozinho: acento da lista, maiúscula, gíria, nomes próprios. Nunca pontuação, ordem nem reescrita.
- Gramática do LanguageTool (`languagetool.example.org`) só avisa, nunca aplica.
- `review.py --offline` ao salvar no micro; `--check` só avisa; `--diff arquivo.md` fora do micro.
- Regras (crescem uma a uma, com aprovação): `Biblioteca/Escrita/Regras de revisão.yaml`
  (`expansoes`, `nomes_proprios`, `protegidas`, `nao_automaticas`, `avisos`).
- Plugin: `dotfiles/home/.config/micro/plug/escrita/`; regras do LT desligadas e dicionário: `dotfiles/home/.config/nvim/ltex/`.
