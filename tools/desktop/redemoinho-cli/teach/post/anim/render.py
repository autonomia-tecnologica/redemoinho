#!/usr/bin/env python3
"""Cenas animadas de uma aula em webm VP9 com alfa, de forma determinística.

    python3 post/anim/render.py <lesson>/anim [cena ...]            # canvas/scenes.js -> clips/<scene>.webm
    python3 post/anim/render.py <lesson>/anim --stills folha.png cena:3,9 [...]   # quadros para conferir

- engine.js (aqui) tem o desenho comum; canvas/scenes.js (na aula) declara `SCENES['nome']` com `dur` e
  `draw(t)`, ou `card: [chamada, [linhas]]` para o cartão de texto.
- Cada quadro é função só de t: relógio e sorteio do navegador são recusados (use rnd(semente)).
- Precisa do pacote Python playwright e do chromium do sistema.
"""
import argparse
import base64
import io
import re
import shutil
import subprocess
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENGINE = HERE / "engine.js"
FONT = HERE.parents[1] / "assets/fonts/Quicksand.ttf"
MONO = HERE.parents[1] / "assets/fonts/JetBrainsMono-Medium.ttf"
FPS = 30
CLOCK_OR_LUCK = re.compile(r"Math\.random|Date\.now|new Date\b|performance\.now|crypto\.getRandomValues")


def check_scenes(source):
    """Recusa o que faria dois renders da mesma cena saírem diferentes."""
    found = CLOCK_OR_LUCK.search(source)
    if found:
        raise SystemExit(f"cena não determinística: {found.group(0)}; use t e rnd(semente)")
    return source


def open_page(playwright, scenes):
    browser = playwright.chromium.launch(executable_path=shutil.which("chromium"))
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    face = base64.b64encode(FONT.read_bytes()).decode()
    page.set_content('<canvas id="c" width="1920" height="1080"></canvas>')
    page.evaluate("""async data => { const face = new FontFace('Q', `url(data:font/ttf;base64,${data})`,
                  {weight: '300 700'}); await face.load(); document.fonts.add(face); }""", face)
    mono = base64.b64encode(MONO.read_bytes()).decode()
    page.evaluate("""async data => { const face = new FontFace('M', `url(data:font/ttf;base64,${data})`,
                  {weight: '500'}); await face.load(); document.fonts.add(face); }""", mono)
    page.add_script_tag(content=ENGINE.read_text(encoding="utf-8"))
    page.add_script_tag(content=scenes)
    if errors:
        raise SystemExit(errors[0])
    return browser, page


def frame(page, name, t):
    return base64.b64decode(page.evaluate("([n, t]) => draw(n, t)", [name, t]).split(",", 1)[1])


def render(job):
    from playwright.sync_api import sync_playwright

    name, scenes, clips = job
    with sync_playwright() as playwright:
        browser, page = open_page(playwright, scenes)
        seconds = page.evaluate("n => SCENES[n].dur", name)
        ffmpeg = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
             "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-crf", "24", "-b:v", "0", "-row-mt", "1",
             "-cpu-used", "4", "-g", "60", str(clips / f"{name}.webm")], stdin=subprocess.PIPE)
        for number in range(round(seconds * FPS)):
            ffmpeg.stdin.write(frame(page, name, number / FPS))
        ffmpeg.stdin.close()
        browser.close()
    if ffmpeg.wait():
        raise SystemExit(f"ffmpeg falhou em {name}")
    return f"{name} {seconds}s"


def contact_sheet(page, specs, out):
    from PIL import Image

    tiles = []
    for spec in specs:
        name, times = spec.split(":")
        for t in times.split(","):
            image = Image.open(io.BytesIO(frame(page, name, float(t)))).convert("RGBA")
            back = Image.new("RGBA", image.size, (38, 36, 44, 255))
            back.alpha_composite(image)
            tiles.append(back.resize((640, 360)))
    sheet = Image.new("RGB", (1928, 364 * ((len(tiles) + 2) // 3)), "white")
    for number, tile in enumerate(tiles):
        sheet.paste(tile, (644 * (number % 3), 364 * (number // 3)))
    sheet.save(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("anim", type=Path, help="pasta anim/ da aula")
    parser.add_argument("scenes", nargs="*", help="nomes das cenas (ou cena:t1,t2 com --stills)")
    parser.add_argument("--stills", metavar="PNG", help="folha de quadros em vez dos clipes")
    args = parser.parse_args()
    source = check_scenes((args.anim / "canvas/scenes.js").read_text(encoding="utf-8"))
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise SystemExit("falta o pacote Python playwright") from None
    with sync_playwright() as playwright:
        browser, page = open_page(playwright, source)
        if args.stills:
            contact_sheet(page, args.scenes, args.stills)
        names = args.scenes or page.evaluate("Object.keys(SCENES)")
        browser.close()
    if args.stills:
        return
    clips = args.anim / "clips"
    clips.mkdir(exist_ok=True)
    with ProcessPoolExecutor(6) as pool:
        for done in pool.map(render, [(name, source, clips) for name in names]):
            print(done, flush=True)


if __name__ == "__main__":
    main()
