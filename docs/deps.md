# deps

Dependências por ecossistema. Código externo é bem-vindo em qualquer linguagem e contexto, mas
só entra com a aprovação do dono (decisão no [`ARCH.md`](architecture.md)): a sessão propõe o pacote, com a
finalidade, a licença, a procedência e a alternativa sem ele, e só o declara aqui depois da resposta.
Cada pacote aparece uma vez, no arquivo do seu ecossistema, com o comentário de finalidade na linha
de cima; o freio é `tests/test_development.py`.

`deps/arch/` é pacote do Arch Linux base, `deps/python/` é pacote de pip num ambiente isolado e
`deps/pins/` é entrada buscada com URL/sha256 ou git, não pacote. `make deps` lê só
[`arch/core.txt`](../deps/arch/core.txt) e instala com `pacman -S --needed`; os outros arquivos são
para quando a tarefa pede aquilo (lint, cofre/scan, APK, VM).

| arquivo | quando | itens |
|---|---|---|
| [`arch/core.txt`](../deps/arch/core.txt) | `make deps`, `make test`, `make check` e a CI | python, python-pillow, python-cryptography, python-pytest, python-yaml, python-textual, git, make, diffutils, librsvg, imagemagick, python-fonttools, ansible-core |
| [`arch/dev.txt`](../deps/arch/dev.txt) | `make lint` e a CI | ruff, mypy, shellcheck, aspell, aspell-en |
| [`arch/security.txt`](../deps/arch/security.txt) | cofre sops/age, `make secrets`, popup de segredo | sops, age, gitleaks, zenity |
| [`arch/android.txt`](../deps/arch/android.txt) | `make apks` | jdk-openjdk e kotlin; o Android SDK (platforms/android-35, build-tools/35.0.0) fica em comentário |
| [`ansible/requirements.yml`](../ansible/requirements.yml) | `make deps-ansible`; todo `redemoinho deploy` | coleção do Galaxy com versão exata: `community.sops` 2.5.1 (lookup do cofre sops, role `secrets`) |
| [`arch/vm.txt`](../deps/arch/vm.txt) | catálogo, download e checksum do `redemoinho vm` | jq, curl, libarchive |
| [`python/cad.txt`](../deps/python/cad.txt) | gerar objetos 3D (`tools/desktop/redemoinho-cli/3d/export.py`) | build123d, do **pip**, num ambiente isolado em `~/.local/share/redemoinho/cad-env` (não é `make deps`) |
| [`pins/mitre-attack.txt`](../deps/pins/mitre-attack.txt) | `make threat-model-fetch` (modelo de ameaça) | pin do STIX 2.1 do MITRE ATT&CK (Enterprise e Mobile) na release fixa, com URL e sha256; baixa para `frameworks/mitre-attack/<versão>/`, fora do git |
| [`pins/ohmyzsh.txt`](../deps/pins/ohmyzsh.txt) | clone do oh-my-zsh pela role `desktop_dotfiles` (tag `ohmyzsh`) | pin git de `https://github.com/ohmyzsh/ohmyzsh.git` (MIT), clone raso só quando falta; atualizar é `omz update` |
| [`pins/quickget.txt`](../deps/pins/quickget.txt) | `redemoinho vm deps` | pin do quickget/quickemu 4.9.10, com URL e sha256, extraído sem root |

Coleção do Ansible não é pacote do Arch: o dono é `ansible/requirements.yml`, com versão exata, e
`make deps-ansible` instala no usuário. Sem ela o `redemoinho deploy` para no role `secrets`.

Só pacote do repositório oficial do Arch entra nas listas `deps/arch/*.txt`. Pacote de pip entra em
`deps/python/`, com versão exata e ambiente isolado, nunca no Python do sistema. O Android SDK
não é pacote oficial: as instruções ficam em comentário no `arch/android.txt`. `deps/pins/` guarda o
que é buscado por URL/sha256 ou clone git, não um pacote instalado pelo gerenciador.
