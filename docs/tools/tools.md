# tools

Ferramentas do repo, um assunto por pasta. Antes de escrever script novo, procure aqui um que já faça
isso ou quase; script que pode servir de novo fica aqui, não em `/tmp`.

Contrato da camada (responsabilidade, proibições, donos de efeito e caminhos-chave): [`ARCH.md`](ARCH.md).

- Código versionado fica neste repo; script ou pasta solta de uso pessoal mora em `instance/scripts/`, privada
  e fora do git público. Serviço da casa vai em `services/`, app com tela em `apps/`, coisa de uma máquina em
  `hosts/`. Ferramenta da máquina que a infra só usa (ex.: `secrets/`) fica aqui.
- Pastas e nomes de arquivo em inglês, em todos os níveis (texto e comentário podem ser em português).
- Código genérico: nada de caminho, título ou parâmetro da demanda fixo; entra por argumento ou `config.json`.
- Pasta nova, renomeada ou removida atualiza esta tabela no mesmo passo.

| pasta | o que é |
|---|---|
| `waydroid-helper/` | `waydroid-apk.sh`: instala e abre os APKs da suíte no Waydroid do desktop, sem root; `status`, `install`, `list`, `launch` e `test`, com os pacotes lidos do APK ou de `packages.json` |
| `atchi/` | assistente de linha de comando: organiza arquivos (`Arquivos/`) e tabelas JSON (`Tabelas/`), com o Jev como único serviço e schema opcional |
| `deploy-kit/` | pacote deploy_kit: schema comum do manifesto e plano --plan --json dos hosts; LEGADO, substituído pelo Ansible |
| `desktop-vm/` | `build.sh` e `run.sh` da VM vitrine do desktop em Windows/macOS (Arch + Sway a partir de `dotfiles/` e `brand/`), sem root no host; não é suporte |
| [`bitwarden-helper/`](bitwarden-helper.md) | `bw_duplicates.py` e `bw_normalize.py`: arrumam um cofre Bitwarden pela CLI `bw` (duplicatas, nomes, URL, CPF), a seco por padrão e sem imprimir senha; regras e nomes ficam fora do repo, só os modelos `*.example.*` entram |
| [`pii-scan/`](pii-scan.md) | `pii_scan.py`: varre repos git (árvore, histórico, mensagens e autores) atrás de dado pessoal e relata `arquivo:linha` por categoria, sem imprimir o valor; padrões num JSON fora do git (`~/.config/pii-scan/patterns.json`), modelo em `config.example.json` |
| `painel-enroll/` | CA local do painel no desktop: `init`, `sign`, `revoke` e `verify` do CSR PKCS#10 do celular, com chave cifrada por passphrase |
| `redemoinho-cli/` | `redemoinho`, a CLI única do ambiente: harness e hooks, doctor, backlog, tema, status line do Claude e completion, mais a allowlist de comandos externos (`atchi`) em `commands.json`; a config mora em `~/.config/ai-workspace/config.yaml` |
| [`model3d/`](model3d.md) | objetos 3D: o visualizador do `redemoinho 3d <arquivo.glb>` (peças ligáveis, cor, wireframe, corte, medida em cm; recarrega sozinho) `export.py` e `check.py`: a IA gera o GLB em build123d e o `spec.json` do objeto é o teste (tamanho, folga, interferência e z-fighting) |
| `secrets/` | `request-secret.sh`: abre o popup e grava o segredo cifrado em `instance/dotfiles/secrets.enc.yaml` |
| [`threat-model/`](threat-model.md) | modelo de ameaça determinístico em MITRE ATT&CK: baixa o STIX fixado em `deps/mitre-attack.txt` para `frameworks/` (`make threat-model-fetch`), gera o catálogo por tática (`make threat-model-catalog`) e valida o inventário de estado e as regras por técnica |
| `web-test/` | `web_test.py`: abre página em Chromium headless com perfil temporário isolado, sem tocar no perfil, cache ou chaveiro do desktop; `--dump-dom` e `--screenshot` |

As ferramentas pessoais que saíram do núcleo (mídia, fotos, música, karaokê e afins) moram no
repo de extras (hoje o clone `media/`, que vai para `redemoinho-extras`) e em `instance/tools/`.
