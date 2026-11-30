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
| `atchi/` | assistente de linha de comando: organiza arquivos (`Arquivos/`) e tabelas JSON (`Tabelas/`), com o Jev como único serviço e schema opcional |
| `bitwarden/` | normaliza o cofre Bitwarden (funde duplicatas, arruma nome, URL e CPF) e lista contas repetidas sem mostrar senha |
| `cli/` | `redemoinho`: dispatcher central com allowlist explícita em `commands.json`; nomes desconhecidos não executam nada |
| `dvd-rip/` | `rip_dvd.py` converte títulos de DVD para x265 MKV, tudo por disco em `config.json`; `identify_dvd.py` identifica as músicas de um DVD de coletânea pelo áudio |
| `eink-badger/` | firmware MicroPython do crachá e-ink (Badger 2040) e a leitura do sensor BME280 |
| `face-swap/` | `face_swap.py`: troca de rosto em vídeo com vários rostos (`faces` numera, `swap` troca por mapa `índice=nome`), fala por TTS (`speak`) e lipsync com Wav2Lip; fontes e modelos em `config.json` |
| `fractals/` | `fractals.py`: folhas de fractal para impressão em A4, app Qt de um arquivo só |
| `garmin/` | `garmin_client.py` lê atividades e faz backup dos treinos; `push_workouts.py` envia os treinos de musculação ao Garmin Connect |
| `gmail-clean-old/` | move para a Lixeira, por IMAP, as conversas do Gmail pesadas e antigas |
| `google-photos-solo/` | acha, offline, fotos do Google Takeout em que aparecem pessoas sozinhas, para revisar e apagar em massa |
| `industrial-visualizer/` | `visualizer.py` gera MP4 480p24 monocromático a partir de um áudio/vídeo, com cenas de 60 s derivadas do som e transições suaves; `--full` renderiza a faixa inteira em background (systemd) e `--status` mostra o progresso; tudo por argumento ou `config.json` |
| `karaoke-cdg/` | cruza o acervo do Rigmar com o ranking do MML e extrai só os `.cdg` que estão nele |
| `karaoke-party/` | `party.sh`: leva uma música ao UltraStar Play do S24, uma por vez, com aviso no celular |
| `minecraft-floorplan/` | `floorplan_to_datapack.py`: transforma a planta do cad-generator (cômodos em metros) num datapack que constrói o apartamento no mundo do Minecraft uma vez, ao entrar; escala, posição, portas e blocos em `config.json` |
| `mitdocs-catalog/` | gera a base navegável do Pajero TR4 (em `Biblioteca/Vida pessoal/Carro/TR4/`) a partir da raspagem do MitDocs |
| `nikon-d7100-manager/` | lê e compara, por USB (PTP via gphoto2), os ajustes que a Nikon D7100 expõe: `dump` salva em JSON, `diff` mostra o que mudou entre dois dumps |
| `music/` | biblioteca de música: `library/` (monta o `biblioteca.json`, capas, sincroniza o SD card e o S24), `chords/` (importa cifras para Markdown), `download-spotdl.py` (serviço que completa cada década do ranking até 500, com comparação tolerante, `--status` por década e `desistidas.tsv`; unit em `hosts/desktop/systemd/spotdl-meta.service`) e `links.py` |
| `music/bpm/` | `bpm_catalog.py` mede o BPM por faixa (Deezer como pré-filtro, medição por segmento de 30 s com o `pace.py`) monta a playlist de corrida por janela de minutos e a une num MP3 contínuo com BPM único (`mix`, em `mixer.py`); dado em `Biblioteca/Música/BPM/bpm.json`, régua e faixas em `config.json` |
| `photo-to-ascii/` | converte uma foto em arte ASCII para impressão (PDF/PNG) |
| `photos-videos-backup/` | arquivar, normalizar e corrigir datas de fotos e vídeos nos backups |
| `prompt-mining/` | `prompt_mining.py`: limpa o histórico do Claude Code (tira palavrão, mascara segredo) e destila um prompt de tom de voz e os pedidos recorrentes mais valiosos para a roda de prompts do workspace (`clean`, `tone`, `requests`, `export`) |
| `reactive-wallpaper/` | papel de parede do Plasma (KPackage): campo de partículas em shader que reage ao mouse; pacote em `dev.Fulano Exemplo.reactive/` |
| `room-calculator/` | `room_calculator.py`: app Tkinter que lê um CSV de paredes (`cômodo, x1, y1, x2, y2`, em metros), desenha a planta e calcula as áreas |
| `roms-1g1r/` | aplica o set 1G1R nas ROMs: casa por CRC, troca o set antigo e repassa a mídia |
| `secrets/` | `request-secret.sh`: abre o popup e grava o segredo cifrado em `dotfiles/secrets.enc.yaml` |
| `subtitle-suffix/` | `rename_suffix.py` tira o sufixo `.pt-BR` das legendas (`Nome.pt-BR.srt` vira `Nome.srt`, igual ao vídeo); `--file` é o modo que o pós-processamento do Subtitles chama, sem argumento varre as pastas de `config.json`; nunca sobrescreve |
| `text-review/` | `review.py`: corretor do fluxo de escrita no micro; aplica só o que está em `Biblioteca/Escrita/Regras de revisão.yaml` e mostra a gramática sem aplicar |
| `waydroid/` | `waydroid-apk.sh`: instala e abre os APKs da suíte no Waydroid do desktop, sem root; `status`, `install`, `list`, `launch` e `test`, com os pacotes lidos do APK ou de `packages.json` |
| `ai-workspace/` | controla o ambiente de trabalho (harness, config, hooks, backlog e worktrees); migrado do repo próprio com histórico; a config mora em `~/.config/ai-workspace/config.yaml` |
| `youtube/` | `create_playlist.py`: cria playlist não listada no YouTube a partir de um JSON de faixas |
