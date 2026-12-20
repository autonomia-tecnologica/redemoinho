#!/usr/bin/env python3
"""Builds the channel thumbnail (1920x1080, Full HD like the whole channel): photo on the left, fade to purple on the right, big short title.

Usage:
  thumbnail.py "Title" out.png [--photo face.jpg]
  thumbnail.py "Line one|line two" out.png --video talk.mp4 --at 342 --panel left
  thumbnail.py "Title" out.png --video talk.mp4 [--candidates 3] [--seed 1] [--window START,END] [--at T1,T2,..] [--crop X,Y,W,H]

Layers, bottom to top: dark base, photo (optional, on the left, cropped to cover), purple fade, title.
Without a photo the left side stays as the dark base, so the photo can be added later with the same command.

--video takes the photo from frames of a video: it draws N timestamps with a seeded random generator (same seed,
same frames), saves each frame cropped to the left area, and renders out-1.png, out-2.png, ... plus out.json with the
seed, the times and the crop, so the person only picks a number. The frames are at least 3 s apart and stay
inside --window (default: 1 s after the start to 1 s before the end). --at forces exact times instead of drawing.
--crop is the region of the video frame in pixels (default: full height, centered, with the aspect of the left area);
set it once for a fixed camera framing (e.g. waist up). Deterministic: same inputs, same pixels.
"""
import argparse, html, json, random, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
W, H = 1920, 1080
PHOTO_W = int(W * 0.62)   # width of the area on the left where the photo lives
COR = dict(base="#1a1a1a", marca="#7c3aed", escura="#4c1d95", texto="#ffffff")
PW, PH, PANEL_W = 1280, 720, 500  # layout painel
MIN_GAP = 3.0             # seconds between drawn frames

def chromium_shot(page_html, out, tmp, width=W, height=H):
    p = Path(tmp) / "thumb.html"; p.write_text(page_html, encoding="utf-8")
    subprocess.run(["chromium", "--headless", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                    "--allow-file-access-from-files", "--force-device-scale-factor=1",
                    f"--window-size={width},{height}", f"--screenshot={out}", p.as_uri()],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def render(title, photo, out):
    fonts = (HERE / "public/fonts").as_uri()
    img = f'<img class=photo src="{Path(photo).resolve().as_uri()}">' if photo else ""
    page = f"""<!doctype html><meta charset=utf-8><style>
@font-face{{font-family:Quicksand;font-weight:600;src:url({fonts}/font-quicksand-600.woff2)}}
html,body{{margin:0;width:{W}px;height:{H}px;overflow:hidden}}
body{{position:relative;background:{COR['base']}}}
.photo{{position:absolute;left:0;top:0;width:{PHOTO_W}px;height:{H}px;object-fit:cover;object-position:center top}}
.fade{{position:absolute;inset:0;background:linear-gradient(90deg,rgba(124,58,237,0) 0%,rgba(124,58,237,0) 30%,{COR['marca']} 62%,{COR['escura']} 100%)}}
.title{{position:absolute;left:{int(W*0.52)}px;top:0;width:{int(W*0.44)}px;height:{H}px;display:flex;align-items:center;
 font:600 {int(H*0.15)}px/1.08 Quicksand,sans-serif;color:{COR['texto']};text-shadow:0 4px 24px rgba(0,0,0,.35)}}
</style>{img}<div class=fade></div><div class=title><span>{html.escape(title)}</span></div>"""
    with tempfile.TemporaryDirectory() as tmp:
        chromium_shot(page, out, tmp)

def render_panel(title, photo, out, side):
    """Layout publicado no canal: painel roxo com o logo e o título de um lado, a foto do outro. 1280x720."""
    logo = (HERE / "assets/at-logo-on-purple.png").as_uri()
    fonts = (HERE / "post/public/fonts").as_uri()
    other = "right" if side == "left" else "left"
    img = f'<img class=photo src="{Path(photo).resolve().as_uri()}">' if photo else ""
    page = f"""<!doctype html><meta charset=utf-8><style>
@font-face{{font-family:Quicksand;font-weight:600;src:url({fonts}/font-quicksand-600.woff2)}}
html,body{{margin:0;width:{PW}px;height:{PH}px;overflow:hidden}}
body{{position:relative;background:{COR['base']}}}
.photo{{position:absolute;{other}:0;top:0;width:{PW - PANEL_W}px;height:{PH}px;object-fit:cover;object-position:center top}}
.panel{{position:absolute;{side}:0;top:0;width:{PANEL_W}px;height:{PH}px;box-sizing:border-box;
 background:linear-gradient(180deg,#3b0f75,#4c1d95);border-{other}:3px solid #c4b5fd}}
.logo{{position:absolute;left:40px;top:44px;width:300px}}
.bar{{position:absolute;left:40px;top:300px;width:65px;height:6px;border-radius:3px;background:#c4b5fd}}
.title{{position:absolute;left:40px;top:336px;width:{PANEL_W - 64}px;text-transform:uppercase;
 font:600 58px/1.14 Quicksand,sans-serif;color:{COR['texto']}}}
</style>{img}<div class=panel><img class=logo src="{logo}"><div class=bar></div>
<div class=title>{html.escape(title).replace("|", "<br>")}</div></div>"""
    with tempfile.TemporaryDirectory() as tmp:
        chromium_shot(page, out, tmp, PW, PH)

def probe(video):
    j = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)]))
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    w, h = v["width"], v["height"]
    for sd in v.get("side_data_list", []):
        if abs(sd.get("rotation", 0)) in (90, 270):
            w, h = h, w
    return w, h, float(j["format"]["duration"])

def draw_times(n, start, end, seed):
    rng, times = random.Random(seed), []
    for _ in range(2000):
        if len(times) == n:
            break
        t = round(rng.uniform(start, end), 3)
        if all(abs(t - u) >= MIN_GAP for u in times):
            times.append(t)
    if len(times) < n:
        sys.exit(f"window {start:.1f}-{end:.1f} s is too short for {n} frames {MIN_GAP:.0f} s apart")
    return sorted(times)

def default_crop(w, h):
    cw = min(w, round(h * PHOTO_W / H)); return ((w - cw) // 2, 0, cw, h)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("title"); ap.add_argument("out")
    ap.add_argument("--photo", help="photo placed under the fade, on the left")
    ap.add_argument("--video", help="take the photo from frames of this video")
    ap.add_argument("--candidates", type=int, default=3)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--window", help="START,END in seconds")
    ap.add_argument("--at", help="exact times in seconds, comma separated")
    ap.add_argument("--crop", help="X,Y,W,H in video pixels")
    ap.add_argument("--panel", choices=("left", "right"),
                    help="layout do canal: painel com logo e título; use | para quebrar a linha")
    a = ap.parse_args()
    draw = (lambda t, p, o: render_panel(t, p, o, a.panel)) if a.panel else render
    if not a.video:
        draw(a.title, a.photo, a.out); print(f"ok: {a.out}"); return
    vw, vh, dur = probe(a.video)
    if a.at:
        times = [float(x) for x in a.at.split(",")]
    else:
        start, end = (float(x) for x in a.window.split(",")) if a.window else (1.0, dur - 1.0)
        times = draw_times(a.candidates, start, end, a.seed)
    crop = tuple(int(x) for x in a.crop.split(",")) if a.crop else default_crop(vw, vh)
    base = Path(a.out); stem = base.with_suffix("")
    made = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, t in enumerate(times, 1):
            frame = Path(tmp) / f"frame-{i}.png"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", a.video, "-frames:v", "1",
                            "-vf", "crop={}:{}:{}:{}".format(crop[2], crop[3], crop[0], crop[1]), str(frame)], check=True)
            out = f"{stem}-{i}{base.suffix}"
            draw(a.title, frame, out); made.append({"n": i, "time": t, "file": out})
    meta = {"video": str(a.video), "seed": None if a.at else a.seed, "crop": list(crop), "candidates": made}
    Path(f"{stem}.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    for m in made:
        print(f"ok: {m['file']} (frame at {m['time']:.3f} s)")

main()
