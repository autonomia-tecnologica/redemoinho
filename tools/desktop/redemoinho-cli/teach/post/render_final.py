#!/usr/bin/env python3
"""Render final em camadas: cortes do projeto do Kdenlive, fundo de interlúdio, clipes com alfa e áudio.

    python3 post/render_final.py projeto.kdenlive edicao.json saida.mp4 --clips anim/clips [--preview]

- Os cortes vêm da primeira trilha de vídeo do projeto (vinheta incluída), então o que for ajustado no
  Kdenlive vale no render. O projeto não é alterado.
- edicao.json: lista de {"at": segundo da timeline, "clip": nome, "backdrop": bool}. O clipe é
  <clips>/<name>.webm (VP9 com alfa) e dura o que o arquivo dura.
- backdrop: enquanto o clipe está na tela, a câmera desfocada e dessaturada fica a 30% sobre o fundo
  da marca, com 0,6 s de fade na entrada e na saída. Clipes encostados compartilham o mesmo fundo.
- Sem backdrop (cartão de texto), a câmera fica nítida.
- --preview gera 480p30 para revisão.
- O preset de cor da câmera (assets/grade-preset.json, via post/grade.py) é aplicado sempre, só à câmera;
  --no-grade desliga.
- O render é recusado se faltar alguma animação da pasta `anim/` da aula; --no-anim é o pedido explícito.
- --sharpen reforça a nitidez da câmera (foco levemente fora); os clipes por cima não mudam.

O vídeo sai em pedaços renderizados em paralelo e unidos sem recodificar; o áudio sai numa passada só.
"""
import argparse
import json
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from teach import config  # noqa: E402
from polish import duration_of, graph, run  # noqa: E402
import grade  # noqa: E402

INTERLUDE = Path(__file__).resolve().parent.parent / "assets/interlude-at-dark.png"
SHARPEN = "unsharp=7:7:1.2:5:5:0,cas=0.4,"  # só máscara de nitidez: nada é reconstruído
FPS = 60  # grade da timeline
FADE = 0.6
CHUNK = 20 * FPS


def clock_frames(clock):
    """Relógio `hh:mm:ss.mmm` (projeto salvo pelo Kdenlive) ou quadros inteiros (projeto do `edit`)."""
    if ":" not in clock:
        return int(clock)
    hours, minutes, seconds = clock.split(":")
    return round((int(hours) * 3600 + int(minutes) * 60 + float(seconds)) * FPS)


def project_cuts(path):
    """[(arquivo, quadro inicial, quadros)] da primeira playlist com trechos, na ordem da timeline."""
    root = ElementTree.parse(path).getroot()
    resources = {}
    for node in root:
        resource = node.find("property[@name='resource']")
        if node.tag in ("chain", "producer") and resource is not None:
            resources[node.get("id")] = resource.text
    for playlist in root.iter("playlist"):
        if playlist.get("id") == "main_bin" or playlist.find("entry") is None:
            continue
        cuts = []
        for node in playlist:
            if node.tag == "blank":
                raise SystemExit("a trilha de vídeo tem espaço vazio; feche o buraco antes do render")
            if node.tag == "entry":
                start = clock_frames(node.get("in"))
                cuts.append((resources[node.get("producer")], start, clock_frames(node.get("out")) + 1 - start))
        return cuts
    raise SystemExit("projeto sem trechos")


def lesson_anim_dir(project):
    """O projeto mora em <output_dir>/<lesson>/edicao/; as animações, na pasta `anim/` da aula."""
    return config.scripts_dir() / Path(project).resolve().parent.parent.name / "anim"


def check_animations(anim, events):
    """Recusa o render que deixaria de fora uma animação feita para a aula."""
    listing = anim / "edicao.json"
    expected = {p.stem for p in (anim / "clips").glob("*.webm")}
    if listing.is_file():
        expected |= {e["clip"] for e in json.loads(listing.read_text(encoding="utf-8"))}
    missing = sorted(expected - {e["clip"] for e in events})
    if missing:
        raise SystemExit(f"animações da aula fora do render: {', '.join(missing)}\n"
                         f"use {listing} e --clips {anim / 'clips'}; para render sem elas, --no-anim")
    if not expected and (anim / "canvas").is_dir():
        raise SystemExit(f"há cenas em {anim / 'canvas'} sem clipe gerado; gere os clipes ou use --no-anim")


def even(frame):
    """O preview sai a 30 fps: limites pares evitam que o arredondamento acumule entre pedaços."""
    return frame - frame % 2


def backdrop_windows(events):
    """Une os intervalos com fundo que se encostam (folga menor que os dois fades)."""
    windows = []
    for start, end in sorted((e["start"], e["end"]) for e in events if e.get("backdrop")):
        if windows and start - windows[-1][1] < 2 * FADE * FPS:
            windows[-1][1] = max(windows[-1][1], end)
        else:
            windows.append([start, end])
    return windows


def plan_chunks(total, events):
    """[(início, fim, janela de fundo ou None)]: cada janela é um pedaço; o resto, pedaços de até CHUNK."""
    special = [(a, b, True) for a, b in backdrop_windows(events)]
    special += [(e["start"], e["end"], False) for e in events
                if not e.get("backdrop") and not any(a <= e["start"] < b for a, b, _ in special)]
    chunks, at = [], 0
    for start, end, backdrop in sorted(special):
        if start < at:
            raise SystemExit("cartões sobrepostos na edição")
        chunks += [(a, min(a + CHUNK, start), None) for a in range(at, start, CHUNK)]
        chunks.append((start, end, (start, end) if backdrop else None))
        at = end
    chunks += [(a, min(a + CHUNK, total), None) for a in range(at, total, CHUNK)]
    return chunks


def pieces(cuts, start, end):
    """Trechos de arquivo (arquivo, quadro, quadros) que formam o intervalo [start, end) da timeline."""
    out, at = [], 0
    for source, first, length in cuts:
        a, b = max(start, at), min(end, at + length)
        if a < b:
            out.append((source, first + a - at, b - a))
        at += length
    return out


def is_camera(source, cuts):
    """A primeira entrada é a vinheta, que já é nítida."""
    return source != cuts[0][0]


def render_chunk(job):
    out, start, end, window, cuts, events, a = job
    width, height, fps = (854, 480, 30) if a.preview else (1920, 1080, 60)
    length = (end - start) / FPS
    inputs, chains, count = [], [], 0
    for source, first, frames in pieces(cuts, start, end):
        inputs += ["-ss", f"{first / FPS:.4f}", "-t", f"{(frames + 4) / FPS:.4f}", "-i", source]
        chains.append(f"[{count}:v]fps={FPS},trim=end_frame={frames},setpts=PTS-STARTPTS,"
                      f"{grade.filter_chain() if a.grade and is_camera(source, cuts) else ''}"
                      f"{SHARPEN if a.sharpen and is_camera(source, cuts) else ''}"
                      f"scale={width}:{height},setsar=1,format=yuv420p[p{count}]")
        count += 1
    joined = "".join(f"[p{i}]" for i in range(count))
    chains.append(f"{joined}concat=n={count}:v=1:a=0,fps={fps}[base]")
    last = "base"
    if window:
        inputs += ["-loop", "1", "-framerate", str(fps), "-i", a.bg]
        chains.append(f"[{count}:v]scale=480:270,format=rgba[bg]")
        chains.append("[base]split[sharp][b0]")
        chains.append("[b0]scale=480:270,gblur=sigma=14:steps=3,hue=s=0.25,format=rgba,"
                      "colorchannelmixer=aa=0.30[soft]")
        chains.append(f"[bg][soft]overlay=shortest=1,scale={width}:{height}:flags=bicubic,format=yuva420p,"
                      f"fade=t=in:st=0:d={FADE}:alpha=1,fade=t=out:st={length - FADE:.3f}:d={FADE}:alpha=1[back]")
        chains.append("[sharp][back]overlay=eof_action=pass[withback]")
        last, count = "withback", count + 1
    for number, event in enumerate(e for e in events if start <= e["start"] < end):
        offset = (event["start"] - start) / FPS
        inputs += ["-c:v", "libvpx-vp9", "-i", event["file"]]
        chains.append(f"[{count}:v]scale={width}:{height},fps={fps},setpts=PTS-STARTPTS+{offset:.4f}/TB[c{number}]")
        chains.append(f"[{last}][c{number}]overlay=eof_action=pass[o{number}]")
        last, count = f"o{number}", count + 1
    quality = ["-crf", "28", "-preset", "veryfast"] if a.preview else ["-crf", "18", "-preset", "medium"]
    run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(chains),
         "-map", f"[{last}]", "-an", "-frames:v", str((end - start) * fps // FPS), "-r", str(fps),
         "-c:v", "libx264", *quality, "-pix_fmt", "yuv420p", out])
    return out


def render_audio(cuts, out, lufs, tmp):
    """Mesma cadeia do polish: o take é normalizado em duas passadas e a vinheta entra como está."""
    vignette, take = cuts[0], cuts[1:]
    sources = {source for source, _, _ in take}
    if len(sources) != 1 or vignette[0] in sources:
        raise SystemExit("esperado: a vinheta seguida de trechos de uma única gravação")
    source = sources.pop()
    segs = [(first / FPS, (first + frames) / FPS) for _, first, frames in take]
    script = Path(tmp) / "audio.txt"
    base = f"loudnorm=I={lufs}:TP=-1.5:LRA=11"
    script.write_text(graph(segs, False, None, base + ":print_format=json", video=False))
    err = run(["ffmpeg", "-hide_banner", "-nostats", "-i", source, "-/filter_complex", str(script),
               "-map", "[outa]", "-f", "null", "-"]).stderr
    m = json.loads(err[err.rindex("{"):err.rindex("}") + 1])
    norm = (base + f":measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
            f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    seconds = vignette[2] / FPS
    stereo = "aformat=sample_rates=48000:channel_layouts=stereo"
    body = graph(segs, False, None, norm, video=False).removesuffix("[outa]") + f",{stereo}[body]"
    script.write_text(body + f";\n[1:a]{stereo},apad,atrim=0:{seconds:.4f}[intro];\n"
                      "[intro][body]concat=n=2:v=0:a=1[outa]")
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", source, "-i", vignette[0], "-/filter_complex",
         str(script), "-map", "[outa]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", out])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("projeto")
    p.add_argument("edicao")
    p.add_argument("saida")
    p.add_argument("--clips", required=True)
    p.add_argument("--bg", default=str(INTERLUDE), help="fundo das animações")
    p.add_argument("--preview", action="store_true")
    p.add_argument("--no-grade", dest="grade", action="store_false", help="não aplica o preset de cor da câmera")
    p.add_argument("--sharpen", action="store_true", help="reforça a nitidez da câmera")
    p.add_argument("--no-anim", action="store_true", help="render sem as animações da aula, de propósito")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--lufs", type=float, default=-14)
    a = p.parse_args()

    cuts = project_cuts(a.projeto)
    total = sum(frames for _, _, frames in cuts)
    events = json.loads(Path(a.edicao).read_text(encoding="utf-8"))
    if not a.no_anim:
        check_animations(lesson_anim_dir(a.projeto), events)
    print(f"{len(events)} animações no render", file=sys.stderr)
    for event in events:
        event["file"] = str(Path(a.clips) / f"{event['clip']}.webm")
        event["start"] = even(round(event["at"] * FPS))
        # webm não guarda contagem de quadros; a duração do contêiner basta
        event["end"] = min(total, event["start"] + even(round(duration_of(event["file"]) * FPS) + 1))
    chunks = plan_chunks(total, events)
    Path(a.saida).parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=Path(a.saida).parent) as tmp:
        jobs = [(str(Path(tmp) / f"{i:04d}.mp4"), start, end, window, cuts, events, a)
                for i, (start, end, window) in enumerate(chunks)]
        print(f"{len(cuts)} trechos, {total / FPS:.1f}s, {len(jobs)} pedaços", file=sys.stderr)
        audio = str(Path(tmp) / "audio.m4a")
        with ThreadPoolExecutor(a.jobs + 1) as pool:
            sound = pool.submit(render_audio, cuts, audio, a.lufs, tmp)
            for done, _ in enumerate(pool.map(render_chunk, jobs), 1):
                print(f"\rvídeo {done}/{len(jobs)}", end="", file=sys.stderr, flush=True)
            sound.result()
        print(file=sys.stderr)
        listing = Path(tmp) / "list.txt"
        listing.write_text("".join(f"file '{Path(job[0]).name}'\n" for job in jobs))
        run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing), "-i", audio,
             "-map", "0:v", "-map", "1:a", "-c", "copy", "-movflags", "+faststart", a.saida])
    print(a.saida)


if __name__ == "__main__":
    try:
        main()
    except OSError as error:
        raise SystemExit(str(error))
    except Exception as error:  # ffmpeg: mostra a mensagem dele, não só o código
        detail = getattr(error, "stderr", None)
        if detail:
            raise SystemExit(detail[-3000:])
        raise
