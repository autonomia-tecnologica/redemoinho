# languagetool

LanguageTool de texto para o editor, no NAS (desde 29/11/2026; antes rodava no desktop, ). Container
próprio, `services/languagetool/compose.yaml`.

- Subir ou atualizar, no NAS: `docker compose -f /srv/redemoinho/services/languagetool/compose.yaml up -d`
- Porta no NAS: `127.0.0.1:8081` (loopback). Não publicada na LAN (firewall do NAS, ).
- URL dos clientes: `https://languagetool.example.org` (Caddy do NAS, `hosts/desktop/services.yaml`,
  `exposure: admin`, `login: none`: só o gate de IP admin decide). Endpoint: `/v2/check`.
- Clientes: `ltex-ls-plus` no nvim (`dotfiles/home/.config/nvim/init.lua`), VS Code (`dotfiles/env/manifest.yaml`,
  `languageToolLinter.external.url`) e `tools/text-review/review.py` (`config.json`). Sem a tailnet, só a lista
  pessoal roda, e o `review.py` avisa "LanguageTool indisponível".

Não é o mesmo que o `spelling-checker` do AT (JVM própria, porta aleatória, ligado ao webapp).
