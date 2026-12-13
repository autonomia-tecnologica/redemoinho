#!/bin/sh
# Monta o binário do publish em um arquivo só. Roda no CI (.github/workflows/publish-release.yml),
# da raiz do repo, num container Python fixado. Uso: build.sh <pasta de saída>
set -eu
out=$1
cli=$PWD/tools/desktop/redemoinho-cli
work=$(mktemp -d)
python3 -m venv "$work/venv"
"$work/venv/bin/pip" install -q --require-hashes -r "$cli/publish/requirements-build.txt"
# --runtime-tmpdir: o onefile se extrai a cada execução; /tmp é gravável pela sessão de IA (sec-201).
"$work/venv/bin/pyinstaller" --onefile --clean --noconfirm --log-level=WARN \
    --name=redemoinho-publish --runtime-tmpdir=/var/lib/redemoinho/run \
    --paths="$cli/publish" --paths="$cli" --add-data="$cli/i18n/pt-BR.json:i18n" \
    --distpath="$out" --workpath="$work/build" --specpath="$work" \
    "$cli/publish/redemoinho-publish"
(cd "$out" && sha256sum redemoinho-publish > redemoinho-publish.sha256)
