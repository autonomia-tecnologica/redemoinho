"""Roteiro of a redemoinho teach lesson: a short markdown sheet printed as a clean A4 in sans serif.

Source format (`script.md`):

    # 1. Bloco                         number x: a block (same title as an interlude)
    > Mídias: anim:hand (embaralhar)    optional box, right under the block heading
    ## 1.1. Tópico                     number x.x: a topic
    - Frase técnica.                   bullets are not numbered
      ELI5: A mesma ideia para uma criança.   optional, for complex subjects
    > Mídias: anim:table                optional boxes, only AFTER the bullets of the topic
    > Lembrar: 1949, von Neumann       for what is hard to memorize and does not fit the sentence

Every bullet is one technical sentence; the ELI5 sentence under it is optional (complex lessons). Dates and people go inside the
technical sentence when short; a "Lembrar" box is for the rest. Media is never mixed into the
bullets: it is a box that says which slides exist in that subject.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from teach.script_style import CSS, STUDY_CSS
from teach import config
from teach import media as media_pool

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_DIR = Path(__file__).resolve().parents[5] / "docs" / "tools" / "teach" / "script"
HARNESS = SCRIPT_DIR / "harness.md"
TEMPLATE = SCRIPT_DIR / "template.md"
FONT = ROOT / "assets" / "fonts" / "Quicksand.ttf"
MAX_PAGES = 2
LONG_TECH = 220  # characters; a technical sentence longer than this is not "curta"

H1_RE = re.compile(r"^#\s+(\d+)\.\s+(\S.*?)\s*$")
H2_RE = re.compile(r"^##\s+(\d+)\.(\d+)\.\s+(\S.*?)\s*$")
BULLET_RE = re.compile(r"^-\s+(\S.*?)\s*$")
ELI5_RE = re.compile(r"^\s+ELI5:\s*(\S.*?)\s*$")
CALLOUT_RE = re.compile(r"^>\s*(Mídias|Midias|Lembrar):\s*(\S.*?)\s*$", re.IGNORECASE)
MEDIA_ITEM_RE = re.compile(r"^(anim|video|img):(\S+)(?:\s+\((.*)\))?\s*$")


def slugify(text: str) -> str:
    """Folder name from a title: lower case, no accents, a-z 0-9 and hyphen."""
    import unicodedata

    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", folded.lower()).strip("-") or "video"


def resolve_path(value: str | None) -> Path:
    if value:
        path = Path(value)
        path = path if path.is_absolute() else Path.cwd() / path
        if path.is_file():
            return path
        slug = config.resolve_lesson(value)  # the lesson, by folder or title: `introducao`, `Introdução`
        path = config.scripts_dir() / slug / "script.md"
        if not path.is_file():
            raise RuntimeError(
                f"a lesson `{slug}` não tem roteiro (script.md); crie com `redemoinho teach script new {slug}`"
            )
        return path
    path = config.latest_script()
    if path is None:
        raise RuntimeError(
            "essa lesson não tem roteiro (script.md); crie com `redemoinho teach script new <lesson>`"
        )
    return path


def load_lesson(path: Path) -> dict | None:
    lesson_path = path.parent / "lesson.json"
    try:
        data = json.loads(lesson_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def callout_kind(label: str) -> str:
    return "media" if label.lower() in ("mídias", "midias") else "remember"


def parse(text: str, lesson: dict | None = None) -> tuple[list[dict], list[str], list[str]]:
    """Returns (blocks, errors, warnings). A block is
    {num, title, callouts, sections: [{num, title, bullets: [{tech, eli5}], callouts}]}."""
    blocks: list[dict] = []
    errors: list[str] = []
    warnings: list[str] = []
    block: dict | None = None
    section: dict | None = None
    pending: dict | None = None  # a bullet waiting for its ELI5 line

    def close_pending() -> None:
        nonlocal pending
        pending = None  # the ELI5 line is optional; it only applies right under its bullet

    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        m_eli5 = ELI5_RE.match(line)
        if m_eli5:
            if pending is None:
                errors.append(f"linha {number}: ELI5 sem o bullet técnico logo acima.")
            else:
                pending["eli5"] = m_eli5.group(1)
                pending = None
            continue
        close_pending()

        m1, m2 = H1_RE.match(line), H2_RE.match(line)
        if m1:
            expected = (blocks[-1]["num"] + 1) if blocks else 1
            if int(m1.group(1)) != expected:
                errors.append(f"linha {number}: bloco {m1.group(1)}; esperava {expected}.")
            block = {"num": int(m1.group(1)), "title": m1.group(2), "callouts": [], "sections": []}
            blocks.append(block)
            section = None
            continue
        if m2:
            if block is None:
                errors.append(f"linha {number}: tópico fora de um bloco (`# 1. Bloco`).")
                continue
            expected = (block["sections"][-1]["sub"] + 1) if block["sections"] else 1
            if int(m2.group(1)) != block["num"] or int(m2.group(2)) != expected:
                errors.append(
                    f"linha {number}: tópico {m2.group(1)}.{m2.group(2)}; "
                    f"esperava {block['num']}.{expected}."
                )
            section = {
                "num": block["num"],
                "sub": int(m2.group(2)),
                "title": m2.group(3),
                "bullets": [],
                "callouts": [],
            }
            block["sections"].append(section)
            continue

        m_bullet = BULLET_RE.match(line)
        if m_bullet:
            if section is None:
                errors.append(f"linha {number}: bullet fora de um tópico (`## 1.1. Tópico`).")
                continue
            if section["callouts"]:
                errors.append(
                    f"linha {number}: bullet depois de uma caixa; mídias e lembretes "
                    "ficam no fim do tópico, sem misturar."
                )
            bullet = {"tech": m_bullet.group(1), "eli5": ""}
            section["bullets"].append(bullet)
            pending = bullet
            if len(bullet["tech"]) > LONG_TECH:
                warnings.append(
                    f"linha {number}: frase técnica de {len(bullet['tech'])} caracteres; "
                    "a ideia é curta."
                )
            continue

        m_call = CALLOUT_RE.match(line)
        if m_call:
            target = section if section is not None else block
            if target is None:
                errors.append(f"linha {number}: caixa fora de um bloco.")
                continue
            if section is None and block["sections"]:
                continue  # unreachable: section is set once a topic opened
            kind = callout_kind(m_call.group(1))
            item = m_call.group(2)
            if kind == "media":
                media = MEDIA_ITEM_RE.match(item)
                if not media:
                    errors.append(
                        f"linha {number}: mídia no formato `anim:hand (nota)`, `video:x.mp4` ou `img:x.png`."
                    )
                    continue
                if media.group(1) == "anim" and not media_pool.is_animation(
                    f"anim:{media.group(2)}", lesson
                ):
                    errors.append(f"linha {number}: animação desconhecida `anim:{media.group(2)}`.")
            target["callouts"].append({"kind": kind, "text": item, "line": number})
            continue

        if line.lstrip().startswith(("-", "*", "+")) and line.startswith(" "):
            errors.append(f"linha {number}: sem bullet aninhado; cada bullet é uma frase técnica (com ELI5 opcional logo abaixo).")
        elif line.startswith("#"):
            errors.append(f"linha {number}: use `# 1. Bloco` ou `## 1.1. Tópico`.")
        elif line.startswith(">"):
            errors.append(f"linha {number}: caixa é `> Mídias: ...` ou `> Lembrar: ...`.")
        else:
            errors.append(
                f"linha {number}: sem prosa solta; use bullet com a frase técnica."
            )
    close_pending()

    if not blocks:
        errors.append("o roteiro precisa de ao menos um bloco (`# 1. Bloco`).")
    for item in blocks:
        if not item["sections"]:
            errors.append(f"bloco {item['num']} sem tópicos.")
        for sec in item["sections"]:
            if not sec["bullets"]:
                errors.append(f"tópico {sec['num']}.{sec['sub']} sem bullets.")
    return blocks, errors, warnings


def check_text(path: Path) -> tuple[list[str], list[str], dict]:
    lesson = load_lesson(path)
    blocks, errors, warnings = parse(path.read_text(encoding="utf-8"), lesson)
    interludes: list[str] = []
    if lesson is None:
        warnings.append("sem lesson.json ao lado do roteiro; stages e mídias ficam sem estado.")
    else:
        raw = lesson.get("interludes", [])
        if not isinstance(raw, list) or any(not isinstance(t, str) or not t.strip() for t in raw):
            errors.append("lesson.json: interludes é uma lista de títulos (texto não vazio).")
        else:
            interludes = raw
    titles = [b["title"] for b in blocks]
    for title in interludes:
        if title not in titles:
            warnings.append(f"o interlúdio «{title}» não é título de nenhum bloco do roteiro.")
    media: list[tuple[str, str]] = []
    for item in blocks:
        for call in item["callouts"]:
            if call["kind"] == "media":
                media.append((f"{item['num']}", call["text"]))
        for sec in item["sections"]:
            for call in sec["callouts"]:
                if call["kind"] == "media":
                    media.append((f"{sec['num']}.{sec['sub']}", call["text"]))
    stats = {
        "blocks": blocks,
        "sections": sum(len(b["sections"]) for b in blocks),
        "bullets": sum(len(s["bullets"]) for b in blocks for s in b["sections"]),
        "media": media,
        "interludes": interludes,
        "lesson": lesson,
    }
    return errors, warnings, stats


def print_report(path: Path, errors: list[str], warnings: list[str], stats: dict) -> None:
    print(f"roteiro: {path}")
    print(
        f"blocos: {len(stats['blocks'])} · tópicos: {stats['sections']} · "
        f"bullets: {stats['bullets']}"
    )
    if stats["media"]:
        print("mídias: " + ", ".join(f"{where} {text.split(' (')[0]}" for where, text in stats["media"]))
    if stats["interludes"]:
        print("interlúdios (na edição): " + " → ".join(stats["interludes"]))
    for item in errors:
        print(f"ERRO  {item}")
    for item in warnings:
        print(f"AVISO {item}")
    if not errors:
        print("ok." if not warnings else "ok, com avisos.")


# ---- print: HTML -> PDF with chromium ---------------------------------------


def _inline(text: str) -> str:
    out = html.escape(text, quote=False)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", out)
    return re.sub(r"\^(\d+)", r"<sup>\1</sup>", out)


def _callouts_html(callouts: list[dict]) -> str:
    parts = []
    for kind, label, icon in (("media", "Mídias neste assunto", "▶"), ("remember", "Para lembrar", "●")):
        items = [c["text"] for c in callouts if c["kind"] == kind]
        if not items:
            continue
        rows = []
        for text in items:
            if kind == "media":
                m = MEDIA_ITEM_RE.match(text)
                rows.append(
                    f'<li><span class="chip">{html.escape(m.group(1))}:{html.escape(m.group(2))}</span>'
                    + (f" {_inline(m.group(3))}" if m and m.group(3) else "")
                    + "</li>"
                )
            else:
                rows.append(f"<li>{_inline(text)}</li>")
        parts.append(
            f'<aside class="box {kind}"><div class="box-title"><span>{icon}</span> {label}</div>'
            f'<ul>{"".join(rows)}</ul></aside>'
        )
    return "".join(parts)




def render_html(blocks: list[dict], lesson: dict | None) -> str:
    title = html.escape((lesson or {}).get("title", "Roteiro"))
    meta = html.escape((lesson or {}).get("duration", ""))
    interludes = set((lesson or {}).get("interludes", []))
    body = [f'<header><h1>{title}</h1><div class="meta">Roteiro · {meta}</div></header>']
    for block in blocks:
        tag = '<span class="tag">interlúdio</span>' if block["title"] in interludes else ""
        body.append(
            f'<section class="block"><div class="block-title"><span class="num">{block["num"]}</span>'
            f'{html.escape(block["title"])} {tag}</div>{_callouts_html(block["callouts"])}'
        )
        for sec in block["sections"]:
            points = "".join(
                f'<li><div class="tech">{_inline(b["tech"])}</div>'
                + (f'<div class="eli5"><b>ELI5</b>{_inline(b["eli5"])}</div>' if b["eli5"] else "")
                + "</li>"
                for b in sec["bullets"]
            )
            body.append(
                f'<div class="section"><div class="section-title"><span class="n">{sec["num"]}.{sec["sub"]}</span>'
                f'{html.escape(sec["title"])}</div><ul class="points">{points}</ul>'
                f'{_callouts_html(sec["callouts"])}</div>'
            )
        body.append("</section>")
    css = CSS.replace("@FONT@", FONT.as_uri())
    return (
        '<!doctype html><html lang="pt-BR"><meta charset="utf-8">'
        f"<title>{title}</title><style>{css}</style><body>{''.join(body)}</body></html>"
    )


def study_path(path: Path) -> Path:
    lesson = load_lesson(path) or {}
    return path.parent / str(lesson.get("study") or "study.md")


def render_study_html(text: str, lesson: dict | None) -> str:
    """The study guide, same look as the roteiro, no page limit."""
    try:
        import markdown

        body = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"])
    except ImportError:
        pandoc = shutil.which("pandoc")
        if not pandoc:
            raise RuntimeError("precisa do módulo python `markdown` ou do `pandoc` para o guia")
        body = subprocess.run(
            [pandoc, "-f", "gfm", "-t", "html"], input=text, capture_output=True, text=True, check=True
        ).stdout
    body = body.replace("<strong>[confirmar", '<strong class="todo">[confirmar')
    title = html.escape((lesson or {}).get("title", "Guia de estudo"))
    css = (CSS + STUDY_CSS).replace("@FONT@", FONT.as_uri())
    return (
        '<!doctype html><html lang="pt-BR"><meta charset="utf-8">'
        f"<title>{title}: guia de estudo</title><style>{css}</style><body>{body}</body></html>"
    )


def _print_study(path: Path) -> int:
    source = study_path(path)
    if not source.is_file():
        print(f"guia de estudo não encontrado: {source}", file=sys.stderr)
        return 1
    html_path = source.with_suffix(".print.html")
    html_path.write_text(
        render_study_html(source.read_text(encoding="utf-8"), load_lesson(path)), encoding="utf-8"
    )
    return _chromium_pdf(html_path, source.with_suffix(".pdf"), limit=None)


def _chromium_pdf(html_path: Path, pdf_path: Path, limit: int | None) -> int:
    chromium = shutil.which("chromium")
    if not chromium:
        html_path.unlink(missing_ok=True)
        raise RuntimeError("chromium não encontrado para gerar o PDF")
    try:
        subprocess.run(
            [
                chromium,
                "--headless",
                "--no-sandbox",
                "--disable-gpu",
                "--no-pdf-header-footer",
                f"--print-to-pdf={pdf_path}",
                html_path.as_uri(),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    finally:
        html_path.unlink(missing_ok=True)
    print(f"pdf: {pdf_path}")
    if shutil.which("pdfinfo"):
        info = subprocess.run(
            ["pdfinfo", str(pdf_path)], capture_output=True, text=True, check=False
        ).stdout
        pages = next(
            (line.split(":", 1)[1].strip() for line in info.splitlines() if line.startswith("Pages:")),
            "?",
        )
        print(f"páginas: {pages}")
        if limit is not None and pages.isdigit() and int(pages) > limit:
            print(f"AVISO: o PDF saiu com {pages} páginas; o limite é {limit}. Corte.", file=sys.stderr)
    return 0


def _print_pdf(path: Path, study: bool = False) -> int:
    if study:
        return _print_study(path)
    errors, warnings, stats = check_text(path)
    print_report(path, errors, warnings, stats)
    if errors:
        print("não vou gerar PDF enquanto houver erro; corrija o roteiro primeiro.", file=sys.stderr)
        return 1
    html_path = path.with_suffix(".print.html")
    html_path.write_text(render_html(stats["blocks"], stats["lesson"]), encoding="utf-8")
    return _chromium_pdf(html_path, path.with_suffix(".pdf"), limit=MAX_PAGES)


# ---- commands ----------------------------------------------------------------


def create_lesson(title: str, description: str = "", slug: str = "") -> tuple[Path, Path]:
    """`teach new`: a folder with a lesson.json (name and description) and nothing else.
    The roteiro and the study guide are added later, only if the video needs them."""
    title = title.strip()
    if not title:
        raise RuntimeError("a lesson precisa de um título")
    slug = slugify(slug or title)  # the folder name is derived; nobody has to type it
    folder = config.scripts_dir() / slug
    lesson_path = folder / "lesson.json"
    if lesson_path.exists():
        raise RuntimeError(f"a lesson já existe: {folder}")
    folder.mkdir(parents=True, exist_ok=True)
    data = {
        "id": slug,
        "title": title,
        "description": description.strip(),
        "seed": 20261210,
        "interludes": [],
        "stages": [],
        "assets": [],
    }
    lesson_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return folder, lesson_path


def cmd_lesson_new(ctx, args: argparse.Namespace) -> int:
    folder, lesson_path = create_lesson(args.title, args.description or "", args.slug or "")
    out, t = ctx.out, ctx.t
    paint = ctx.theme.paint
    out.ok(f"{t('lesson.created')}: {paint('brand', args.title.strip())}")
    out.row(t("start.folder"), str(config.record_dir(folder.name)), style="link")
    out.row("lesson.json", str(lesson_path), style="link")
    out.say()
    out.say(f"  {paint('muted', t('lesson.to_record') + ':')} {paint('command', 'redemoinho teach start ' + folder.name)}")
    out.say(f"  {paint('muted', t('lesson.optional') + ':')} {paint('command', 'redemoinho teach script new ' + folder.name)}")
    return 0


def cmd_new(args: argparse.Namespace) -> int:
    """`script new <lesson>`: adds the roteiro to a lesson (creates the lesson if it is new)."""
    slug = slugify(args.path or "video")
    folder = config.scripts_dir() / slug
    target = folder / "script.md"
    if target.exists():
        raise RuntimeError(f"já existe: {target}")
    if not (folder / "lesson.json").exists():
        create_lesson(args.path or slug, slug=slug)
    target.write_text(TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
    lesson_path = folder / "lesson.json"
    data = json.loads(lesson_path.read_text(encoding="utf-8"))
    data["script"] = "script.md"
    lesson_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(target)
    print("preencha os blocos e rode: redemoinho teach script check " + str(target))
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    path = resolve_path(args.path)
    errors, warnings, stats = check_text(path)
    print_report(path, errors, warnings, stats)
    return 1 if errors else 0


def cmd_print(args: argparse.Namespace) -> int:
    return _print_pdf(resolve_path(args.path), getattr(args, "study", False))


def open_in_default_browser(path: Path) -> bool:
    """Abre `path` no navegador padrão; o `xdg-open` usaria o dono do PDF (talvez o Chromium)."""
    try:
        browser = subprocess.run(["xdg-settings", "get", "default-web-browser"],
                                 capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        browser = ""
    launcher = shutil.which("gtk-launch")
    if browser and launcher:
        subprocess.Popen(
            [launcher, browser, path.resolve().as_uri()],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
        )
        return True
    opener = shutil.which("xdg-open")
    if not opener:
        return False
    subprocess.Popen(
        [opener, str(path)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
    )
    return True


def cmd_open(args: argparse.Namespace) -> int:
    path = resolve_path(args.path)
    study = getattr(args, "study", False)
    result = _print_pdf(path, study)
    if result != 0:
        return result
    pdf_path = (study_path(path) if study else path).with_suffix(".pdf")
    if open_in_default_browser(pdf_path):
        print(f"aberto: {pdf_path}")
    else:
        print(f"pdf: {pdf_path} (navegador não encontrado)")
    return 0


def cmd_harness(_args: argparse.Namespace) -> int:
    print(HARNESS.read_text(encoding="utf-8"))
    print(f"\n(modelo: {TEMPLATE})")
    return 0


def main(args: argparse.Namespace) -> int:
    action = getattr(args, "action", "harness")
    if action == "new":
        return cmd_new(args)
    if action == "check":
        return cmd_check(args)
    if action == "print":
        return cmd_print(args)
    if action == "open":
        return cmd_open(args)
    return cmd_harness(args)
