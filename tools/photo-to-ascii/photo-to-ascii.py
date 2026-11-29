#!/usr/bin/env python3
"""Converte uma foto em ASCII art já pronta para imprimir (PNG + PDF em A4).

Uso:
    photo-to-ascii.py input.jpg
    photo-to-ascii.py input.jpg --out output --columns 180 --ramp fine

Guarda os parâmetros usados em config.json (mesma pasta do
script) e os reusa como padrão na próxima chamada — passe --no-save-config
para não gravar, ou --config outro.json para usar outro arquivo.
"""

import argparse
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = SCRIPT_DIR / "config.json"

FONT_CANDIDATES = [
    "/usr/share/fonts/TTF/DejaVuSansMono.ttf",
    "/usr/share/fonts/TTF/HackNerdFontMono-Regular.ttf",
    "/usr/share/fonts/liberation/LiberationMono-Regular.ttf",
    "/usr/share/fonts/noto/NotoSansMono-Regular.ttf",
]

RAMPS = {
    # claro -> escuro (fundo branco, tinta preta)
    "simple": " .:-=+*#%@",
    "fine": " .'`^\",:;Il!i><~+_-?][}{1)(|\\/tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$",
    "blocks": " ░▒▓█",
}

PAGE_MM = {
    "A4": (210.0, 297.0),
    "A5": (148.0, 210.0),
    "Letter": (215.9, 279.4),
}

MM_PER_INCH = 25.4


def find_default_font() -> str:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return path
    raise FileNotFoundError(
        "Nenhuma fonte monoespaçada padrão encontrada; passe --font com o caminho de uma .ttf"
    )


def load_config(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text())
    return {}


def save_config(path: Path, cfg: dict) -> None:
    path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False, sort_keys=True))


def mm_to_px(mm: float, dpi: int) -> int:
    return round(mm / MM_PER_INCH * dpi)


def clahe(gray: np.ndarray, tiles=(8, 8), clip_limit: float = 2.0) -> np.ndarray:
    """Equalização de histograma local (CLAHE), sem depender de OpenCV.

    É o que recupera detalhe de sombra num rosto (olho, nariz, contorno) que
    um autocontrast global apaga — crucial pra foto de retrato virar ascii
    legível em vez de uma mancha de meio-tom.
    """
    h, w = gray.shape
    ty, tx = tiles
    tile_h = math.ceil(h / ty)
    tile_w = math.ceil(w / tx)
    pad_h, pad_w = tile_h * ty - h, tile_w * tx - w
    padded = np.pad(gray, ((0, pad_h), (0, pad_w)), mode="edge")

    # mapa de equalização (CDF clampado) por tile
    maps = np.zeros((ty, tx, 256), dtype=np.float32)
    clip = max(clip_limit * (tile_h * tile_w) / 256.0, 1.0)
    for j in range(ty):
        for i in range(tx):
            tile = padded[j * tile_h:(j + 1) * tile_h, i * tile_w:(i + 1) * tile_w]
            hist, _ = np.histogram(tile, bins=256, range=(0, 256))
            excess = np.clip(hist - clip, 0, None).sum()
            hist = np.minimum(hist, clip) + excess / 256.0
            cdf = np.cumsum(hist)
            cdf = (cdf - cdf.min()) / max(cdf.max() - cdf.min(), 1e-6) * 255.0
            maps[j, i] = cdf

    # interpolação bilinear entre os 4 tiles mais próximos de cada pixel
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    gy = yy / tile_h - 0.5
    gx = xx / tile_w - 0.5
    j0 = np.clip(np.floor(gy).astype(int), 0, ty - 1)
    i0 = np.clip(np.floor(gx).astype(int), 0, tx - 1)
    j1 = np.clip(j0 + 1, 0, ty - 1)
    i1 = np.clip(i0 + 1, 0, tx - 1)
    fy = np.clip(gy - j0, 0, 1)
    fx = np.clip(gx - i0, 0, 1)

    v = gray.astype(int)
    top = maps[j0, i0, v] * (1 - fx) + maps[j0, i1, v] * fx
    bot = maps[j1, i0, v] * (1 - fx) + maps[j1, i1, v] * fx
    out = top * (1 - fy) + bot * fy
    return np.clip(out, 0, 255).astype(np.uint8)


def floyd_steinberg(gray01: np.ndarray, levels: int) -> np.ndarray:
    """Dithering por difusão de erro, quantizado para `levels` níveis.

    Sem isso, gradientes suaves (pele, fundo desfocado) viram faixas — com
    poucos níveis de caractere disponíveis o olho enxerga "degraus". O erro
    de arredondamento espalhado pros vizinhos some essas faixas.
    """
    buf = gray01.astype(np.float64).copy()
    h, w = buf.shape
    step = 1.0 / (levels - 1)
    idx = np.zeros((h, w), dtype=np.int32)
    for y in range(h):
        row_dir = range(w) if y % 2 == 0 else range(w - 1, -1, -1)
        for x in row_dir:
            old = buf[y, x]
            level = round(old / step)
            level = min(max(level, 0), levels - 1)
            idx[y, x] = level
            err = old - level * step
            dx = 1 if y % 2 == 0 else -1
            if 0 <= x + dx < w:
                buf[y, x + dx] += err * 7 / 16
            if y + 1 < h:
                if 0 <= x - dx < w:
                    buf[y + 1, x - dx] += err * 3 / 16
                buf[y + 1, x] += err * 5 / 16
                if 0 <= x + dx < w:
                    buf[y + 1, x + dx] += err * 1 / 16
    return idx


def measure_cell(font: ImageFont.FreeTypeFont) -> tuple[float, float]:
    width = font.getlength("0")
    ascent, descent = font.getmetrics()
    return width, ascent + descent


def font_at_size(font_path: str, pt_size: float, dpi: int) -> ImageFont.FreeTypeFont:
    px_size = max(1, round(pt_size / 72.0 * dpi))
    return ImageFont.truetype(font_path, px_size)


def solve_font_size_for_width(font_path: str, dpi: int, target_cell_w_px: float) -> float:
    """Acha o tamanho em pt cuja largura de célula bate com o alvo (busca binária)."""
    lo, hi = 0.5, 72.0
    for _ in range(40):
        mid = (lo + hi) / 2
        w, _ = measure_cell(font_at_size(font_path, mid, dpi))
        if w < target_cell_w_px:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def fit_grid(printable_w_px: int, printable_h_px: int, cell_w_px: float, cell_h_px: float,
             image_w: int, image_h: int) -> tuple[int, int]:
    max_cols = max(1, int(printable_w_px / cell_w_px))
    max_rows = max(1, int(printable_h_px / cell_h_px))
    # proporção linhas/colunas necessária pra não distorcer a imagem original
    target_ratio = (image_h / image_w) * (cell_w_px / cell_h_px)
    rows_if_full_cols = max_cols * target_ratio
    if rows_if_full_cols <= max_rows:
        return max_cols, max(1, round(rows_if_full_cols))
    cols_if_full_rows = max_rows / target_ratio
    return max(1, round(cols_if_full_rows)), max_rows


def preprocess(img: Image.Image, cols: int, rows: int, do_clahe: bool, do_sharpen: bool,
               clahe_clip: float, clahe_tiles: int, gamma: float) -> np.ndarray:
    arr = np.asarray(img, dtype=np.uint8)
    if do_clahe:
        arr = clahe(arr, tiles=(clahe_tiles, clahe_tiles), clip_limit=clahe_clip)
    img = Image.fromarray(arr)

    if do_sharpen:
        img = img.filter(ImageFilter.UnsharpMask(radius=2, percent=120, threshold=2))

    # downsample de alta qualidade pro grid final (o próprio resample já
    # funciona como anti-aliasing da imagem em alta resolução)
    img = img.resize((cols, rows), Image.LANCZOS)
    img = ImageOps.autocontrast(img, cutoff=1)

    arr = np.asarray(img, dtype=np.float64) / 255.0
    if gamma != 1.0:
        arr = np.clip(arr, 0, 1) ** (1.0 / gamma)
    return arr


def render(idx: np.ndarray, ramp: str, font_path: str, pt_size: float, dpi: int,
           page_w_px: int, page_h_px: int, margin_px: int, invert: bool) -> Image.Image:
    rows, cols = idx.shape
    font = font_at_size(font_path, pt_size, dpi)
    cell_w, cell_h = measure_cell(font)
    cell_w, cell_h = round(cell_w), round(cell_h)

    bg, fg = (255, 0) if not invert else (0, 255)
    page = Image.new("L", (page_w_px, page_h_px), bg)
    draw = ImageDraw.Draw(page)

    grid_w, grid_h = cols * cell_w, rows * cell_h
    off_x = margin_px + max(0, (page_w_px - 2 * margin_px - grid_w) // 2)
    off_y = margin_px + max(0, (page_h_px - 2 * margin_px - grid_h) // 2)

    n = len(ramp)
    for y in range(rows):
        py = off_y + y * cell_h
        line = "".join(ramp[min(n - 1, int(v))] for v in idx[y])
        draw.text((off_x, py), line, font=font, fill=fg)

    # preto/branco puro (sem tom de cinza de antialiasing): bem menor e usa
    # compressão G4 no PDF em vez de JPEG — uma impressora laser de entrada
    # com buffer pequeno engasga (reseta a USB) com página inteira em JPEG RGB
    return page.convert("1", dither=Image.NONE)


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("input_path", help="caminho da foto")
    p.add_argument("--out", help="caminho de saída (sem extensão gera .png e .pdf)")
    p.add_argument("--columns", type=int, help="colunas de caracteres (senão, usa o máximo que couber na página)")
    p.add_argument("--font", help="caminho de uma fonte monoespaçada .ttf")
    p.add_argument("--font-size", type=float, help="tamanho em pt (ignora --columns se os dois forem passados)")
    p.add_argument("--ramp", choices=list(RAMPS.keys()), default=None, help="rampa de caracteres")
    p.add_argument("--ramp-chars", help="rampa customizada, do mais claro ao mais escuro")
    p.add_argument("--page", choices=list(PAGE_MM.keys()), default=None)
    p.add_argument("--margin-mm", type=float, default=None)
    p.add_argument("--dpi", type=int, default=None)
    p.add_argument("--gamma", type=float, default=None, help="> 1 clareia, < 1 escurece")
    p.add_argument("--clahe-clip", type=float, default=None)
    p.add_argument("--clahe-tiles", type=int, default=None)
    p.add_argument("--no-clahe", action="store_true")
    p.add_argument("--no-sharpen", action="store_true")
    p.add_argument("--no-dither", action="store_true")
    p.add_argument("--invert", action="store_true", help="fundo preto, texto branco (tela em vez de impressão)")
    p.add_argument("--no-pdf", action="store_true")
    p.add_argument("--no-save-config", action="store_true")
    p.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    return p


def main() -> None:
    args = build_arg_parser().parse_args()
    cfg = load_config(args.config)

    def pick(name, default):
        cli = getattr(args, name)
        if cli is not None and cli is not False:
            return cli
        return cfg.get(name, default)

    font_path = pick("font", None) or find_default_font()
    page = pick("page", "A4")
    margin_mm = pick("margin_mm", 5.0)  # mesma margem conservadora do sequencer-score
    dpi = pick("dpi", 300)
    gamma = pick("gamma", 1.1)
    clahe_clip = pick("clahe_clip", 2.0)
    clahe_tiles = pick("clahe_tiles", 8)
    ramp_name = pick("ramp", "fine")
    ramp = args.ramp_chars or cfg.get("ramp_chars") or RAMPS[ramp_name]
    do_clahe = not args.no_clahe
    do_sharpen = not args.no_sharpen
    do_dither = not args.no_dither
    invert = args.invert or cfg.get("invert", False)

    in_path = Path(args.input_path)
    img = Image.open(in_path)
    img = ImageOps.exif_transpose(img)
    if img.mode != "L":
        img = img.convert("RGB").convert("L")
    image_w, image_h = img.size

    page_w_mm, page_h_mm = PAGE_MM[page]
    if image_w > image_h:  # landscape segue a orientação da foto
        page_w_mm, page_h_mm = page_h_mm, page_w_mm
    page_w_px, page_h_px = mm_to_px(page_w_mm, dpi), mm_to_px(page_h_mm, dpi)
    margin_px = mm_to_px(margin_mm, dpi)
    printable_w_px = page_w_px - 2 * margin_px
    printable_h_px = page_h_px - 2 * margin_px

    if args.font_size:
        pt_size = args.font_size
        cell_w, cell_h = measure_cell(font_at_size(font_path, pt_size, dpi))
        cols, rows = fit_grid(printable_w_px, printable_h_px, cell_w, cell_h, image_w, image_h)
    elif args.columns:
        cols = args.columns
        target_cell_w = printable_w_px / cols
        pt_size = solve_font_size_for_width(font_path, dpi, target_cell_w)
        cell_w, cell_h = measure_cell(font_at_size(font_path, pt_size, dpi))
        target_ratio = (image_h / image_w) * (cell_w / cell_h)
        rows = max(1, round(cols * target_ratio))
    else:
        # autofit: maior grid que cabe na página sem distorcer, com fonte legível num laser caseiro
        pt_size = cfg.get("font_size", 3.2)
        cell_w, cell_h = measure_cell(font_at_size(font_path, pt_size, dpi))
        cols, rows = fit_grid(printable_w_px, printable_h_px, cell_w, cell_h, image_w, image_h)

    print(f"Grade: {cols}x{rows} caracteres, fonte {pt_size:.2f}pt, página {page} {'paisagem' if image_w>image_h else 'retrato'} a {dpi} dpi")

    gray01 = preprocess(img, cols, rows, do_clahe, do_sharpen, clahe_clip, clahe_tiles, gamma)
    ink = 1.0 - gray01  # 0 = claro/pouca tinta (espaço), 1 = escuro/muita tinta (@)
    levels = len(ramp)
    idx = floyd_steinberg(ink, levels) if do_dither else np.clip(np.round(ink * (levels - 1)), 0, levels - 1).astype(int)

    out_img = render(idx, ramp, font_path, pt_size, dpi, page_w_px, page_h_px, margin_px, invert)

    out = Path(args.out) if args.out else in_path.with_name(in_path.stem + "-ascii")
    out = out.with_suffix("")
    png_path = out.with_suffix(".png")
    out_img.save(png_path, dpi=(dpi, dpi))
    print(f"PNG: {png_path}")
    if not args.no_pdf:
        pdf_path = out.with_suffix(".pdf")
        out_img.save(pdf_path, "PDF", resolution=dpi)
        print(f"PDF (pronto pra imprimir em tamanho real): {pdf_path}")

    if not args.no_save_config:
        cfg.update({
            "font": font_path,
            "page": page,
            "margin_mm": margin_mm,
            "dpi": dpi,
            "gamma": gamma,
            "clahe_clip": clahe_clip,
            "clahe_tiles": clahe_tiles,
            "ramp": ramp_name,
            "ramp_chars": ramp if args.ramp_chars else None,
            "invert": invert,
            "font_size": pt_size,
        })
        cfg = {k: v for k, v in cfg.items() if v is not None}
        save_config(args.config, cfg)


if __name__ == "__main__":
    main()
