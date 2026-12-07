# deps

Dependências do núcleo, por assunto. Código externo é bem-vindo em qualquer linguagem e contexto, mas
só entra com a aprovação do dono (decisão no [`ARCH.md`](architecture.md)): a sessão propõe o pacote, com a
finalidade, a licença, a procedência e a alternativa sem ele, e só o declara aqui depois da resposta.
Cada pacote tem, na linha de cima, um comentário com a finalidade (para que serve aqui); o freio é
`tests/test_development.py`.

Dependências de sistema, por assunto. `make deps` lê só
[`arch.txt`](../deps/arch.txt) e instala com `pacman -S --needed`; os outros arquivos são
para quando a tarefa pede aquilo (lint, build de APK, cofre/scan).

| arquivo | quando | pacotes |
|---|---|---|
| [`arch.txt`](../deps/arch.txt) | `make test`, `make check` e a CI | python, python-pillow, python-cryptography, python-pytest, python-yaml, git, make, diffutils, librsvg, imagemagick, python-fonttools, age, sops, ansible-core |
| [`dev.txt`](../deps/dev.txt) | `make lint` e a CI | ruff, mypy, shellcheck |
| [`python.txt`](../deps/python.txt) | scripts e ferramentas em Python | python-yaml, python-pillow, python-cryptography, python-pytest, python-textual (a tela de `redemoinho backlog`; os testes da tela pulam sem ele) |
| [`android.txt`](../deps/android.txt) | `make apks` | jdk-openjdk e o Android SDK (platforms/android-35, build-tools/35.0.0) |
| [`cad.txt`](../deps/cad.txt) | gerar objetos 3D (`tools/model3d/export.py`) | build123d, do **pip**, num ambiente isolado em `~/.local/share/redemoinho/cad-env` (não é `make deps`) |
| [`mitre-attack.txt`](../deps/mitre-attack.txt) | `make threat-model-fetch` (modelo de ameaça) | pacote bruto, não é pacman: o STIX 2.1 do MITRE ATT&CK (Enterprise e Mobile) na release fixa, com URL e sha256; baixa para `frameworks/mitre-attack/<versão>/`, fora do git |
| [`secrets.txt`](../deps/secrets.txt) | cofre sops/age, `make secrets`, popup de segredo | sops, age, gitleaks, zenity |
| [`vm.txt`](../deps/vm.txt) | catálogo, download e checksum do `redemoinho vm` | jq, curl, libarchive e o quickget 4.9.10 fixado (extraído sem root por `redemoinho vm deps`) |
| [`ohmyzsh.txt`](../deps/ohmyzsh.txt) | clone do oh-my-zsh pela role `desktop_dotfiles` (tag `ohmyzsh`) | git clone raso de `https://github.com/ohmyzsh/ohmyzsh.git` (MIT), só quando falta; atualizar é `omz update` |

Só pacote do repositório oficial do Arch entra nas listas de pacote (pacman). Pacote de pip entra em lista
próprio (`cad.txt`), com versão exata e ambiente isolado, nunca no Python do sistema. O Android SDK
não é pacote oficial: as instruções ficam em comentário no `android.txt`.
