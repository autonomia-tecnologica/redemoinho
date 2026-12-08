#!/usr/bin/env python3
"""Raster e PNG (stdlib) dos geradores de ícone: o único ponto que chama o rsvg-convert.

Responsabilidade única: transformar SVG em PNG e ler/escrever os bytes do PNG. Não valida
grade, não decide ícone e não escreve arquivo do repo.
"""
from __future__ import annotations

import base64
import pathlib
import re
import shutil
import struct
import subprocess
import tempfile
import zlib


def require_rsvg() -> None:
    if shutil.which("rsvg-convert") is None:
        raise SystemExit("rsvg-convert não encontrado (pacote librsvg)")


def foreground_svg(text: str) -> str:
    """O SVG sem o rect de fundo (fundo transparente), para medir o alfa do desenho."""
    return re.sub(r"<rect\b[^>]*/>", "", text, count=1)


def rasterize(svg_text: str, width: int) -> bytes:
    """PNG do SVG com a largura pedida (altura proporcional)."""
    require_rsvg()
    with tempfile.TemporaryDirectory() as tmp:
        src = pathlib.Path(tmp, "in.svg")
        src.write_text(svg_text, encoding="utf-8")
        proc = subprocess.run(
            ["rsvg-convert", "-w", str(width), str(src)], capture_output=True, check=False
        )
    if proc.returncode != 0:
        raise RuntimeError(f"rsvg-convert falhou: {proc.stderr.decode(errors='replace')}")
    return proc.stdout


def png_size(data: bytes) -> tuple[int, int]:
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("não é PNG")
    return struct.unpack(">II", data[16:24])


def png_decode(data: bytes) -> tuple[int, int, int, list[bytearray]]:
    """Lê PNG 8 bits sem interlace (0, 2, 4 ou 6 canais) e devolve linhas já desfiltradas."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("não é PNG")
    pos = 8
    header = None
    payload = bytearray()
    while pos < len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        kind = data[pos + 4 : pos + 8]
        chunk = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"IDAT":
            payload += chunk
        elif kind == b"IEND":
            break
    if header is None:
        raise ValueError("PNG sem IHDR")
    width, height, depth, color, compression, filter_method, interlace = header
    if depth != 8 or compression != 0 or filter_method != 0 or interlace != 0:
        raise ValueError("PNG fora do formato esperado (8 bits, sem interlace)")
    channels = {0: 1, 2: 3, 4: 2, 6: 4}.get(color)
    if channels is None:
        raise ValueError(f"PNG com tipo de cor {color} não suportado")

    raw = zlib.decompress(bytes(payload))
    stride = width * channels
    rows: list[bytearray] = []
    previous = bytearray(stride)
    offset = 0
    for _ in range(height):
        if offset + 1 + stride > len(raw):
            raise ValueError("PNG truncado")
        filter_type = raw[offset]
        line = bytearray(raw[offset + 1 : offset + 1 + stride])
        offset += 1 + stride
        if filter_type == 1:
            for x in range(channels, stride):
                line[x] = (line[x] + line[x - channels]) & 0xFF
        elif filter_type == 2:
            for x in range(stride):
                line[x] = (line[x] + previous[x]) & 0xFF
        elif filter_type == 3:
            for x in range(stride):
                left = line[x - channels] if x >= channels else 0
                line[x] = (line[x] + ((left + previous[x]) >> 1)) & 0xFF
        elif filter_type == 4:
            for x in range(stride):
                left = line[x - channels] if x >= channels else 0
                upper = previous[x]
                upper_left = previous[x - channels] if x >= channels else 0
                estimate = left + upper - upper_left
                pa = abs(estimate - left)
                pb = abs(estimate - upper)
                pc = abs(estimate - upper_left)
                predictor = left if (pa <= pb and pa <= pc) else (upper if pb <= pc else upper_left)
                line[x] = (line[x] + predictor) & 0xFF
        elif filter_type != 0:
            raise ValueError(f"filtro PNG {filter_type} não suportado")
        rows.append(line)
        previous = line
    return width, height, channels, rows


def png_encode(width: int, height: int, rgba: bytes) -> bytes:
    stride = width * 4
    raw = b"".join(b"\x00" + rgba[y * stride : (y + 1) * stride] for y in range(height))

    def chunk(kind: bytes, payload: bytes) -> bytes:
        return (
            struct.pack(">I", len(payload))
            + kind
            + payload
            + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def png_rgba(data: bytes) -> tuple[int, int, bytearray]:
    width, height, channels, rows = png_decode(data)
    rgba = bytearray(width * height * 4)
    for y, row in enumerate(rows):
        for x in range(width):
            source = row[x * channels : (x + 1) * channels]
            if channels == 4:
                alpha = source[3]
            elif channels == 2:
                alpha = source[1]
            else:
                alpha = 255
            target = (y * width + x) * 4
            if channels >= 3:
                rgba[target : target + 3] = source[:3]
            else:
                gray = source[0]
                rgba[target : target + 3] = bytes((gray, gray, gray))
            rgba[target + 3] = alpha
    return width, height, rgba


def png_nearest_up(data: bytes, factor: int) -> bytes:
    """Amplia com vizinho mais próximo (para inspecionar a miniatura de 16 px)."""
    width, height, rgba = png_rgba(data)
    new_width = width * factor
    new_height = height * factor
    out = bytearray(new_width * new_height * 4)
    for y in range(new_height):
        source_y = y // factor
        for x in range(new_width):
            source_x = x // factor
            source = (source_y * width + source_x) * 4
            target = (y * new_width + x) * 4
            out[target : target + 4] = rgba[source : source + 4]
    return png_encode(new_width, new_height, bytes(out))


def data_uri(png: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")
