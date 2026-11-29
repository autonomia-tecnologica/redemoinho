"""Converte cifras do Ultimate Guitar (HTML) para Markdown pronto para o Obsidian.

Como usar:
    1. Instale a dependência:  pip install beautifulsoup4
    2. Salve cada cifra como .html contendo o bloco <code> copiado do site, na pasta ./in
    3. Execute:  python html_to_md_chords.py
    4. Os .md são gerados em ./out com o mesmo nome, sem título, com <pre> na cifra
       e linhas de acorde inteiras em <b>.
"""

import re
from pathlib import Path

from bs4 import BeautifulSoup

# Espaços Unicode que o UG pode usar no lugar do espaço comum (mapeados 1:1)
_UNICODE_SPACES = re.compile(r"[\xa0\u2000-\u200a\u202f\u205f\u3000]")


def is_chord_span(element):
    """Identifica o span de acorde por atributo (data-name / data-chord),
    em vez de classes CSS, que podem mudar a cada versão do site."""
    if getattr(element, "name", None) != "span":
        return False
    attrs = getattr(element, "attrs", {}) or {}
    return "data-name" in attrs or "data-chord" in attrs


def iter_segments(node):
    """Percorre a árvore gerando (texto, eh_acorde) preservando a ordem.

    Textos soltos viram segmentos próprios; spans de acorde são marcados;
    <br> vira quebra de linha; tags aninhadas (ex.: <b> na letra) são
    percorridas recursivamente.
    """
    for child in getattr(node, "children", ()):
        if isinstance(child, str):
            yield child, False
        elif child.name == "br":
            yield "\n", False
        elif is_chord_span(child):
            yield child.get_text(), True
        else:
            yield from iter_segments(child)


def build_lines(container):
    """Agrupa os segmentos em linhas lógicas, preservando o espaçamento exato."""
    lines = []
    current = None
    line_ended = True  # o último segmento terminou em quebra de linha?

    for text, has_chord in iter_segments(container):
        text = _UNICODE_SPACES.sub(" ", text)
        if not text:
            continue

        for part in text.splitlines(keepends=True):
            if line_ended:
                current = []
                lines.append(current)
            current.append({"text": part, "is_chord": has_chord})
            line_ended = part.endswith(("\n", "\r"))

    return lines


def has_lyric_text(segments):
    """True se a linha tem letra de verdade (ignora espaços e anotações
    entre parênteses como (x2), (intro), etc.)."""
    text = "".join(s["text"] for s in segments if not s["is_chord"])
    text = re.sub(r"\([^)]*\)", "", text)
    return any(ch.isalnum() for ch in text)


def render_markdown(lines):
    """Converte as linhas de segmentos no texto final, com <b> nas linhas de acorde."""
    rendered = []
    for segments in lines:
        line_text = "".join(s["text"] for s in segments).rstrip("\r\n")
        if any(s["is_chord"] for s in segments) and not has_lyric_text(segments):
            rendered.append(f"<b>{line_text}</b>")
        else:
            rendered.append(line_text)
    return "\n".join(rendered)


def process_html_file(file_path):
    """Converte um arquivo .html e devolve o conteúdo .md (ou None se inválido)."""
    content = Path(file_path).read_text(encoding="utf-8-sig")

    soup = BeautifulSoup(content, "html.parser")
    code_tag = soup.find("code") or soup.find("pre")
    if code_tag is None:
        return None

    # Remove elementos sem utilidade na cifra (ex.: botão "X" de rolagem do UG)
    for div in code_tag.find_all("div"):
        div.decompose()

    container = code_tag.find("pre") or code_tag
    lines = build_lines(container)
    if not lines:
        return None

    return f"<pre>{render_markdown(lines)}</pre>"


def convert_all():
    base_dir = Path(__file__).resolve().parent
    input_dir = base_dir / "in"
    output_dir = base_dir / "out"

    if not input_dir.is_dir():
        print(f"Pasta não encontrada: {input_dir}")
        return

    output_dir.mkdir(exist_ok=True)

    files = sorted(input_dir.glob("*.html"))
    if not files:
        print(f"Nenhum arquivo .html em {input_dir}")
        return

    for file_path in files:
        try:
            markdown = process_html_file(file_path)
        except Exception as error:
            print(f"[ERRO] {file_path.name}: {error}")
            continue

        if markdown is None:
            print(f"[AVISO] {file_path.name}: bloco <code> não encontrado; ignorado.")
            continue

        output_path = output_dir / f"{file_path.stem}.md"
        output_path.write_text(markdown + "\n", encoding="utf-8")
        print(f"[OK] {file_path.name} -> {output_path.name}")


if __name__ == "__main__":
    convert_all()