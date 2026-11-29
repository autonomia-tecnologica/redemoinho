#!/usr/bin/env python3
"""Troca de rosto em vídeo com vários rostos, mais lipsync opcional.

  faces    mostra os rostos de um quadro, numerados da esquerda para a direita
  swap     troca rostos: --map 0=alice 1=bob (índice do rosto no quadro de referência = fonte)
  speak    gera fala a partir de texto (voz de catálogo Piper, ou perfil clonado da voz de quem autorizou)
  lipsync  regrava a boca de UM rosto para casar com um áudio ou com --text (gera a fala antes)

Nada da demanda fica no código: fontes, modelos e pastas vêm de config.json ou de argumentos.
Use só com rostos de quem autorizou, ou em paródia claramente rotulada como conteúdo sintético.
"""
import argparse
import json
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent


def load_config(path):
    cfg = json.loads(Path(path).read_text()) if Path(path).exists() else {}
    return cfg


def fetch_input(src, work):
    """URL vai pelo yt-dlp; caminho local passa direto."""
    if not src.startswith(("http://", "https://")):
        return Path(src)
    work.mkdir(parents=True, exist_ok=True)
    out = work / "input.mp4"
    if not out.exists():
        subprocess.run(["yt-dlp", "-f", "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b",
                        "--merge-output-format", "mp4", "-o", str(out), src], check=True)
    return out


def providers(cfg):
    import onnxruntime as ort
    have = ort.get_available_providers()
    return [p for p in cfg.get("providers", []) if p in have] or ["CPUExecutionProvider"]


def get_analyser(cfg):
    from insightface.app import FaceAnalysis
    models = Path(cfg["models_dir"])
    models.mkdir(parents=True, exist_ok=True)
    app = FaceAnalysis(name="buffalo_l", root=str(models), providers=providers(cfg))
    size = int(cfg.get("det_size", 640))
    app.prepare(ctx_id=0, det_size=(size, size))
    return app


def get_swapper(cfg):
    import insightface
    path = Path(cfg["models_dir"]) / "inswapper_128.onnx"
    if not path.exists():
        print(f"baixando {path.name}...", file=sys.stderr)
        urllib.request.urlretrieve(cfg["inswapper_url"], path)
    return insightface.model_zoo.get_model(str(path), providers=providers(cfg))


def read_frame_at(video, seconds):
    cap = cv2.VideoCapture(str(video))
    cap.set(cv2.CAP_PROP_POS_MSEC, seconds * 1000)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        sys.exit(f"não consegui ler o quadro em {seconds}s")
    return frame


def sorted_faces(app, frame):
    return sorted(app.get(frame), key=lambda f: f.bbox[0])  # esquerda -> direita


def center(bbox):
    return np.array([(bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2])


class Tracker:
    """Liga cada rosto detectado a um rosto de referência: embedding primeiro, proximidade como reserva."""

    def __init__(self, refs, threshold):
        self.refs = {i: f.normed_embedding for i, f in refs.items()}
        self.last = {i: center(f.bbox) for i, f in refs.items()}
        self.threshold = threshold

    def assign(self, faces):
        out, used = {}, set()
        pairs = sorted(((float(np.dot(f.normed_embedding, e)), i, r)
                        for i, f in enumerate(faces) for r, e in self.refs.items()), reverse=True)
        for score, i, r in pairs:
            if i not in out and r not in used and score >= self.threshold:
                out[i] = r
                used.add(r)
        for i, f in enumerate(faces):
            if i in out:
                continue
            width = f.bbox[2] - f.bbox[0]
            best = min(((np.linalg.norm(center(f.bbox) - c), r) for r, c in self.last.items()
                        if r not in used), default=None)
            if best and best[0] < width:
                out[i] = best[1]
                used.add(best[1])
        for i, r in out.items():
            self.last[r] = center(faces[i].bbox)
        return out


class Writer:
    """Escreve quadros BGR num MP4 via ffmpeg, com o áudio de `audio_src` (opcional)."""

    def __init__(self, path, w, h, fps, audio_src=None, start=0.0, duration=None):
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
               "-s", f"{w}x{h}", "-r", str(fps), "-i", "-"]
        if audio_src:
            if start:
                cmd += ["-ss", str(start)]
            if duration:
                cmd += ["-t", str(duration)]
            cmd += ["-i", str(audio_src), "-map", "0:v", "-map", "1:a?", "-c:a", "aac", "-shortest"]
        cmd += ["-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", str(path)]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    def write(self, frame):
        self.proc.stdin.write(np.ascontiguousarray(frame).tobytes())

    def close(self):
        self.proc.stdin.close()
        self.proc.wait()


def iter_frames(video, start=0.0, duration=None):
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000)
    limit = int(duration * fps) if duration else None
    n = 0
    while limit is None or n < limit:
        ok, frame = cap.read()
        if not ok:
            break
        yield frame
        n += 1
    cap.release()


def video_info(video):
    cap = cv2.VideoCapture(str(video))
    info = (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
            cap.get(cv2.CAP_PROP_FPS) or 30)
    cap.release()
    return info


def parse_map(items):
    pairs = {}
    for item in items:
        idx, _, name = item.partition("=")
        if not name:
            sys.exit(f"--map espera INDICE=nome, recebi '{item}'")
        pairs[int(idx)] = name
    return pairs


def resolve_sources(cfg, extra, app):
    paths = dict(cfg.get("sources", {}))
    for item in extra or []:
        name, _, p = item.partition("=")
        paths[name] = p
    faces = {}
    for name, p in paths.items():
        img = cv2.imread(str(Path(p).expanduser()))
        if img is None:
            continue
        found = app.get(img)
        if found:
            faces[name] = max(found, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
    return faces


def cmd_faces(args, cfg):
    work = Path(cfg["output_dir"])
    video = fetch_input(args.input, work)
    app = get_analyser(cfg)
    frame = read_frame_at(video, args.at)
    faces = sorted_faces(app, frame)
    for i, f in enumerate(faces):
        x1, y1, x2, y2 = map(int, f.bbox)
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 3)
        cv2.putText(frame, str(i), (x1, max(y1 - 10, 30)), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (0, 255, 0), 4)
        print(f"rosto {i}: x={x1}..{x2} y={y1}..{y2}")
    out = work / "faces.png"
    cv2.imwrite(str(out), frame)
    print(f"{len(faces)} rosto(s) em {args.at}s -> {out}")


def cmd_swap(args, cfg):
    work = Path(cfg["output_dir"])
    work.mkdir(parents=True, exist_ok=True)
    video = fetch_input(args.input, work)
    mapping = parse_map(args.map)
    app, swapper = get_analyser(cfg), get_swapper(cfg)
    sources = resolve_sources(cfg, args.source, app)
    missing = {n for n in mapping.values() if n not in sources}
    if missing:
        sys.exit(f"fonte sem imagem ou sem rosto detectado: {', '.join(sorted(missing))}")
    ref_faces = sorted_faces(app, read_frame_at(video, args.ref_at))
    refs = {i: ref_faces[i] for i in mapping if i < len(ref_faces)}
    if len(refs) != len(mapping):
        sys.exit(f"o quadro de referência tem {len(ref_faces)} rosto(s); rode `faces` e confira os índices")
    tracker = Tracker(refs, float(cfg.get("similarity_threshold", 0.35)))
    w, h, fps = video_info(video)
    out = Path(args.output) if args.output else work / "swapped.mp4"
    writer = Writer(out, w, h, fps, audio_src=video, start=args.start, duration=args.duration)
    for n, frame in enumerate(iter_frames(video, args.start, args.duration)):
        faces = app.get(frame)
        for i, ref in tracker.assign(faces).items():
            frame = swapper.get(frame, faces[i], sources[mapping[ref]], paste_back=True)
        writer.write(frame)
        if n % 50 == 0:
            print(f"quadro {n}", file=sys.stderr)
    writer.close()
    print(f"pronto: {out}")


def track_box(video, app, ref_face, ref_at, step, margin):
    """União das caixas do rosto de referência ao longo do vídeo, com margem."""
    tracker = Tracker({0: ref_face}, 0.35)
    boxes = []
    for n, frame in enumerate(iter_frames(video)):
        if n % step:
            continue
        faces = app.get(frame)
        for i, _ in tracker.assign(faces).items():
            boxes.append(faces[i].bbox)
    if not boxes:
        sys.exit("não achei o rosto de referência no vídeo")
    b = np.array(boxes)
    x1, y1, x2, y2 = b[:, 0].min(), b[:, 1].min(), b[:, 2].max(), b[:, 3].max()
    mw, mh = (x2 - x1) * margin, (y2 - y1) * margin
    return x1 - mw, y1 - mh, x2 + mw, y2 + mh



def make_speech(cfg, text, voice, sample, consent, out):
    """Texto -> WAV. Voz de catálogo (Piper) ou perfil clonado (XTTS) só de amostra autorizada."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if sample:
        if not consent:
            sys.exit("--voice-sample exige --consent: a amostra tem de ser da sua voz ou de quem autorizou")
        from TTS.api import TTS
        tts = TTS(cfg.get("xtts_model", "tts_models/multilingual/multi-dataset/xtts_v2"))
        tts.tts_to_file(text=text, speaker_wav=str(Path(sample).expanduser()),
                        language=cfg.get("language", "pt"), file_path=str(out))
        return out
    model = cfg.get("voices", {}).get(voice or cfg.get("default_voice", ""))
    if not model:
        sys.exit(f"voz '{voice}' não está em config.json > voices (nome -> modelo .onnx do Piper)")
    subprocess.run([cfg.get("piper_bin", "piper"), "--model", str(Path(model).expanduser()),
                    "--output_file", str(out)], input=text.encode(), check=True)
    return out


def read_text(args):
    if args.text_file:
        return Path(args.text_file).read_text().strip()
    return args.text


def cmd_speak(args, cfg):
    out = args.output or Path(cfg["output_dir"]) / "speech.wav"
    make_speech(cfg, read_text(args), args.voice, args.voice_sample, args.consent, out)
    print(f"pronto: {out}")


def cmd_lipsync(args, cfg):
    work = Path(cfg["output_dir"])
    work.mkdir(parents=True, exist_ok=True)
    video = Path(args.video)
    w, h, fps = video_info(video)
    if args.text or args.text_file:
        args.audio = str(make_speech(cfg, read_text(args), args.voice, args.voice_sample,
                                     args.consent, work / "speech.wav"))
    if not args.audio:
        sys.exit("passe -a AUDIO ou --text/--text-file")
    if args.box:
        x1, y1, bw, bh = map(float, args.box.split(","))
        box = (x1, y1, x1 + bw, y1 + bh)
    else:
        app = get_analyser(cfg)
        faces = sorted_faces(app, read_frame_at(video, args.ref_at))
        if args.face >= len(faces):
            sys.exit(f"o quadro tem {len(faces)} rosto(s); rode `faces` e confira o índice")
        box = track_box(video, app, faces[args.face], args.ref_at, args.step, args.margin)
    x1 = max(int(box[0]) // 2 * 2, 0)
    y1 = max(int(box[1]) // 2 * 2, 0)
    x2 = min(int(box[2]) // 2 * 2, w // 2 * 2)
    y2 = min(int(box[3]) // 2 * 2, h // 2 * 2)
    cw, ch = x2 - x1, y2 - y1

    crop = work / "lipsync_crop.mp4"
    audio_len = float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", args.audio]))
    writer = Writer(crop, cw, ch, fps)
    for frame in iter_frames(video, duration=audio_len):
        writer.write(frame[y1:y2, x1:x2])
    writer.close()

    wav = Path(cfg["wav2lip_dir"])
    synced = work / "lipsync_crop_out.mp4"
    subprocess.run([cfg.get("wav2lip_python", "python3"), "inference.py",
                    "--checkpoint_path", cfg["wav2lip_checkpoint"], "--face", str(crop.resolve()),
                    "--audio", str(Path(args.audio).resolve()), "--outfile", str(synced.resolve())],
                   cwd=wav, check=True)

    mask = np.zeros((ch, cw), np.float32)
    cv2.ellipse(mask, (cw // 2, ch // 2), (int(cw * 0.45), int(ch * 0.47)), 0, 0, 360, 1.0, -1)
    mask = cv2.GaussianBlur(mask, (0, 0), max(cw, ch) * 0.04)[..., None]
    out = Path(args.output) if args.output else work / "lipsynced.mp4"
    writer = Writer(out, w // 2 * 2, h // 2 * 2, fps, audio_src=args.audio)
    for orig, new in zip(iter_frames(video), iter_frames(synced)):
        new = cv2.resize(new, (cw, ch))
        region = orig[y1:y2, x1:x2].astype(np.float32)
        orig[y1:y2, x1:x2] = (new * mask + region * (1 - mask)).astype(np.uint8)
        writer.write(orig[:h // 2 * 2, :w // 2 * 2])
    writer.close()
    print(f"pronto: {out}")


def add_speech_args(sp):
    sp.add_argument("--text", help="fala a gerar")
    sp.add_argument("--text-file", help="arquivo com a fala")
    sp.add_argument("--voice", help="voz de catálogo, nome em config.json > voices")
    sp.add_argument("--voice-sample", help="WAV de 6-30 s da SUA voz (ou de quem autorizou) para clonar")
    sp.add_argument("--consent", action="store_true", help="confirma que a amostra é sua ou autorizada")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=str(HERE / "config.json"))
    sub = p.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("faces", help="numera os rostos de um quadro")
    f.add_argument("-i", "--input", required=True, help="arquivo ou URL")
    f.add_argument("--at", type=float, default=1.0, help="segundo do quadro")

    s = sub.add_parser("swap", help="troca rostos")
    s.add_argument("-i", "--input", required=True, help="arquivo ou URL")
    s.add_argument("--map", nargs="+", required=True, metavar="INDICE=nome")
    s.add_argument("--source", action="append", metavar="nome=foto", help="repetível; soma-se a config.json")
    s.add_argument("--ref-at", type=float, default=1.0, help="segundo em que os índices valem")
    s.add_argument("--start", type=float, default=0.0)
    s.add_argument("--duration", type=float)
    s.add_argument("-o", "--output")

    k = sub.add_parser("speak", help="gera fala a partir de texto")
    add_speech_args(k)
    k.add_argument("-o", "--output")

    l = sub.add_parser("lipsync", help="casa a boca de um rosto com um áudio")
    l.add_argument("-v", "--video", required=True, help="vídeo já trocado")
    l.add_argument("-a", "--audio", help="áudio pronto; ou use --text")
    add_speech_args(l)
    l.add_argument("--face", type=int, default=0, help="índice do rosto no quadro de referência")
    l.add_argument("--ref-at", type=float, default=1.0)
    l.add_argument("--box", help="x,y,largura,altura fixos, em vez de rastrear o rosto")
    l.add_argument("--margin", type=float, default=0.3)
    l.add_argument("--step", type=int, default=5, help="analisa 1 a cada N quadros")
    l.add_argument("-o", "--output")

    args = p.parse_args()
    cfg = load_config(args.config)
    {"faces": cmd_faces, "swap": cmd_swap, "speak": cmd_speak, "lipsync": cmd_lipsync}[args.cmd](args, cfg)


if __name__ == "__main__":
    main()
