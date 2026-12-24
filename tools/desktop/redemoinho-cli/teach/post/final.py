#!/usr/bin/env python3
"""Render final de uma aula com o kit de publicação, sem passo manual (`redemoinho teach final <lesson>`).

Entradas: o projeto do Kdenlive, a pasta `anim/` da aula e `publicacao.json` (título, descrição, tags,
capítulos e thumb, escritos antes). Confere tudo antes de começar e para dizendo o que falta. Depois
renderiza com todas as animações, gera thumb e legenda em paralelo e escreve o `publish.md`.
`--check` só confere.
"""
import argparse
import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
from teach import config  # noqa: E402
import render_final  # noqa: E402
import subtitles  # noqa: E402

GLOSSARY = HERE.parent / "assets/legenda-glossario.json"
REQUIRED = ("titulo", "descricao", "tags", "capitulos", "thumb")


def clock(seconds):
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def check_publication(pub, seconds):
    """Problemas do publicacao.json; lista vazia quando está completo."""
    problems = [f"falta `{key}`" for key in REQUIRED if not pub.get(key)]
    times = [at for at, _ in pub.get("capitulos", [])]
    if times and (times[0] != 0 or times != sorted(set(times)) or times[-1] >= seconds):
        problems.append("capítulos: começam em 0, crescem e cabem no vídeo")
    thumb = pub.get("thumb", {})
    if thumb and not (thumb.get("texto") and thumb.get("tempos")):
        problems.append("thumb: precisa de `texto` e `tempos`")
    return problems


def fix_words(words, glossary):
    """Troca os termos que o whisper erra, antes de montar os cartões (que assim nascem dentro do limite)."""
    for item in words:
        for pattern, replacement in glossary:
            item["word"] = re.sub(pattern, replacement, item["word"])
    return words


def publication_text(pub, video, srt, thumbs):
    chapters = "\n".join(f"{clock(at)} {title}" for at, title in pub["capitulos"])
    return (f"# Publicação: {pub['titulo']}\n\n## Título\n\n{pub['titulo']}\n\n## Descrição\n\n"
            f"{pub['descricao'].strip()}\n\nCapítulos:\n\n{chapters}\n\n"
            + (f"{pub['rodape'].strip()}\n\n" if pub.get("rodape") else "")
            + f"## Tags\n\n{', '.join(pub['tags'])}\n\n## Arquivos\n\n- Vídeo: `{video}`\n"
            f"- Legenda pt-BR: `{srt}`\n" + "".join(f"- Thumb: `{t}`\n" for t in thumbs))


def preflight(slug):
    lesson = config.scripts_dir() / slug
    project = config.output_dir() / slug / "edicao" / f"{slug}-previa.kdenlive"
    anim = lesson / "anim"
    if not project.is_file():
        raise SystemExit(f"falta o projeto {project}")
    if not (lesson / "publicacao.json").is_file():
        raise SystemExit(f"falta {lesson / 'publicacao.json'} ({', '.join(REQUIRED)})")
    pub = json.loads((lesson / "publicacao.json").read_text(encoding="utf-8"))
    cuts = render_final.project_cuts(project)
    problems = check_publication(pub, sum(n for _, _, n in cuts) / render_final.FPS)
    listing = anim / "edicao.json"
    events = json.loads(listing.read_text(encoding="utf-8")) if listing.is_file() else []
    render_final.check_animations(anim, events)
    problems += [f"falta o clipe {e['clip']}.webm" for e in events
                 if not (anim / "clips" / f"{e['clip']}.webm").is_file()]
    if not Path(config.whisper_model()).exists():
        problems.append(f"falta o modelo {config.whisper_model()}")
    if problems:
        raise SystemExit("render final recusado:\n  " + "\n  ".join(problems))
    return lesson, project, anim, pub, cuts, events


def make_subtitles(slug, lesson, video):
    srt = lesson / f"{slug}.pt-BR.srt"
    words = config.CACHE / "subtitles" / f"{slug}.render.words.json"
    words.parent.mkdir(parents=True, exist_ok=True)
    subtitles.transcribe(video, words, config.whisper_python(), config.whisper_model())
    glossary = json.loads(GLOSSARY.read_text(encoding="utf-8"))
    cues = subtitles.build(fix_words(subtitles.load_words(words), glossary))
    srt.write_text(subtitles.to_srt(cues), encoding="utf-8")
    if subtitles.check_file(srt):
        raise SystemExit(f"legenda fora do padrão: {srt}")
    return srt


def make_thumbs(lesson, video, thumb):
    cmd = [sys.executable, str(HERE / "thumbnail.py"), thumb["texto"], str(lesson / "thumb.png"),
           "--video", str(video), "--at", ",".join(str(t) for t in thumb["tempos"]), "--panel", "left"]
    if thumb.get("crop"):
        cmd += ["--crop", thumb["crop"]]
    subprocess.run(cmd, check=True)
    return [lesson / f"thumb-{n}.png" for n in range(1, len(thumb["tempos"]) + 1)]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("lesson")
    parser.add_argument("--check", action="store_true", help="só confere as entradas")
    args = parser.parse_args()
    slug = config.resolve_lesson(args.lesson)
    lesson, project, anim, pub, cuts, events = preflight(slug)
    print(f"ok: {len(events)} animações e publicação completa", flush=True)
    if args.check:
        return 0
    video = config.render_dir(slug) / f"{time.strftime('%Y-%m-%d %H-%M-%S')} final.mp4"
    listing = anim / "edicao.json"
    if not events:
        listing = config.CACHE / "sem-animacoes.json"
        listing.parent.mkdir(parents=True, exist_ok=True)
        listing.write_text("[]", encoding="utf-8")
    subprocess.run([sys.executable, str(HERE / "render_final.py"), str(project), str(listing), str(video),
                    "--clips", str(anim / "clips")], check=True)
    with ThreadPoolExecutor(2) as pool:
        srt = pool.submit(make_subtitles, slug, lesson, video)
        thumbs = pool.submit(make_thumbs, lesson, video, pub["thumb"])
        text = publication_text(pub, video, srt.result(), thumbs.result())
    (lesson / "publish.md").write_text(text, encoding="utf-8")
    print(f"pronto: {video}\n{lesson / 'publish.md'}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as error:
        raise SystemExit(str(error))
