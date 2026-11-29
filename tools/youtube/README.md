# youtube

`create_playlist.sh <DISCO>.json --out <DISCO>-playlist.json --markdown`: playlist de disco físico no YouTube.

- Nasce **não listada** e sem colaboradores; o link vai para `Biblioteca/Música/Playlists/Variados/CDs e DVDs.md`.
- O JSON do disco tem `titulo`, `descricao` e `faixas` (`artista`, `musica`, `video_id`) na ordem do disco.
- `--buscar "Artista Música"` lista candidatos; `--resolver` preenche `video_id` (revisar antes); `--dry-run`.
- Prefira canal oficial/VEVO. Parou no meio: `--playlist-id <ID>` retoma sem duplicar.
- Auth: `~/.config/ytmusicapi/oauth.json` e `~/.youtubekey` (ambos `600`).
