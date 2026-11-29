# dvd-rip

Rip e identificação de disco óptico (DVD, CD).

## Rip: copia tudo antes de converter

- Nunca converter lendo do leitor. DVD/CD de dados: `ddrescue -b 2048 -n /dev/sr0 <disco>.iso <disco>.map`,
  monta com `udisksctl loop-setup` e converte da imagem. CD de áudio: `cdparanoia` para WAV, depois converte.
- CD sai em **Opus 128 kbps**; o WAV intermediário é apagado. Capa em `.jpg` separado ao lado do áudio.

## Identificar coletânea: `identify_dvd.sh <dispositivo-ou-VIDEO_TS> [--out pasta]`

Pelo áudio (Shazam via `shazamio`), nunca OCR. Grava `identificacao.json` e `.tsv`.

- Nunca mono às cegas: coletânea costuma ter a música num canal só; o script usa o canal forte.
- Encarte, quando existe, manda: capítulo = faixa; o Shazam só completa.
- Shazam falhou: `--hints encarte.tsv` compara a letra transcrita (Whisper) com as do artista do encarte.
  Valor exato ou em branco; artista diferente do encarte não entra sozinho.
- Úteis: `--dry-run`, `--titles 1-14`, `--sample-at 60`, `--split-silence`, `--tracks PASTA`.
