# tools

Ferramentas do repo, um assunto por pasta. Antes de escrever script novo, procure aqui um que já faça
isso ou quase; script que pode servir de novo fica aqui, não em `/tmp`.

Contrato da camada (responsabilidade, proibições, donos de efeito e caminhos-chave): [`ARCH.md`](ARCH.md).

- Código versionado fica neste repo; script ou pasta solta de uso pessoal mora em `~/Scripts`, fora do
  checkout. Serviço da casa vai em `services/`, app com tela em `apps/`, coisa de uma máquina em
  `hosts/`. Ferramenta da máquina que a infra só usa (ex.: `secrets/`) fica aqui (Fulano Exemplo, 29/11/2026).
- Pastas e nomes de arquivo em inglês, em todos os níveis (texto e comentário podem ser em português).
- Código genérico: nada de caminho, título ou parâmetro da demanda fixo; entra por argumento ou `config.json`.
- Pasta nova, renomeada ou removida atualiza esta tabela no mesmo passo.

| pasta | o que é |
|---|---|
| `ai-workspace/` | controla o ambiente de trabalho (harness, config, hooks, backlog e worktrees); migrado do repo próprio com histórico; a config mora em `~/.config/ai-workspace/config.yaml` |
| `waydroid-helper/` | `waydroid-apk.sh`: instala e abre os APKs da suíte no Waydroid do desktop, sem root; `status`, `install`, `list`, `launch` e `test`, com os pacotes lidos do APK ou de `packages.json` |
| `atchi/` | assistente de linha de comando: organiza arquivos (`Arquivos/`) e tabelas JSON (`Tabelas/`), com o Jev como único serviço e schema opcional |
| `bitwarden/` | normaliza o cofre Bitwarden (funde duplicatas, arruma nome, URL e CPF) e lista contas repetidas sem mostrar senha |
| `cli/` | `redemoinho`: dispatcher central com allowlist explícita em `commands.json`; nomes desconhecidos não executam nada |
| `desktop-vm/` | `build.sh` e `run.sh` da VM vitrine do desktop em Windows/macOS (Arch + Sway a partir de `dotfiles/` e `brand/`), sem root no host; não é suporte |
| `painel-enroll/` | CA local do painel no desktop: `init`, `sign`, `revoke` e `verify` do CSR PKCS#10 do celular, com chave cifrada por passphrase |
| `secrets/` | `request-secret.sh`: abre o popup e grava o segredo cifrado em `dotfiles/secrets.enc.yaml` |
| `web-test/` | `web_test.py`: abre página em Chromium headless com perfil temporário isolado, sem tocar no perfil, cache ou chaveiro do desktop; `--dump-dom` e `--screenshot` |

As ferramentas pessoais que saíram do núcleo (mídia, fotos, música, karaokê e afins) moram em
`redemoinho-media/` e em `instance/tools/`.
