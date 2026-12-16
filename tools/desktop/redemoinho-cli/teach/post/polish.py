#!/usr/bin/env python3
"""Acabamento de uma gravação do teach: vinheta, estabilização, pausas e áudio.

    python3 post/polish.py entrada.mp4 saida.mp4 [--start 9] [--preview]

- A vinheta de abertura sempre entra (--no-vignette desliga); a edição é que a coloca, não o ao vivo.
- --start corta o começo da gravação neste segundo.
- Não mexe na velocidade nem corta no meio de frase: só pausas acima de --pause-min viram
  --pause-keep. Estalo de boca e respiração contam como som e ficam.
- A estabilização é padrão (--no-stabilize desliga).
- O áudio recebe corte de graves, compressão leve e loudnorm em duas passadas (-14 LUFS,
  pico -1,5 dBTP).
- --preview gera um vídeo pequeno e rápido, com o áudio na qualidade final.
- --project gera só o projeto do Kdenlive (.kdenlive): os trechos já cortados (vídeo e áudio agrupados) e a vinheta,
  apontando para a gravação original, sem filtro e sem renderizar nada.
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from xml.sax.saxutils import escape

VIGNETTE = Path(__file__).resolve().parent.parent / "assets" / "vignette-at-dark.mp4"


def keep_segments(silences, duration, pause_min, pause_keep, start=0.0):
    """Intervalos (início, fim) a manter; cada pausa >= pause_min fica com pause_keep de duração.

    `start` descarta tudo antes dele; uma pausa que atravessa `start` conta só a partir dele."""
    cuts = []
    for s0, end in silences:
        s0 = max(s0, start)
        if end - s0 >= pause_min:
            half = pause_keep / 2
            cuts.append((s0 + half, end - half))
    segs, pos = [], start
    for a, b in cuts:
        if a > pos:
            segs.append((pos, a))
        pos = b
    if pos < duration:
        segs.append((pos, duration))
    return segs

def run(cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True)


def duration_of(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path])
    return float(out.stdout.strip())


def detect_silences(path, noise_db, pause_min, limit):
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-i", path]
    cmd += ["-t", str(limit)] if limit else []
    cmd += ["-af", f"silencedetect=noise={noise_db}dB:d={pause_min}", "-vn", "-f", "null", "-"]
    err = run(cmd).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    return list(zip(starts, ends))  # um silêncio que vai até o fim do arquivo fica de fora


def codec_args(preview):
    """(opções de vídeo, opções de áudio): preview pequeno ou final 1080p60."""
    if preview:
        return (["-c:v", "libx264", "-crf", "30", "-preset", "veryfast", "-r", "30"],
                ["-c:a", "aac", "-b:a", "192k"])
    return (["-c:v", "libx264", "-crf", "18", "-preset", "medium", "-r", "60"],
            ["-c:a", "aac", "-b:a", "192k"])


def video_profile(path):
    """(largura, altura, fps_num, fps_den) do primeiro stream de vídeo."""
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0",
               "-show_entries", "stream=width,height,r_frame_rate", "-of", "json", path])
    stream = json.loads(out.stdout)["streams"][0]
    num, den = (int(x) for x in stream["r_frame_rate"].split("/"))
    return int(stream["width"]), int(stream["height"]), num, den


def project_xml(src, segs, vignette, width, height, fps_num, fps_den, title=""):
    """Projeto do Kdenlive (geração 5, documento 1.1) só com os cortes e a vinheta.

    Referencia os arquivos originais: cada trecho vira uma entrada com in/out, sem filtro e sem
    render. A sequência fica no formato que o Kdenlive espera (main_bin, tractor com uuid e o
    tractor final que envolve a sequência)."""
    fps = fps_num / fps_den

    def frames(seconds):
        return int(round(seconds * fps))

    def timecode(frame):
        seconds = frame / fps
        return f"{int(seconds // 3600):02d}:{int(seconds % 3600 // 60):02d}:{seconds % 60:06.3f}"

    vig_frames = frames(duration_of(vignette)) if vignette else 0
    total = vig_frames + sum(frames(b) - frames(a) for a, b in segs)
    take_frames = frames(duration_of(src))
    uid = str(uuid.uuid4())
    entries = []
    if vignette:
        entries.append(f'    <entry producer="vignette" in="0" out="{vig_frames - 1}"/>')
    entries += [f'    <entry producer="take" in="{frames(a)}" out="{frames(b) - 1}"/>' for a, b in segs]
    body = "\n".join(entries)
    # video and audio of each piece move together: cutting or extracting one takes the other
    lengths = ([vig_frames] if vignette else []) + [frames(b) - frames(a) for a, b in segs]
    groups, at = [], 0
    for length in lengths:
        leaves = [{"data": f"{track}:{at}:-1", "leaf": "clip", "type": "Leaf"} for track in (0, 1)]
        groups.append({"type": "AVSplit", "children": leaves})
        at += length
    vignette_clip = ""
    if vignette:
        vignette_clip = f'''  <chain id="vignette" out="{vig_frames - 1}">
    <property name="length">{vig_frames}</property>
    <property name="eof">pause</property>
    <property name="resource">{escape(str(vignette))}</property>
    <property name="mlt_service">avformat</property>
    <property name="seekable">1</property>
    <property name="audio_index">1</property>
    <property name="video_index">0</property>
    <property name="kdenlive:folderid">-1</property>
    <property name="kdenlive:id">2</property>
    <property name="kdenlive:clip_type">0</property>
  </chain>
'''
    return f'''<?xml version="1.0" encoding="utf-8"?>
<mlt LC_NUMERIC="C" producer="main_bin" version="7.42.0" title="{escape(title)}">
  <profile colorspace="709" description="{width}x{height} {fps_num}/{fps_den}" display_aspect_den="9" display_aspect_num="16" frame_rate_den="{fps_den}" frame_rate_num="{fps_num}" height="{height}" progressive="1" sample_aspect_den="1" sample_aspect_num="1" width="{width}"/>
  <producer id="black_track" in="0" out="{total - 1}">
    <property name="length">2147483647</property>
    <property name="eof">continue</property>
    <property name="resource">black</property>
    <property name="aspect_ratio">1</property>
    <property name="mlt_service">color</property>
    <property name="kdenlive:playlistid">black_track</property>
    <property name="mlt_image_format">rgba</property>
    <property name="set.test_audio">0</property>
  </producer>
  <chain id="take" out="{take_frames - 1}">
    <property name="length">{take_frames}</property>
    <property name="eof">pause</property>
    <property name="resource">{escape(str(src))}</property>
    <property name="mlt_service">avformat</property>
    <property name="seekable">1</property>
    <property name="audio_index">1</property>
    <property name="video_index">0</property>
    <property name="kdenlive:folderid">-1</property>
    <property name="kdenlive:id">1</property>
    <property name="kdenlive:clip_type">0</property>
  </chain>
{vignette_clip}  <playlist id="playlist0">
{body}
  </playlist>
  <playlist id="playlist1">
    <property name="kdenlive:audio_track">1</property>
{body}
  </playlist>
  <playlist id="empty_video"/>
  <playlist id="empty_audio">
    <property name="kdenlive:audio_track">1</property>
  </playlist>
  <tractor id="track_video" in="0" out="{total - 1}">
    <property name="kdenlive:trackheight">67</property>
    <property name="kdenlive:timeline_active">1</property>
    <track hide="audio" producer="playlist0"/>
    <track hide="audio" producer="empty_video"/>
  </tractor>
  <tractor id="track_audio" in="0" out="{total - 1}">
    <property name="kdenlive:audio_track">1</property>
    <property name="kdenlive:trackheight">67</property>
    <property name="kdenlive:timeline_active">1</property>
    <track hide="video" producer="playlist1"/>
    <track hide="video" producer="empty_audio"/>
  </tractor>
  <tractor id="{uid}" in="0" out="{total - 1}">
    <property name="kdenlive:uuid">{uid}</property>
    <property name="kdenlive:control_uuid">{uid}</property>
    <property name="kdenlive:clipname">Sequência 1</property>
    <property name="kdenlive:duration">{timecode(total)}</property>
    <property name="kdenlive:maxduration">{total}</property>
    <property name="kdenlive:id">3</property>
    <property name="kdenlive:sequenceproperties.hasAudio">1</property>
    <property name="kdenlive:sequenceproperties.hasVideo">1</property>
    <property name="kdenlive:sequenceproperties.activeTrack">0</property>
    <property name="kdenlive:sequenceproperties.tracksCount">2</property>
    <property name="kdenlive:sequenceproperties.tracks">2</property>
    <property name="kdenlive:sequenceproperties.documentuuid">{uid}</property>
    <property name="kdenlive:sequenceproperties.audioTarget">1</property>
    <property name="kdenlive:sequenceproperties.videoTarget">0</property>
    <property name="kdenlive:sequenceproperties.zonein">0</property>
    <property name="kdenlive:sequenceproperties.zoneout">{total - 1}</property>
    <property name="kdenlive:sequenceproperties.groups">{escape(json.dumps(groups))}</property>
    <property name="kdenlive:producer_type">17</property>
    <property name="kdenlive:clip_type">0</property>
    <property name="kdenlive:folderid">-1</property>
    <track producer="black_track"/>
    <track producer="track_video"/>
    <track producer="track_audio"/>
    <transition id="transition_video">
      <property name="a_track">0</property>
      <property name="b_track">1</property>
      <property name="mlt_service">qtblend</property>
      <property name="kdenlive_id">qtblend</property>
      <property name="internal_added">237</property>
      <property name="always_active">1</property>
    </transition>
    <transition id="transition_audio">
      <property name="a_track">0</property>
      <property name="b_track">2</property>
      <property name="mlt_service">mix</property>
      <property name="kdenlive_id">mix</property>
      <property name="internal_added">237</property>
      <property name="always_active">1</property>
      <property name="sum">1</property>
    </transition>
  </tractor>
  <playlist id="main_bin">
    <property name="kdenlive:docproperties.version">1.1</property>
    <property name="kdenlive:docproperties.kdenliveversion">26.08.3</property>
    <property name="kdenlive:docproperties.profile">atsc_1080p_60</property>
    <property name="kdenlive:docproperties.uuid">{uid}</property>
    <property name="kdenlive:docproperties.activetimeline">{uid}</property>
    <property name="kdenlive:docproperties.opensequences">{uid}</property>
    <property name="kdenlive:docproperties.documentid">{int(time.time() * 1000)}</property>
    <property name="kdenlive:docproperties.audioChannels">2</property>
    <property name="xml_retain">1</property>
    <entry producer="{uid}" in="0" out="{total - 1}"/>
  </playlist>
  <tractor id="final_tractor" in="0" out="{total - 1}">
    <property name="kdenlive:projectTractor">1</property>
    <track producer="{uid}"/>
  </tractor>
</mlt>
'''


def graph(segs, stabilize, trf, loudnorm, video=True, vignette=False, size=None):
    n = len(segs)
    v = "[0:v]"
    if size:
        v += f"scale={size[0]}:{size[1]},"
    if stabilize:
        v += f"vidstabtransform=input={trf}:smoothing=15:zoom=3:optzoom=0,unsharp=5:5:0.8,"
    parts = [f"[0:a]asplit={n}" + "".join(f"[a{i}]" for i in range(n))]
    if video:
        parts.append(f"{v}split={n}" + "".join(f"[v{i}]" for i in range(n)))
    for i, (a, b) in enumerate(segs):
        if video:
            parts.append(f"[v{i}]trim={a:.3f}:{b:.3f},setpts=PTS-STARTPTS[tv{i}]")
        fade = f"afade=t=in:d=0.008,afade=t=out:st={max(0.0, b - a - 0.008):.3f}:d=0.008"
        parts.append(f"[a{i}]atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS,{fade}[ta{i}]")
    if video:
        parts.append("".join(f"[tv{i}][ta{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[cv][ca]")
    else:
        parts.append("".join(f"[ta{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[ca]")
    chain = "highpass=f=80,acompressor=threshold=-24dB:ratio=2.5:attack=15:release=250:makeup=1," + loudnorm
    if vignette and video:
        w, h = size or (1920, 1080)
        parts.append(f"[ca]{chain},aformat=sample_rates=48000:channel_layouts=stereo[na]")
        parts.append(f"[1:v]fps=60,scale={w}:{h},setsar=1,format=yuv420p[vv]")
        parts.append("[1:a]aformat=sample_rates=48000:channel_layouts=stereo[va]")
        parts.append("[cv]setsar=1,format=yuv420p[cv2]")
        parts.append("[vv][va][cv2][na]concat=n=2:v=1:a=1[outv][outa]")
    else:
        parts.append(f"[ca]{chain}[outa]")
    return ";\n".join(parts)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("entrada")
    p.add_argument("saida")
    p.add_argument("--start", type=float, default=0.0, help="começa neste segundo da gravação")
    p.add_argument("--no-stabilize", action="store_true")
    p.add_argument("--vignette", default=str(VIGNETTE), help="vinheta de abertura (sempre entra)")
    p.add_argument("--no-vignette", action="store_true")
    p.add_argument("--preview", action="store_true", help="vídeo pequeno e rápido, áudio final")
    p.add_argument("--project", action="store_true",
                   help="só o projeto do Kdenlive (.kdenlive), sem filtro e sem renderizar")
    p.add_argument("--pause-min", type=float, default=1.0, help="pausa a partir da qual encurta (s)")
    p.add_argument("--pause-keep", type=float, default=0.5, help="duração que a pausa passa a ter (s)")
    p.add_argument("--noise", type=float, default=-42, help="limite de silêncio em dB")
    p.add_argument("--lufs", type=float, default=-14)
    p.add_argument("--limit", type=float, help="processa só os primeiros N segundos (teste)")
    a = p.parse_args()

    dur = min(duration_of(a.entrada), a.limit) if a.limit else duration_of(a.entrada)
    segs = keep_segments(detect_silences(a.entrada, a.noise, a.pause_min, a.limit), dur,
                         a.pause_min, a.pause_keep, a.start)
    kept = sum(b - x for x, b in segs)
    print(f"{len(segs)} trechos; {dur - a.start:.1f}s -> {kept:.1f}s", file=sys.stderr)
    size = (640, 360) if a.preview else None
    stab, vig = not a.no_stabilize, not a.no_vignette

    if a.project:
        width, height, num, den = video_profile(a.entrada)
        Path(a.saida).write_text(
            project_xml(a.entrada, segs, a.vignette if vig else None, width, height, num, den,
                        title=Path(a.saida).stem),
            encoding="utf-8")
        print(a.saida)
        return

    with tempfile.TemporaryDirectory() as tmp:
        trf = str(Path(tmp) / "t.trf")
        lim = ["-t", str(a.limit)] if a.limit else []
        if stab:
            print("estabilização: análise", file=sys.stderr)
            detect = (f"scale={size[0]}:{size[1]}," if size else "") + f"vidstabdetect=shakiness=5:result={trf}"
            detect_cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", a.entrada, *lim,
                          "-vf", detect, "-an", "-f", "null", "-"]
            detect_proc = subprocess.Popen(detect_cmd, stdout=subprocess.DEVNULL,
                                           stderr=subprocess.PIPE, text=True)
        else:
            detect_cmd, detect_proc = None, None

        base = f"loudnorm=I={a.lufs}:TP=-1.5:LRA=11"
        script = Path(tmp) / "g.txt"
        script.write_text(graph(segs, False, trf, base + ":print_format=json", video=False))
        print("áudio: medição", file=sys.stderr)
        try:
            err = run(["ffmpeg", "-hide_banner", "-nostats", "-i", a.entrada, *lim,
                       "-/filter_complex", str(script), "-map", "[outa]", "-f", "null", "-"]).stderr
        except subprocess.CalledProcessError:
            if detect_proc is not None:
                detect_proc.terminate()
                detect_proc.wait()
            raise
        if detect_proc is not None:
            _, detect_err = detect_proc.communicate()
            if detect_proc.returncode:
                raise subprocess.CalledProcessError(detect_proc.returncode, detect_cmd, stderr=detect_err)
        m = json.loads(err[err.rindex("{"):err.rindex("}") + 1])
        norm = (base + f":measured_I={m['input_i']}:measured_TP={m['input_tp']}"
                f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}"
                f":offset={m['target_offset']}:linear=true")

        script.write_text(graph(segs, stab, trf, norm, vignette=vig, size=size))
        print("render", file=sys.stderr)
        vin = ["-i", a.vignette] if vig else []
        video, audio = codec_args(a.preview)
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", a.entrada, *lim, *vin,
             "-/filter_complex", str(script), "-map", "[outv]" if vig else "[cv]", "-map", "[outa]",
             *video, *audio, "-ar", "48000", a.saida])
    print(a.saida)


if __name__ == "__main__":
    main()
