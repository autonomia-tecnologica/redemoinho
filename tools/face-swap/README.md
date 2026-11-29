# face-swap

Troca de rosto em vídeo com **vários rostos** (insightface + inswapper) e lipsync opcional (Wav2Lip).
Nada da demanda no código: fontes, modelos e pastas em `config.json` ou argumentos.

Instalar: `./setup.sh` (venv em `/mnt/Data/venvs/face-swap`). Wav2Lip: clonar o repo em `wav2lip_dir`
e baixar o checkpoint `wav2lip_gan.pth` (precisa de torch no `wav2lip_python`).

Fluxo (a LLM traduz o pedido em linguagem natural para estes comandos):

1. `face_swap.py faces -i URL_OU_ARQUIVO --at 1.0` — numera os rostos do quadro (esquerda → direita), salva `faces.png`.
2. `face_swap.py swap -i URL_OU_ARQUIVO --map 0=alice 1=bob --source alice=/foto/a.jpg --source bob=/foto/b.jpg`
   — cada rosto é seguido pelo embedding, então a ordem pode mudar durante o vídeo. Rosto sem mapa fica intacto.
   A boca continua a do vídeo original. `--start/--duration` para testar num trecho.
3. `face_swap.py lipsync -v swapped.mp4 -a fala.wav --face 0` — regrava a boca de **um** rosto por vez
   para casar com o áudio dado (rode de novo, encadeando, para o segundo rosto).

Fala integrada: `lipsync --text "..." --voice NOME` (ou `speak` sozinho) gera o áudio antes de casar a boca.
Vozes: catálogo Piper em `config.json > voices` (nome → `.onnx`), ou perfil clonado com
`--voice-sample minha.wav --consent` (XTTS, `pip install TTS`) — só a sua voz ou de quem autorizou.
Não há perfil de voz de terceiros.

Limites: Testar com `--duration 5` antes do vídeo inteiro.
Só com rostos de quem autorizou ou em paródia rotulada como conteúdo sintético.
