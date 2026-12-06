# ARCH.md: tools

Ficha da camada `tools/`. O contrato do repo (camadas, direção de dependência, decisões do
arquiteto) fica no [`ARCH.md`](../../ARCH.md) da raiz; esta ficha guarda o detalhe das ferramentas.

## Responsabilidade

- Ferramentas e scripts avulsos, um assunto por pasta. Inclui `redemoinho-cli` (a CLI única `redemoinho`:
  harness, hooks, config, backlog, tema, visualizador de GLB) e `atchi` (assistente de linha de comando).
  `model3d` guarda o visualizador 3D (página estática, three.js vendorizado) e o ajudante de exportação
  que a IA usa para gerar objetos em GLB.
- Estrutura fixa (freio `LayerShape`): a raiz de `tools/` só tem pastas, uma por assunto, nunca
  arquivo solto.
- Ser folha: não importa código de `apps/`, `brand/`, `dotfiles/` nem `services/`.
- Guardar script reutilizável do repo; script ou pasta solta de uso pessoal mora em `instance/scripts/`,
  privada e fora do git público.

## Proibido

- Virar camada de app ou serviço da casa (app vai em `apps/`, serviço em `services/`, coisa de uma
  máquina em `hosts/`).
- Importar código de `apps/`, `brand/`, `dotfiles/` ou `services/`.
- Guardar segredo em claro, path fixo da demanda ou dado do usuário no repo.
- Escrever na cópia instalada do harness; a sessão entrega o comando de uma linha e a pessoa aplica.

## Donos de efeito

| efeito | como se pede |
|---|---|
| chamada a serviço externo (Jev) | `tools/atchi/atchi/core/jev.py`; é o único ponto |
| configuração da sessão de IA | `~/.config/ai-workspace/config.yaml`, dono `tools/redemoinho-cli`; a pessoa edita |
| registro do que rodou | `~/.config/ai-workspace/state/`, dono `tools/redemoinho-cli`; a ferramenta escreve |
| escrita de arquivo | cada ferramenta no próprio domínio (`Arquivos/`, `Tabelas/`, `Documents/Biblioteca/` declarada) |
| segredo | `tools/secrets/request-secret.sh` grava cifrado em `instance/dotfiles/secrets.enc.yaml` (exceção de caminho) |
| texto ao usuário | `docs/tools/tools.md` e o doc da ferramenta em `docs/tools/` |

## Config e estado

| arquivo | dono do formato | escritores |
|---|---|---|
| `~/.config/ai-workspace/config.yaml` | `tools/redemoinho-cli` | a pessoa |
| `~/.config/ai-workspace/state/` | `tools/redemoinho-cli` | a ferramenta |
| `tools/<pasta>/config.json` | a ferramenta | a pessoa |

## Integração externa

- `tools/atchi` chama o Jev, seu único serviço externo.
- `tools/redemoinho-cli` fala com a ferramenta de sessão (Claude Code, OpenCode ou Codex) pelo adaptador; toda
  diferença entre agentes passa por ele.
- `tools/secrets` lê e escreve o cofre cifrado do `dotfiles/`; é a exceção de caminho declarada.
- `tools/threat-model` baixa, só no `fetch` e só pelas URLs fixadas em `deps/mitre-attack.txt`, o STIX do
  ATT&CK para `frameworks/` (não versionado); o resto da ferramenta não usa rede.

## Caminhos-chave

| caminho | o que é |
|---|---|
| `tools/<pasta>/` | uma ferramenta por assunto |
| `docs/tools/tools.md` | índice das ferramentas e a regra "fica × migra" |
| `tools/redemoinho-cli/` | a CLI única `redemoinho` e o adaptador de agente |
| `tools/atchi/atchi/core/jev.py` | único ponto do Jev |
| `tools/model3d/` | objetos 3D: `viewer/` (página do `redemoinho 3d`, `vendor/three` pinado, tokens da marca por CSS) `export.py` (nome, cor, metal e GLB a partir de build123d) e `check.py` (o spec JSON como teste: tamanhos, distâncias, interferência e z-fighting); guia em `docs/tools/model3d.md` |
| `tools/desktop-vm/` | VM vitrine (Arch + Sway) para Windows/macOS; lê `dotfiles/` e `brand/` como dado, sem root no host |
| `tools/secrets/` | escrita do cofre cifrado |
| `tools/threat-model/` | modelo de ameaça: `cli.py` (`fetch`, `import`, `validate`), pacote `threatmodel/`, catálogo gerado em `catalog/`, inventário `state-sources.yaml`; guia em `docs/tools/threat-model.md` |
| `tools/deploy-kit/` | motor de deploy LEGADO (pacote `deploy_kit`) usado por `hosts/`; o Ansible (`redemoinho deploy`) o substitui e a pasta sai do repo depois |
| `tools/<pasta>/tests/` | suíte da ferramenta, quando existe |
