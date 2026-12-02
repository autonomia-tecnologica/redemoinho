#!/usr/bin/env python3
"""Converte um SVG da grade 108 no VectorDrawable Android do ícone adaptativo.

Responsabilidade única: transformar o SVG já validado em `<vector>`/`<path>` (as camadas
`foreground`/`monochrome` e a placa). Não escolhe ícones, não lê o pacote e não escreve arquivo:
isso fica em `brand/android/make_android_iconpack.py`.
"""
from __future__ import annotations

import pathlib
import re
import sys
import xml.etree.ElementTree as ET

BRAND = pathlib.Path(__file__).resolve().parent.parent
if str(BRAND) not in sys.path:
    sys.path.insert(0, str(BRAND))

from desktop import make_icon_theme as mi  # noqa: E402

HEADER = "Gerado por brand/android/make_android_iconpack.py; não editar à mão."
ANDROID_NS = "http://schemas.android.com/apk/res/android"
VIEWPORT = 108.0
VISIBLE = 72.0  # janela visível do ícone adaptativo (o portal mostra o tile de 108 inteiro)
PIVOT = VIEWPORT / 2
OPTICAL_SCALE = VISIBLE / VIEWPORT  # mesmo tamanho óptico da tela de apps

PRESENTATION = {
    "fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin",
    "fill-rule", "opacity", "fill-opacity", "stroke-opacity",
}
TRANSFORM = re.compile(
    r"^rotate\(\s*(-?[0-9.]+)(?:\s+(-?[0-9.]+)\s+(-?[0-9.]+))?\s*\)$"
)


def fmt(value: float) -> str:
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def esc(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _presentation(element: ET.Element) -> dict[str, str]:
    return {key: value for key, value in element.attrib.items() if key in PRESENTATION}


def _effective(parent: dict[str, str], element: ET.Element) -> dict[str, str]:
    merged = dict(parent)
    merged.update(_presentation(element))
    return merged


def _is_plate(color: str | None, plate: str) -> bool:
    return bool(color) and color.lower() == plate.lower()


def _drop_for_monochrome(attrs: dict[str, str], plate: str) -> bool:
    """Some com o detalhe em navy que, no colorido, era vazado na placa.

    No monocromático não existe "cor da placa" para abrir o vazado: manter o detalhe
    navy o pintaria igual ao resto e fecharia a silhueta. O detalhe é negativo, então
    some.
    """
    fill = attrs.get("fill")
    stroke = attrs.get("stroke")
    fill_plate = _is_plate(fill, plate)
    stroke_plate = _is_plate(stroke, plate)
    if fill_plate and (stroke is None or stroke == "none" or stroke_plate):
        return True
    if stroke_plate and (fill is None or fill == "none" or fill_plate):
        return True
    return False


def _rect_path(element: ET.Element) -> str:
    x = float(element.get("x", 0))
    y = float(element.get("y", 0))
    width = float(element.get("width", 0))
    height = float(element.get("height", 0))
    rx = float(element.get("rx", 0))
    ry = float(element.get("ry", rx))
    if width <= 0 or height <= 0:
        raise ValueError("rect sem área")
    if rx <= 0 and ry <= 0:
        return f"M{fmt(x)},{fmt(y)} H{fmt(x + width)} V{fmt(y + height)} H{fmt(x)} Z"
    rx = min(rx or ry, width / 2)
    ry = min(ry or rx, height / 2)
    return (
        f"M{fmt(x + rx)},{fmt(y)} H{fmt(x + width - rx)} "
        f"A{fmt(rx)},{fmt(ry)} 0 0 1 {fmt(x + width)},{fmt(y + ry)} "
        f"V{fmt(y + height - ry)} "
        f"A{fmt(rx)},{fmt(ry)} 0 0 1 {fmt(x + width - rx)},{fmt(y + height)} "
        f"H{fmt(x + rx)} "
        f"A{fmt(rx)},{fmt(ry)} 0 0 1 {fmt(x)},{fmt(y + height - ry)} "
        f"V{fmt(y + ry)} A{fmt(rx)},{fmt(ry)} 0 0 1 {fmt(x + rx)},{fmt(y)} Z"
    )


def _circle_path(element: ET.Element) -> str:
    cx = float(element.get("cx", 0))
    cy = float(element.get("cy", 0))
    radius = float(element.get("r", 0))
    if radius <= 0:
        raise ValueError("circle sem raio")
    return (
        f"M{fmt(cx - radius)},{fmt(cy)} "
        f"a{fmt(radius)},{fmt(radius)} 0 1,0 {fmt(2 * radius)},0 "
        f"a{fmt(radius)},{fmt(radius)} 0 1,0 {fmt(-2 * radius)},0 Z"
    )


def _path_attrs(attrs: dict[str, str], monochrome: bool,
                fill: str | None, stroke: str | None) -> list[str]:
    out: list[str] = []
    if fill is not None and fill != "none":
        color = "#ffffff" if monochrome else fill
        out.append(f'android:fillColor="{color}"')
    if stroke is not None and stroke != "none":
        color = "#ffffff" if monochrome else stroke
        out.append(f'android:strokeColor="{color}"')
        width = attrs.get("stroke-width", "1")
        out.append(f'android:strokeWidth="{width}"')
        if attrs.get("stroke-linecap"):
            out.append(f'android:strokeLineCap="{attrs["stroke-linecap"]}"')
        if attrs.get("stroke-linejoin"):
            out.append(f'android:strokeLineJoin="{attrs["stroke-linejoin"]}"')
    if fill not in (None, "none") and attrs.get("fill-rule") == "evenodd":
        out.append('android:fillType="evenOdd"')
    if attrs.get("fill-opacity"):
        out.append(f'android:fillAlpha="{attrs["fill-opacity"]}"')
    if attrs.get("stroke-opacity"):
        out.append(f'android:strokeAlpha="{attrs["stroke-opacity"]}"')
    if attrs.get("opacity"):
        out.append(f'android:fillAlpha="{attrs["opacity"]}"')
    return out


def _emit(element: ET.Element, inherited: dict[str, str], plate: str, monochrome: bool,
          depth: int) -> list[str]:
    tag = _local(element.tag)
    if tag in ("title", "desc", "metadata"):
        return []
    attrs = _effective(inherited, element)
    if tag == "g":
        children: list[str] = []
        for child in element:
            children.extend(_emit(child, attrs, plate, monochrome, depth + 1))
        transform = element.get("transform")
        if transform:
            match = TRANSFORM.match(transform.strip())
            if not match:
                raise ValueError(f"transform não suportado: {transform!r}")
            angle, pivot_x, pivot_y = match.groups()
            group = [f'{"  " * depth}<group',
                     f'{"  " * (depth + 1)}android:rotation="{angle}"']
            if pivot_x is not None:
                group.append(f'{"  " * (depth + 1)}android:pivotX="{pivot_x}"')
                group.append(f'{"  " * (depth + 1)}android:pivotY="{pivot_y}"')
            group[-1] += ">"
            group.extend(children)
            group.append(f'{"  " * depth}</group>')
            return group
        return children

    if tag == "rect":
        fill = attrs.get("fill")
        width = float(element.get("width", 0))
        height = float(element.get("height", 0))
        if width >= VIEWPORT and height >= VIEWPORT and _is_plate(fill, plate):
            return []
        path_data = _rect_path(element)
    elif tag == "circle":
        path_data = _circle_path(element)
    elif tag == "path":
        path_data = element.get("d")
        if not path_data:
            raise ValueError("path sem d")
    elif tag == "svg":
        children: list[str] = []
        for child in element:
            children.extend(_emit(child, attrs, plate, monochrome, depth))
        return children
    else:
        raise ValueError(f"elemento SVG não suportado: {tag}")

    fill = attrs.get("fill")
    stroke = attrs.get("stroke")
    if monochrome and _drop_for_monochrome(attrs, plate):
        return []
    if monochrome:
        fill = "#ffffff" if fill not in (None, "none") else fill
        stroke = "#ffffff" if stroke not in (None, "none") else stroke

    path_attrs = _path_attrs(attrs, monochrome, fill, stroke)
    transform = element.get("transform")
    if transform:
        match = TRANSFORM.match(transform.strip())
        if not match:
            raise ValueError(f"transform não suportado: {transform!r}")
        angle, pivot_x, pivot_y = match.groups()
        lines = [f'{"  " * depth}<group',
                 f'{"  " * (depth + 1)}android:rotation="{angle}"']
        if pivot_x is not None:
            lines.append(f'{"  " * (depth + 1)}android:pivotX="{pivot_x}"')
            lines.append(f'{"  " * (depth + 1)}android:pivotY="{pivot_y}"')
        lines[-1] += ">"
        lines.append(f'{"  " * (depth + 1)}<path')
        for attr in path_attrs:
            lines.append(f'{"  " * (depth + 2)}{attr}')
        lines.append(f'{"  " * (depth + 2)}android:pathData="{esc(path_data)}"/>')
        lines.append(f'{"  " * depth}</group>')
        return lines

    lines = [f'{"  " * depth}<path']
    for attr in path_attrs:
        lines.append(f'{"  " * (depth + 1)}{attr}')
    lines.append(f'{"  " * (depth + 1)}android:pathData="{esc(path_data)}"/>')
    return lines


def svg_to_vector(text: str, label: str, plate: str, monochrome: bool,
                  name: str = "<svg>", scale: float = 1.0) -> str:
    mi.check_vector(text, name)
    vx, vy, vw, vh = mi.viewbox_of(text)
    if (vx, vy, vw, vh) != (0.0, 0.0, VIEWPORT, VIEWPORT):
        raise ValueError(f"{name}: fora da grade 108 ({vx} {vy} {vw} {vh})")
    body = mi.inner_of(text)
    root = ET.fromstring(
        f'<svg xmlns="http://www.w3.org/2000/svg">{body}</svg>'
    )
    scaled = scale != 1.0
    depth = 2 if scaled else 1
    drawing: list[str] = []
    for child in root:
        drawing.extend(_emit(child, {}, plate, monochrome, depth))
    lines = [
        f'<!-- {HEADER} -->',
        '<vector xmlns:android="http://schemas.android.com/apk/res/android"',
        f'    android:width="{fmt(VIEWPORT)}dp"',
        f'    android:height="{fmt(VIEWPORT)}dp"',
        f'    android:viewportWidth="{fmt(VIEWPORT)}"',
        f'    android:viewportHeight="{fmt(VIEWPORT)}">',
    ]
    if scaled:
        # Mesmo tamanho óptico da tela de apps: a janela visível é 72 de 108.
        lines += [
            "  <group",
            f'    android:scaleX="{fmt(scale)}"',
            f'    android:scaleY="{fmt(scale)}"',
            f'    android:pivotX="{fmt(PIVOT)}"',
            f'    android:pivotY="{fmt(PIVOT)}">',
        ]
        lines.extend(drawing)
        lines.append("  </group>")
    else:
        lines.extend(drawing)
    lines.append("</vector>")
    lines.append("")
    return "\n".join(lines)


def plate_vector(plate: str) -> str:
    return "\n".join([
        f"<!-- {HEADER} -->",
        '<vector xmlns:android="http://schemas.android.com/apk/res/android"',
        '    android:width="108dp"',
        '    android:height="108dp"',
        '    android:viewportWidth="108"',
        '    android:viewportHeight="108">',
        f'  <path android:fillColor="{plate}"',
        '      android:pathData="M0,0h108v108h-108z"/>',
        "</vector>",
        "",
    ])
