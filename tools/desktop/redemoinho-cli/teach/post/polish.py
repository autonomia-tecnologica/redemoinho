#!/usr/bin/env python3
"""Acabamento de uma gravação do teach: vinheta, estabilização, pausas e áudio.

    python3 post/polish.py entrada.mp4 saida.mp4 [--start 9] [--preview]

- A vinheta de abertura sempre entra (--no-vignette desliga); a edição é que a coloca, não o ao vivo.
- --start corta o começo da gravação neste segundo.
- Não mexe na velocidade nem corta no meio de frase: só pausas acima de --pause-min viram
  --pause-keep. Estalo de boca e respiração contam como som e ficam.
- A estabilização é padrão (--no-stabilize desliga).
- O áudio recebe equalização de voz (grave, presença), de-esser, compressão e loudnorm em duas passadas (-14 LUFS,
  pico -1,5 dBTP).
- --preview gera um vídeo pequeno e rápido, com o áudio na qualidade final.
- --project gera só o projeto do Kdenlive (.kdenlive): os trechos já cortados (vídeo e áudio agrupados) e a vinheta,
  apontando para a gravação original, sem filtro e sem renderizar nada. Com --words, descarta os
  trechos pequenos sem palavra transcrita (tosse, estalo, fiapo de ruído): é a limpeza determinística
  que a prévia precisa, e sem palavras o --project não decide a limpeza (só o corte de pausas).
- --words aponta para o words.json do whisper; o --project espera o arquivo (o editar solta o whisper
  em paralelo e o projeto só termina com o corte limpo).
"""
import argparse
import hashlib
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

def keep_words(silences, duration, pause_min, pause_keep, start=0.0, words=None, max_silent=1.0):
    """Trechos a manter sem os pedaços sem fala: cada trecho de keep_segments que não toca nenhuma
    palavra transcrita e é mais curto que max_silent fica de fora. `words` é None quando não há
    transcrição (fica só o corte de pausas)."""
    segs = keep_segments(silences, duration, pause_min, pause_keep, start)
    if words is None:
        return segs
    kept = []
    for a, b in segs:
        if b - a > max_silent:
            kept.append((a, b))
            continue
        if any(overlap(a, b, float(w["start"]), float(w["end"])) > 0 for w in words):
            kept.append((a, b))
    return kept


def drop_ranges(segs, ranges):
    """Tira dos trechos a manter os intervalos (início, fim) de `ranges`: repetições e falsos começos
    que a pessoa marcou. Um trecho que atravessa um corte se divide em dois."""
    for x, y in sorted(ranges):
        out = []
        for a, b in segs:
            if y <= a or x >= b:
                out.append((a, b))
                continue
            if a < x:
                out.append((a, x))
            if y < b:
                out.append((y, b))
        segs = out
    return segs


def trim_edges(segs, words, lead=0.5, tail=1.0):
    """Tira o que vem antes da primeira palavra (com `lead` de folga) e depois da última (com `tail`):
    é a preparação da gravação e o resto depois do "até a próxima". Sem palavras, não mexe."""
    if not words:
        return segs
    first = min(float(w["start"]) for w in words) - lead
    last = max(float(w["end"]) for w in words) + tail
    return drop_ranges(segs, [(float("-inf"), first), (last, float("inf"))])


def drop_mute(segs, words):
    """Tira todo trecho que não toca nenhuma palavra, de qualquer tamanho. Roda depois dos cortes,
    que deixam lascas sem voz nas bordas. Sem palavras, não mexe."""
    if not words:
        return segs
    return [(a, b) for a, b in segs
            if any(overlap(a, b, float(w["start"]), float(w["end"])) > 0 for w in words)]


def load_cuts(path):
    """cortes.json: lista de [início, fim] em segundos da gravação."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [(float(x), float(y)) for x, y in data]


def overlap(a, b, x, y):
    return max(0.0, min(b, y) - max(a, x))


def load_words(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [w for w in data if isinstance(w, dict) and "start" in w and "end" in w]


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


GUIDE_CATEGORIES = [{"color": c, "comment": f"Category {i + 1}", "index": i} for i, c in enumerate(
    ["#9b59b6", "#3daee9", "#1abc9c", "#1cdc9a", "#c9ce3b", "#fdbc4b", "#f39c1f", "#f47750", "#da4453"])]


def file_size(path):
    return Path(path).stat().st_size


def file_hash(path):
    """`kdenlive:file_hash`: md5 do arquivo; de um arquivo grande, do primeiro e do último 1 MB."""
    size = file_size(path)
    md5 = hashlib.md5()
    with open(path, "rb") as f:
        if size < 2_000_000:
            md5.update(f.read())
        else:
            md5.update(f.read(1_000_000))
            f.seek(-1_000_000, 2)
            md5.update(f.read(1_000_000))
    return md5.hexdigest()


def probe_streams(path):
    """Propriedades `meta.media.*` do clip, as mesmas que o Kdenlive grava ao sondar o arquivo."""
    out = run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)])
    streams = json.loads(out.stdout)["streams"]
    props = [("meta.media.nb_streams", len(streams))]
    video = None
    for i, st in enumerate(streams):
        pre = f"meta.media.{i}"
        if st.get("codec_type") == "video":
            video = video or st
            num, den = (int(x) for x in st["r_frame_rate"].split("/"))
            sar = st.get("sample_aspect_ratio", "1:1").replace(":", "/")
            sar = 1 if sar in ("1/1", "0/1", "N/A") else sar
            props += [(f"{pre}.stream.type", "video"), (f"{pre}.stream.frame_rate", f"{num / den:g}"),
                      (f"{pre}.stream.sample_aspect_ratio", sar),
                      (f"{pre}.codec.width", st["width"]), (f"{pre}.codec.height", st["height"]),
                      (f"{pre}.codec.rotate", 0), (f"{pre}.codec.pix_fmt", st.get("pix_fmt", "")),
                      (f"{pre}.codec.sample_aspect_ratio", sar),
                      (f"{pre}.codec.name", st.get("codec_name", "")),
                      (f"{pre}.codec.long_name", st.get("codec_long_name", "")),
                      (f"{pre}.codec.bit_rate", st.get("bit_rate", "0"))]
        elif st.get("codec_type") == "audio":
            props += [(f"{pre}.stream.type", "audio"), (f"{pre}.codec.sample_fmt", st.get("sample_fmt", "")),
                      (f"{pre}.codec.sample_rate", st.get("sample_rate", "48000")),
                      (f"{pre}.codec.channels", st.get("channels", 2)),
                      (f"{pre}.codec.layout", st.get("channel_layout", "stereo")),
                      (f"{pre}.codec.name", st.get("codec_name", "")),
                      (f"{pre}.codec.long_name", st.get("codec_long_name", "")),
                      (f"{pre}.codec.bit_rate", st.get("bit_rate", "0"))]
    return props, video


def clip_chain(cid, path, frames_total, kid, probe, audio=False, control=None):
    """`<chain>` de um clip, no formato que o Kdenlive grava (o do bin e a cópia de áudio da timeline)."""
    props, video = probe
    rows = [("length", frames_total), ("eof", "pause"), ("resource", path),
            ("mlt_service", "avformat-novalidate"), ("seekable", 1), ("audio_index", 1), ("video_index", 0),
            ("kdenlive:folderid", -1), ("kdenlive:id", kid), ("kdenlive:clip_type", 0),
            *props, ("format", 3), ("vstream", 0), ("astream", 0),
            ("kdenlive:control_uuid", control or "{" + str(uuid.uuid4()) + "}"), ("mute_on_pause", 0),
            ("kdenlive:file_size", file_size(path)), ("kdenlive:file_hash", file_hash(path))]
    if video:
        num, den = (int(x) for x in video["r_frame_rate"].split("/"))
        rows += [("meta.media.sample_aspect_num", 1), ("meta.media.sample_aspect_den", 1),
                 ("meta.media.frame_rate_num", num), ("meta.media.frame_rate_den", den),
                 ("meta.media.width", video["width"]), ("meta.media.height", video["height"]),
                 ("meta.media.aspect_ratio", 1)]
        if audio:  # a cópia da trilha de áudio: o Kdenlive marca que ela não mostra imagem
            rows += [("xml", "was here"), ("set.test_audio", 0), ("set.test_image", 1)]
        rows += [("meta.media.top_field_first", 0), ("meta.media.progressive", 1)]
    body = "\n".join(f'    <property name="{k}">{escape(str(v))}</property>' for k, v in rows)
    return f'  <chain id="{cid}" out="{frames_total - 1}">\n{body}\n  </chain>\n'


def _filters(prefix_id):
    """Os três filtros (volume, panner, audiolevel) que o Kdenlive deixa desligados numa trilha de áudio."""
    def one(i, name, extra):
        rows = "".join(f'      <property name="{k}">{v}</property>\n' for k, v in extra)
        return (f'    <filter id="{prefix_id}{i}">\n{rows}      <property name="mlt_service">{name}</property>\n'
                f'      <property name="internal_added">237</property>\n'
                f'      <property name="disable">1</property>\n    </filter>\n')
    return (one(0, "volume", [("window", 75), ("max_gain", "20dB"), ("channel_mask", -1)])
            + one(1, "panner", [("channel", -1), ("start", "0.5")])
            + one(2, "audiolevel", [("iec_scale", 0), ("prefix", "meta.media.audio_level."), ("dbpeak", 1)]))


def project_xml(src, segs, vignette, width, height, fps_num, fps_den, title="", root=None, markers=None):
    """Projeto do Kdenlive no formato que o próprio Kdenlive grava ao salvar (geração 5, documento 1.1).

    O modelo é um arquivo salvo pelo Kdenlive 26.08: os clips do bin (`take`, `vignette`) na
    `main_bin` junto com a sequência; a trilha de vídeo usa o clip do bin e a de áudio uma cópia
    (`chainN`); filtros desligados nas trilhas de áudio; propriedades do documento completas; os
    trechos de vídeo e áudio agrupados. Referencia os arquivos originais, sem filtro e sem render.
    `markers` são os guias da timeline: lista de (segundo da gravação, comentário)."""
    fps = fps_num / fps_den

    def frames(seconds):
        return int(round(seconds * fps))

    def timecode(frame):
        seconds = frame / fps
        return f"{int(seconds // 3600):02d}:{int(seconds % 3600 // 60):02d}:{seconds % 60:06.3f}"

    vig_frames = frames(duration_of(vignette)) if vignette else 0
    lengths = ([vig_frames] if vignette else []) + [frames(b) - frames(a) for a, b in segs]
    total = sum(lengths)
    take_frames = frames(duration_of(src))
    seq = str(uuid.uuid4())
    take_id, vig_id, seq_id = 2, 3, 4
    probes = {"take": probe_streams(src)}
    if vignette:
        probes["vignette"] = probe_streams(vignette)

    video_entries, audio_entries = [], []
    if vignette:
        video_entries.append(("vignette", 0, vig_frames - 1, vig_id))
        audio_entries.append(("chain0", 0, vig_frames - 1, vig_id))
    audio_chain = "chain1" if vignette else "chain0"
    for a, b in segs:
        video_entries.append(("take", frames(a), frames(b) - 1, take_id))
        audio_entries.append((audio_chain, frames(a), frames(b) - 1, take_id))

    def playlist(pid, entries, audio=False):
        if not entries:
            return f'  <playlist id="{pid}">\n    <property name="kdenlive:audio_track">1</property>\n  </playlist>\n' if audio else f'  <playlist id="{pid}"/>\n'
        head = '    <property name="kdenlive:audio_track">1</property>\n' if audio else ""
        rows = "".join(f'    <entry in="{i}" out="{o}" producer="{p}">\n      <property name="kdenlive:id">{k}</property>\n    </entry>\n'
                       for p, i, o, k in entries)
        return f'  <playlist id="{pid}">\n{head}{rows}  </playlist>\n'

    groups, at = [], 0
    for length in lengths:
        leaves = [{"data": f"{track}:{at}:-1", "leaf": "clip", "type": "Leaf"} for track in (0, 1)]
        groups.append({"type": "AVSplit", "children": leaves})
        at += length

    def timeline_at(second):
        """Quadro da timeline onde um segundo da gravação cai (depois da vinheta)."""
        pos = vig_frames
        for a, b in segs:
            fa, fb = frames(a), frames(b)
            if second < b:
                return pos + min(max(frames(second) - fa, 0), fb - fa - 1)
            pos += fb - fa
        return pos

    if markers is None:
        markers = [(min(60.0, duration_of(src)), "ANIM inicio (exemplo: apague e marque os seus)")]
    guides = [{"comment": text, "duration": 0, "pos": timeline_at(sec), "type": 0} for sec, text in markers]
    guides_json = json.dumps(guides, ensure_ascii=False, indent=4)

    fps_name = f"{fps_num / fps_den:g}"
    profile_desc = f"HD 1080p {fps_name} fps" if (width, height) == (1920, 1080) else f"{width}x{height} {fps_name} fps"
    profile_name = f"atsc_1080p_{fps_name}" if (width, height) == (1920, 1080) else ""
    last = total - 1
    root_attr = f' root="{escape(str(root))}"' if root else ""
    # a cópia de áudio da timeline tem o mesmo control_uuid do clip do bin; se divergir, o Kdenlive
    # avisa "incorrect bin reference found and recovered"
    control = {"take": "{" + str(uuid.uuid4()) + "}", "vignette": "{" + str(uuid.uuid4()) + "}"}
    clips = clip_chain("take", str(src), take_frames, take_id, probes["take"], control=control["take"])
    if vignette:
        clips += clip_chain("vignette", str(vignette), vig_frames, vig_id, probes["vignette"],
                            control=control["vignette"])
    audio_clips = ""
    if vignette:
        audio_clips += clip_chain("chain0", str(vignette), vig_frames, vig_id, probes["vignette"], audio=True,
                                  control=control["vignette"])
    audio_clips += clip_chain(audio_chain, str(src), take_frames, take_id, probes["take"], audio=True,
                                          control=control["take"])
    doc = [("activetimeline", "{" + seq + "}"), ("audioChannels", 2), ("binsort", 0),
           ("browserurl", escape(str(Path(src).parent))), ("documentid", int(time.time() * 1000)),
           ("enableTimelineZone", 0), ("enableexternalproxy", 0), ("enableproxy", 0),
           ("generateimageproxy", 0), ("generateproxy", 0),
           ("guidesCategories", escape(json.dumps(GUIDE_CATEGORIES, indent=4))),
           ("kdenliveversion", "26.08.3"), ("opensequences", "{" + seq + "}"), ("patchversion", 1),
           ("profile", profile_name), ("proxyimageminsize", 2000), ("proxyimagesize", 800),
           ("proxyminsize", 1000), ("proxyresize", 640), ("seekOffset", 30000),
           ("sessionid", "{" + str(uuid.uuid4()) + "}"), ("uuid", seq), ("version", "1.1")]
    empty = ["externalproxyparams", "previewextension", "previewparameters", "proxyextension", "proxyparams"]
    doc_rows = "".join(f'    <property name="kdenlive:docproperties.{k}">{v}</property>\n' for k, v in doc)
    doc_rows += "".join(f'    <property name="kdenlive:docproperties.{k}"/>\n' for k in empty)
    return f'''<?xml version="1.0" encoding="utf-8"?>
<mlt LC_NUMERIC="C" producer="main_bin"{root_attr} version="7.42.0" title="{escape(title)}">
  <profile colorspace="709" description="{profile_desc}" display_aspect_den="9" display_aspect_num="16" frame_rate_den="{fps_den}" frame_rate_num="{fps_num}" height="{height}" progressive="1" sample_aspect_den="1" sample_aspect_num="1" width="{width}"/>
{clips}  <producer id="producer0" in="0" out="{last}">
    <property name="length">2147483647</property>
    <property name="eof">continue</property>
    <property name="resource">black</property>
    <property name="aspect_ratio">1</property>
    <property name="mlt_service">color</property>
    <property name="kdenlive:playlistid">black_track</property>
    <property name="mlt_image_format">rgba</property>
    <property name="set.test_audio">0</property>
  </producer>
{playlist("playlist0", video_entries)}{playlist("playlist1", [])}  <tractor id="tractor0" in="0" out="{last}">
    <property name="kdenlive:trackheight">67</property>
    <property name="kdenlive:timeline_active">1</property>
    <property name="kdenlive:collapsed">0</property>
    <property name="kdenlive:thumbs_format"/>
    <property name="kdenlive:audio_rec"/>
    <track hide="audio" producer="playlist0"/>
    <track hide="audio" producer="playlist1"/>
  </tractor>
{audio_clips}{playlist("playlist2", audio_entries, audio=True)}{playlist("playlist3", [], audio=True)}  <tractor id="tractor1" in="0" out="{last}">
    <property name="kdenlive:audio_track">1</property>
    <property name="kdenlive:trackheight">67</property>
    <property name="kdenlive:timeline_active">1</property>
    <property name="kdenlive:collapsed">0</property>
    <property name="kdenlive:thumbs_format"/>
    <property name="kdenlive:audio_rec"/>
    <track hide="video" producer="playlist2"/>
    <track hide="video" producer="playlist3"/>
{_filters("filter")}  </tractor>
  <tractor id="tractor2" in="0" out="{last}">
    <property name="kdenlive:duration">{timecode(total)}</property>
    <property name="kdenlive:maxduration">{total}</property>
    <property name="kdenlive:clipname">Sequência 1</property>
    <property name="kdenlive:description"/>
    <property name="kdenlive:uuid">{{{seq}}}</property>
    <property name="kdenlive:producer_type">17</property>
    <property name="kdenlive:control_uuid">{seq}</property>
    <property name="kdenlive:id">{seq_id}</property>
    <property name="kdenlive:clip_type">0</property>
    <property name="kdenlive:folderid">-1</property>
    <property name="kdenlive:sequenceproperties.activeTrack">1</property>
    <property name="kdenlive:sequenceproperties.audioTarget">1</property>
    <property name="kdenlive:sequenceproperties.disablepreview">0</property>
    <property name="kdenlive:sequenceproperties.documentuuid">{{{seq}}}</property>
    <property name="kdenlive:sequenceproperties.hasAudio">1</property>
    <property name="kdenlive:sequenceproperties.hasVideo">1</property>
    <property name="kdenlive:sequenceproperties.position">0</property>
    <property name="kdenlive:sequenceproperties.scrollPos">0</property>
    <property name="kdenlive:sequenceproperties.tracks">2</property>
    <property name="kdenlive:sequenceproperties.tracksCount">2</property>
    <property name="kdenlive:sequenceproperties.videoTarget">0</property>
    <property name="kdenlive:sequenceproperties.zonein">0</property>
    <property name="kdenlive:sequenceproperties.zoneout">{last}</property>
    <property name="kdenlive:sequenceproperties.zoom">8</property>
    <property name="kdenlive:sequenceproperties.groups">{escape(json.dumps(groups, indent=4))}</property>
    <property name="kdenlive:sequenceproperties.guides">{escape(guides_json)}</property>
    <property name="kdenlive:markers">{escape(guides_json)}</property>
    <track producer="producer0"/>
    <track producer="tractor0"/>
    <track producer="tractor1"/>
    <transition id="transition0">
      <property name="a_track">0</property>
      <property name="b_track">1</property>
      <property name="compositing">0</property>
      <property name="distort">0</property>
      <property name="rotate_center">0</property>
      <property name="mlt_service">qtblend</property>
      <property name="kdenlive_id">qtblend</property>
      <property name="internal_added">237</property>
      <property name="always_active">1</property>
    </transition>
    <transition id="transition1">
      <property name="a_track">0</property>
      <property name="b_track">2</property>
      <property name="duck_threshold">0</property>
      <property name="duck_attenuation">-12</property>
      <property name="duck_level">0</property>
      <property name="duck_fade_in">1500</property>
      <property name="duck_fade_out">250</property>
      <property name="prefix"/>
      <property name="mlt_service">mix</property>
      <property name="kdenlive_id">mix</property>
      <property name="internal_added">237</property>
      <property name="always_active">1</property>
      <property name="accepts_blanks">1</property>
      <property name="sum">1</property>
    </transition>
    <filter id="filter3">
      <property name="window">75</property>
      <property name="max_gain">20dB</property>
      <property name="channel_mask">-1</property>
      <property name="mlt_service">volume</property>
      <property name="internal_added">237</property>
      <property name="disable">1</property>
    </filter>
    <filter id="filter4">
      <property name="channel">-1</property>
      <property name="mlt_service">panner</property>
      <property name="internal_added">237</property>
      <property name="start">0.5</property>
      <property name="disable">1</property>
    </filter>
  </tractor>
  <playlist id="main_bin">
{doc_rows}    <property name="kdenlive:expandedFolders"/>
    <property name="kdenlive:binZoom">4</property>
    <property name="kdenlive:extraBins">project_bin:-1:0</property>
    <property name="kdenlive:documentnotes"/>
    <property name="kdenlive:documentnotesversion">2</property>
    <property name="xml_retain">1</property>
    <entry in="0" out="{take_frames - 1}" producer="take"/>
{f'    <entry in="0" out="{vig_frames - 1}" producer="vignette"/>' + chr(10) if vignette else ""}    <entry in="0" out="{last}" producer="tractor2"/>
  </playlist>
  <tractor id="tractor3" in="0" out="{last}">
    <property name="kdenlive:projectTractor">1</property>
    <track in="0" out="{last}" producer="tractor2"/>
  </tractor>
</mlt>
'''


# voz gravada longe do microfone: corpo nos graves, menos "caixa" (330 Hz), presença e ar
VOICE = ("highpass=f=70,bass=g=3.5:f=120:w=0.7,equalizer=f=330:t=q:w=1:g=-4,"
         "equalizer=f=3500:t=q:w=0.9:g=4.5,treble=g=3:f=8000:w=0.7,deesser=i=0.3,"
         "acompressor=threshold=-24dB:ratio=3:attack=10:release=200:makeup=1,")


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
    chain = VOICE + loudnorm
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
    p.add_argument("--words", help="words.json do whisper: trechos pequenos sem palavra saem do projeto")
    p.add_argument("--max-silent", type=float, default=1.0,
                   help="trecho sem palavra até este tamanho sai do projeto (s); maior fica")
    p.add_argument("--cuts", help="cortes.json: [início, fim] em segundos a tirar (repetições, falsos começos)")
    p.add_argument("--limit", type=float, help="processa só os primeiros N segundos (teste)")
    a = p.parse_args()

    dur = min(duration_of(a.entrada), a.limit) if a.limit else duration_of(a.entrada)
    words = load_words(a.words) if a.words and a.project else None
    segs = keep_words(detect_silences(a.entrada, a.noise, a.pause_min, a.limit), dur,
                      a.pause_min, a.pause_keep, a.start, words, a.max_silent)
    segs = trim_edges(segs, words)
    if a.cuts:
        segs = drop_ranges(segs, load_cuts(a.cuts))
    segs = drop_mute(segs, words)
    kept = sum(b - x for x, b in segs)
    print(f"{len(segs)} trechos; {dur - a.start:.1f}s -> {kept:.1f}s", file=sys.stderr)
    size = (640, 360) if a.preview else None
    stab, vig = not a.no_stabilize, not a.no_vignette

    if a.project:
        width, height, num, den = video_profile(a.entrada)
        Path(a.saida).write_text(
            project_xml(a.entrada, segs, a.vignette if vig else None, width, height, num, den,
                        title=Path(a.saida).stem, root=Path(a.saida).resolve().parent),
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
