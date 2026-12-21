# tools

Ferramentas do repo, um assunto por pasta. Antes de escrever script novo, procure aqui um que já faça
isso ou quase; script que pode servir de novo fica aqui, não em `/tmp`.

Documentação humana do mapa de arquitetura: [`docs/architecture.md`](../architecture.md).

- Código versionado fica neste repo; ferramenta ou pasta solta de uso pessoal mora em `instance/tools/`,
  privada e fora do git público. Serviço da casa vai em `services/`, app com tela em `apps/`, coisa de uma
  máquina em `ansible/files/`. Ferramenta da máquina que a infra só usa (ex.: `secrets/`) fica aqui.
- Nomes de pastas e arquivos em inglês. Conteúdo de arquivos de código em inglês e conteúdo Markdown em pt-BR.
- Código genérico: nada de caminho, título ou parâmetro da demanda fixo; entra por argumento ou `config.json`.
- Pasta nova, renomeada ou removida atualiza esta tabela no mesmo passo.

| pasta | o que é |
|---|---|
| `desktop/atchi/` | proposta de assistente pessoal, ainda não pronta: o Jev classifica o pedido e o código executa; hoje, linha de comando sobre arquivos (`Arquivos/`) e tabelas JSON (`Tabelas/`) |
| [`desktop/bitwarden-helper/`](bitwarden-helper.md) | `bw_duplicates.py` e `bw_normalize.py`: arrumam um cofre Bitwarden pela CLI `bw` (duplicatas, nomes, URL, CPF), a seco por padrão e sem imprimir senha; regras e nomes ficam fora do repo, só os modelos `*.example.*` entram |
| `desktop/redemoinho-cli/` | `redemoinho`, a CLI única do ambiente: harness e hooks, doctor, backlog, decisões, tema, status line do Claude e completion, mais a allowlist de comandos em `commands.json`; cada comando do núcleo tem a pasta homônima dentro da CLI (ex.: `vm/`, `emulation/`), comandos de ambiente podem ser extensões fora do pacote (ex.: `teach/`), e os sinônimos declaram a pasta do dono. Inclui [`deploy/`](redemoinho-cli/redemoinho-cli.md) (lógica de deploy que os roles chamam no controlador: render da VPS e do desktop, gates, guests e a sonda de espelho do NAS), [`vm/`](redemoinho-vm.md) (VMs QEMU com rede presa a um túnel WireGuard), [`emulation/`](redemoinho-emulation.md) (VM vitrine para Windows/macOS), [`web-helper/`](web-helper.md) (Chromium headless isolado), [`waydroid-helper/`](waydroid-helper.md) (APKs da suíte no Waydroid), [`3d/`](model3d.md) (extensão do `redemoinho 3d`: visualizador local do GLB, `export.py` e `check.py` do modelo), [`pii-scan/`](pii-scan.md) (dado pessoal em árvore e histórico, sem imprimir o valor) e `secrets/` (popup e scripts que gravam o cofre cifrado em `instance/dotfiles/secrets.enc.yaml`). A config mora em `~/.config/forced-harness/config.yaml` |
| [`desktop/threat-model/`](threat-model.md) | modelo de ameaça determinístico em MITRE ATT&CK: baixa o STIX fixado em `deps/pins/mitre-attack.txt` para `frameworks/` (`make threat-model-fetch`), gera o catálogo por tática (`make threat-model-catalog`) e valida o inventário de estado e as regras por técnica |

O laboratório E2E da rede inteira está desenhado em [`redemoinho-lab.md`](redemoinho-lab.md); o
núcleo (`plan`, `up`, `status`, `ssh`, `logs`, `down` e `destroy`) e o `apply` com a instância
sintética moram em `desktop/redemoinho-cli/lab/`.

As ferramentas pessoais que saíram do núcleo (mídia, fotos, música, karaokê e afins) moram no
repo de extras (hoje o clone `media/`, que vai para `redemoinho-extras`) e em `instance/tools/`.
