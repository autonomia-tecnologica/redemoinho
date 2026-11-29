#!/usr/bin/with-contenv bash
# Subtitles 1.6.2 ainda aponta o provider animetosho para animetosho.org, que mudou
# para animetosho.net: o feed virou feed.animetosho.net e a URL de cada anexo de
# legenda agora vem no campo `url` da resposta. Idempotente; roda a cada start do
# container (também sobe o timeout de 10s para 30s). Sai sozinho quando uma imagem nova já trouxer a correção.
f=/app/subtitles/bin/custom_libs/subliminal_patch/providers/animetosho.py
[ -f "$f" ] || exit 0
python3 - "$f" <<'P'
import sys
p = sys.argv[1]
s = open(p).read()
o = s
s = s.replace("https://feed.animetosho.org/json", "https://feed.animetosho.net/json")
s = s.replace(
    "storage_download_url + '{}/{}.xz'.format(hex_id, subtitle_file['id']),",
    "subtitle_file.get('url') or (storage_download_url + '{}/{}.xz'.format(hex_id, subtitle_file['id'])),",
)
# O servidor do feed é lento/instável (Cloudflare 522); 10s estoura à toa.
s = s.replace("timeout=10", "timeout=30")
if s != o:
    open(p, "w").write(s)
    print("animetosho patch aplicado")
P
