#!/usr/bin/env python3
"""Gera o pacote de ícones Android (Kvaesitso) da identidade Redemoinho.

O pacote é o formato ADW que o Kvaesitso lê: `appfilter.xml` (ComponentInfo → drawable),
`drawable.xml` (índice para a escolha manual), `iconpack.xml` (lista `icon_pack`) e os
drawables. Cada ícone vira um adaptativo com fundo navy, frente colorida e camada
`monochrome`, que é o que o modo temático do launcher pinta.

A fonte continua sendo `brand/apps/`, `brand/services/`, `brand/redemoinho.svg` e o SVG
transcrito da Lauda em `brand/android/iconpack/sources/`. Nada de raster como fonte, nada de
redesenhar logo de terceiro e nada de root: o APK é um pacote separado, sem Shizuku e sem
escrita em `/system`.

Uso:
    python3 brand/make_android_iconpack.py
    python3 brand/make_android_iconpack.py --check
    python3 brand/make_android_iconpack.py --apk --sdk "$ANDROID_SDK_ROOT"
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import make_icon_theme as mi  # noqa: E402

PACKAGE = HERE / "android" / "iconpack"
TOKENS = HERE / "tokens.json"
DEFAULT_APK = HERE / "dist" / "android" / "redemoinho-iconpack.apk"

HEADER = "Gerado por brand/make_android_iconpack.py; não editar à mão."
ANDROID_NS = "http://schemas.android.com/apk/res/android"
ADAPTIVE = "adaptive-icon"
VIEWPORT = 108.0
MIN_SDK = 26
TARGET_SDK = 35
VERSION_CODE = 1
VERSION_NAME = "1.0"
PACKAGE_ID = "stream.redemoinho.iconpack"

# Os três apps da suíte: o mesmo ComponentInfo que o MAIN/LAUNCHER declara no APK.
SUITE = (
    {
        "drawable": "alertas",
        "label": "Alertas",
        "component": "ComponentInfo{stream.redemoinho.alerts/stream.redemoinho.alerts.MainActivity}",
        "path": "apps/alertas.svg",
    },
    {
        "drawable": "apps",
        "label": "Apps",
        "component": "ComponentInfo{stream.redemoinho.apps/apps.launcher.MainActivity}",
        "path": "redemoinho.svg",
    },
    {
        "drawable": "lauda",
        "label": "Lauda",
        "component": (
            "ComponentInfo{stream.redemoinho.lauda/"
            "stream.redemoinho.lauda.ui.MainActivity}"
        ),
        "path": "android/iconpack/sources/lauda.svg",
    },
)

PRESENTATION = {
    "fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin",
    "fill-rule", "opacity", "fill-opacity", "stroke-opacity",
}
TRANSFORM = re.compile(
    r"^rotate\(\s*(-?[0-9.]+)(?:\s+(-?[0-9.]+)\s+(-?[0-9.]+))?\s*\)$"
)


# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #

def load_tokens(path: pathlib.Path = TOKENS) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def fmt(value: float) -> str:
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def esc(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def source_path(rel: str) -> pathlib.Path:
    path = (HERE / rel).resolve()
    if not path.is_relative_to(HERE) or not path.is_file():
        raise ValueError(f"fonte fora de brand/: {rel}")
    return path


def drawable_name(stem: str) -> str:
    """Nome de recurso Android: minúsculo, com `_` no lugar do que não for [a-z0-9_]."""
    return re.sub(r"[^a-z0-9_]", "_", stem.lower())


def services() -> list[dict]:
    return [
        {
            "drawable": drawable_name(path.stem),
            "label": path.stem.replace("-", " ").title(),
            "path": f"services/{path.name}",
        }
        for path in sorted((HERE / "services").glob("*.svg"))
    ]


def entries() -> list[dict]:
    found = list(SUITE) + services()
    names = [entry["drawable"] for entry in found]
    if len(names) != len(set(names)):
        raise ValueError("drawable repetido no pacote")
    return sorted(found, key=lambda item: item["drawable"])


# --------------------------------------------------------------------------- #
# SVG → VectorDrawable
# --------------------------------------------------------------------------- #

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
                  name: str = "<svg>") -> str:
    mi.check_vector(text, name)
    vx, vy, vw, vh = mi.viewbox_of(text)
    if (vx, vy, vw, vh) != (0.0, 0.0, VIEWPORT, VIEWPORT):
        raise ValueError(f"{name}: fora da grade 108 ({vx} {vy} {vw} {vh})")
    body = mi.inner_of(text)
    root = ET.fromstring(
        f'<svg xmlns="http://www.w3.org/2000/svg">{body}</svg>'
    )
    lines = [
        f'<!-- {HEADER} -->',
        '<vector xmlns:android="http://schemas.android.com/apk/res/android"',
        f'    android:width="{fmt(VIEWPORT)}dp"',
        f'    android:height="{fmt(VIEWPORT)}dp"',
        f'    android:viewportWidth="{fmt(VIEWPORT)}"',
        f'    android:viewportHeight="{fmt(VIEWPORT)}">',
    ]
    for child in root:
        lines.extend(_emit(child, {}, plate, monochrome, 1))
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


def adaptive_icon(name: str) -> str:
    return "\n".join([
        f"<!-- {HEADER} -->",
        '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">',
        '  <background android:drawable="@drawable/plate"/>',
        f'  <foreground android:drawable="@drawable/{name}_foreground"/>',
        f'  <monochrome android:drawable="@drawable/{name}_monochrome"/>',
        "</adaptive-icon>",
        "",
    ])


# --------------------------------------------------------------------------- #
# XML do pacote
# --------------------------------------------------------------------------- #

def appfilter_xml() -> str:
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        f"<!-- {HEADER} -->",
        "<resources>",
    ]
    for entry in sorted(SUITE, key=lambda item: item["component"]):
        lines.append(
            f'    <item component="{entry["component"]}" drawable="{entry["drawable"]}"/>'
        )
    lines += ["</resources>", ""]
    return "\n".join(lines)


def drawable_xml(names: list[str]) -> str:
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        f"<!-- {HEADER} -->",
        "<resources>",
    ]
    for name in names:
        lines.append(f'    <item drawable="{name}"/>')
    lines += ["</resources>", ""]
    return "\n".join(lines)


def iconpack_xml(names: list[str]) -> str:
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        f"<!-- {HEADER} -->",
        "<resources>",
        '    <string name="iconpack_name">Redemoinho</string>',
        '    <string name="iconpack_description">Suíte Redemoinho e serviços da casa.</string>',
        '    <string name="iconpack_author">Redemoinho</string>',
        '    <string-array name="icon_pack" translatable="false">',
    ]
    for name in names:
        lines.append(f"        <item>{name}</item>")
    lines += ["    </string-array>", "</resources>", ""]
    return "\n".join(lines)


def android_manifest() -> str:
    return "\n".join([
        '<?xml version="1.0" encoding="utf-8"?>',
        f"<!-- {HEADER} -->",
        '<manifest xmlns:android="http://schemas.android.com/apk/res/android"',
        f'    package="{PACKAGE_ID}">',
        '    <application android:label="Redemoinho" android:icon="@drawable/apps"',
        '        android:hasCode="false">',
        '        <activity android:name="android.app.Activity" android:exported="true"',
        '            android:theme="@android:style/Theme.DeviceDefault.NoActionBar">',
        '            <intent-filter>',
        '                <action android:name="org.adw.ActivityStarter.THEMES"/>',
        '                <category android:name="android.intent.category.DEFAULT"/>',
        "            </intent-filter>",
        '            <intent-filter>',
        '                <action android:name="com.novalauncher.THEME"/>',
        '                <category android:name="android.intent.category.DEFAULT"/>',
        "            </intent-filter>",
        '            <intent-filter>',
        '                <action android:name="app.lawnchair.icons.THEMED_ICON"/>',
        '                <category android:name="android.intent.category.DEFAULT"/>',
        "            </intent-filter>",
        "        </activity>",
        "    </application>",
        "</manifest>",
        "",
    ])


# --------------------------------------------------------------------------- #
# Pacote
# --------------------------------------------------------------------------- #

def build_files(plate: str | None = None) -> dict[str, str]:
    tokens = load_tokens()
    plate = plate or tokens["palette"]["navy"]
    files: dict[str, str] = {
        "AndroidManifest.xml": android_manifest(),
        "appfilter.xml": appfilter_xml(),
        "drawable.xml": drawable_xml([entry["drawable"] for entry in entries()]),
        "iconpack.xml": iconpack_xml([entry["drawable"] for entry in entries()]),
        "drawables/plate.xml": plate_vector(plate),
    }
    for entry in entries():
        path = source_path(entry["path"])
        text = path.read_text(encoding="utf-8")
        mi.validate_own(text, str(path), int(VIEWPORT))
        name = entry["drawable"]
        files[f"drawables/{name}.xml"] = adaptive_icon(name)
        files[f"drawables/{name}_foreground.xml"] = svg_to_vector(
            text, entry["label"], plate, False, str(path)
        )
        files[f"drawables/{name}_monochrome.xml"] = svg_to_vector(
            text, entry["label"], plate, True, str(path)
        )
    return files


def compares(expected: dict[str, str], out: pathlib.Path) -> list[str]:
    if not out.is_dir():
        return [f"falta o pacote em {out}"]
    problems: list[str] = []
    for rel, text in expected.items():
        target = out / rel
        if not target.is_file():
            problems.append(f"falta {rel}")
        elif target.read_text(encoding="utf-8") != text:
            problems.append(f"diferente: {rel}")
    for path in sorted(out.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(out).as_posix()
        if rel.startswith("sources/"):
            continue
        if rel not in expected:
            problems.append(f"sobra: {rel}")
    return problems


def write_files(expected: dict[str, str], out: pathlib.Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for path in sorted(out.rglob("*"), reverse=True):
        if path.is_file():
            rel = path.relative_to(out).as_posix()
            if rel.startswith("sources/") or rel in expected:
                continue
            path.unlink()
    for rel, text in expected.items():
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


# --------------------------------------------------------------------------- #
# APK (aapt2 + zipalign + apksigner, sem Gradle)
# --------------------------------------------------------------------------- #

def _tools(sdk: pathlib.Path, build_tools: str, platform: str) -> tuple[pathlib.Path, pathlib.Path]:
    tools = sdk / "build-tools" / build_tools
    android_jar = sdk / "platforms" / platform / "android.jar"
    for needed in (tools / "aapt2", tools / "zipalign", android_jar):
        if not needed.exists():
            raise ValueError(f"falta {needed}")
    return tools, android_jar


def build_apk(files: dict[str, str], output: pathlib.Path, sdk: pathlib.Path,
              build_tools: str, platform: str, keystore: pathlib.Path | None,
              keystore_pass_file: pathlib.Path | None) -> pathlib.Path:
    tools, android_jar = _tools(sdk, build_tools, platform)
    with tempfile.TemporaryDirectory(prefix="redemoinho-iconpack-") as tmp_name:
        tmp = pathlib.Path(tmp_name)
        res = tmp / "res"
        for rel, text in files.items():
            if rel == "AndroidManifest.xml":
                (tmp / "AndroidManifest.xml").write_text(text, encoding="utf-8")
                continue
            if rel in ("appfilter.xml", "drawable.xml"):
                target = res / "xml" / rel
            elif rel == "iconpack.xml":
                target = res / "values" / rel
            elif rel.startswith("drawables/"):
                name = pathlib.Path(rel).name
                root = ET.fromstring(text)
                folder = "drawable-anydpi-v26" if _local(root.tag) == ADAPTIVE else "drawable"
                target = res / folder / name
            else:
                raise ValueError(f"arquivo fora do pacote: {rel}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")

        compiled = tmp / "compiled.zip"
        subprocess.run(
            [str(tools / "aapt2"), "compile", "--dir", str(res), "-o", str(compiled)],
            check=True,
        )
        base = tmp / "base.apk"
        subprocess.run(
            [
                str(tools / "aapt2"), "link", "-I", str(android_jar),
                "--manifest", str(tmp / "AndroidManifest.xml"),
                "--min-sdk-version", str(MIN_SDK),
                "--target-sdk-version", str(TARGET_SDK),
                "--version-code", str(VERSION_CODE),
                "--version-name", VERSION_NAME,
                "-o", str(base), str(compiled),
            ],
            check=True,
        )
        aligned = tmp / "aligned.apk"
        subprocess.run(
            [str(tools / "zipalign"), "-f", "-p", "4", str(base), str(aligned)],
            check=True,
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        if keystore is not None:
            if keystore_pass_file is None:
                raise ValueError("--keystore exige --keystore-pass-file")
            subprocess.run(
                [
                    str(tools / "apksigner"), "sign",
                    "--ks", str(keystore),
                    "--ks-pass", f"file:{keystore_pass_file}",
                    "--out", str(output), str(aligned),
                ],
                check=True,
            )
            subprocess.run(
                [str(tools / "apksigner"), "verify", str(output)],
                check=True,
            )
        else:
            shutil.copyfile(aligned, output)
    return output


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=pathlib.Path, default=PACKAGE,
                        help="pasta do pacote (padrão: brand/android/iconpack)")
    parser.add_argument("--check", action="store_true",
                        help="confere o pacote sem escrever")
    parser.add_argument("--apk", action="store_true",
                        help="monta o APK (aapt2/zipalign; apksigner se houver chave)")
    parser.add_argument("--apk-out", type=pathlib.Path, default=DEFAULT_APK)
    parser.add_argument("--sdk", type=pathlib.Path,
                        help="SDK Android (padrão: ANDROID_SDK_ROOT ou ANDROID_HOME)")
    parser.add_argument("--build-tools", default="35.0.0")
    parser.add_argument("--platform", default="android-35")
    parser.add_argument("--keystore", type=pathlib.Path)
    parser.add_argument("--keystore-pass-file", type=pathlib.Path)
    args = parser.parse_args(argv)

    try:
        files = build_files()
        if args.check:
            problems = compares(files, args.out)
            if problems:
                print(f"Redemoinho: pacote Android desatualizado em {args.out}",
                      file=sys.stderr)
                for problem in problems:
                    print(f"  {problem}", file=sys.stderr)
                print("  rode: python3 brand/make_android_iconpack.py", file=sys.stderr)
                return 1
            print(f"Redemoinho: pacote Android ok ({len(files)} arquivos, "
                  f"{len(entries())} ícones)")
            return 0
        if args.apk:
            env_sdk = os.environ.get("ANDROID_SDK_ROOT") or os.environ.get("ANDROID_HOME")
            sdk = args.sdk or (pathlib.Path(env_sdk) if env_sdk else None)
            if sdk is None:
                raise ValueError("--sdk (ou ANDROID_SDK_ROOT/ANDROID_HOME) é obrigatório")
            output = build_apk(files, args.apk_out, sdk, args.build_tools,
                               args.platform, args.keystore, args.keystore_pass_file)
            print(f"Redemoinho: APK em {output}")
            return 0
        write_files(files, args.out)
        print(f"Redemoinho: pacote Android em {args.out} ({len(files)} arquivos, "
              f"{len(entries())} ícones)")
        return 0
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print(f"Redemoinho: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
