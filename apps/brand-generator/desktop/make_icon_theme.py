#!/usr/bin/env python3
"""Gera o tema de ícones XDG do Redemoinho para o desktop Linux.

Lê `brand/desktop/icons.json`, resolve cada app (ícone próprio, SVG oficial do sistema ou
upstream versionado), normaliza o logo para a grade 108 (placa navy, logo dentro da caixa de 72)
e escreve um tema XDG em `brand/dist/icon-theme/Redemoinho/`.

Também gera a variante chapada (`symbolic/apps/<id>-symbolic.svg`) onde a plataforma permite
mudar só a cor pelo `currentColor`: GTK symbolic no desktop, camada monochrome no Android e
`mask` no CSS web. O ícone colorido oficial continua sendo o principal.

Regras: só SVG (vetor), logo de terceiro sem recoloração, nada de sudo, destino userland.
Uso:
    python3 apps/brand-generator/desktop/make_icon_theme.py [--out DIR] [--check] [--strict]
                                     [--icon-dir DIR ...] [--only id,id]
                                     [--no-symbolic]

Saída: `Redemoinho/index.theme`, `Redemoinho/scalable/apps/<id>.svg` e, quando há,
`Redemoinho/symbolic/apps/<id>-symbolic.svg`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import xml.sax.saxutils as sax
CODE_ROOT, BRAND_ROOT = pathlib.Path(__file__).resolve().parent.parent, pathlib.Path(__file__).resolve().parents[3] / "brand"
sys.path.insert(0, str(CODE_ROOT))
from lib.upstream_checks import verify_manifest  # noqa: E402
DEFAULT_MANIFEST = BRAND_ROOT / "desktop" / "icons.json"
DEFAULT_OUT = BRAND_ROOT / "dist" / "icon-theme"

HEADER = "Gerado por apps/brand-generator/desktop/make_icon_theme.py a partir de brand/desktop/icons.json; não editar à mão."
KINDS = ("own", "system", "upstream")
SYMBOLIC_MODES = ("auto", "off", "require", "derive")
MAX_BYTES = 1_000_000
FORBIDDEN = (
    "<image", "<script", "<foreignobject", "<iframe", "<canvas", "<video",
    "<handler", "<listener", "<animate", "<set", "<!doctype", "<!entity",
    "<?xml-stylesheet",
)
EXTERNAL_REF = re.compile(
    r"""(?:xlink:)?href\s*=\s*["']\s*(?:https?:|//|file:|ftp:)""", re.I
)
EXTERNAL_CSS = re.compile(r"(?:@import|url\(\s*[\"']?\s*(?:https?:|//|file:|ftp:))", re.I)
DATA_CSS = re.compile(r"url\(\s*[\"']?\s*data:", re.I)
DATA_HREF = re.compile(r"""(?:xlink:)?href\s*=\s*["']\s*data:""", re.I)
EVENT_HANDLER = re.compile(r"\son[a-z]+\s*=", re.I)
ANCHOR = re.compile(r"<a\b", re.I)
CSS_ACTIVE = re.compile(r"(?:expression\s*\(|behavior\s*:|-moz-binding\s*:)", re.I)
SVG_OPEN = re.compile(r"<svg\b([^>]*)>", re.S | re.I)
SVG_CLOSE = re.compile(r"</svg\s*>\s*$", re.S | re.I)
ATTR = re.compile(r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
SLUG = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
LENGTH = re.compile(r"^\s*([0-9]*\.?[0-9]+)\s*(px|pt|pc|mm|cm|in)?\s*$")
UNITS = {"px": 1.0, "pt": 4 / 3, "pc": 16.0, "mm": 96 / 25.4, "cm": 96 / 2.54, "in": 96.0}

# --------------------------------------------------------------------------- #
# Manifesto
# --------------------------------------------------------------------------- #

def load_manifest(path: pathlib.Path = DEFAULT_MANIFEST) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    validate_manifest(data)
    return data


def validate_manifest(data: dict) -> None:
    if data.get("version") != 1:
        raise ValueError("manifesto: version precisa ser 1")
    theme = data.get("theme")
    if not isinstance(theme, dict):
        raise ValueError("manifesto: falta theme")
    for key in ("id", "name", "comment", "canvas", "plate", "box", "inherits"):
        if key not in theme:
            raise ValueError(f"manifesto: theme.{key} ausente")
    if not isinstance(theme["canvas"], int) or theme["canvas"] <= 0:
        raise ValueError("manifesto: theme.canvas inválido")
    if not HEX.match(str(theme["plate"])):
        raise ValueError("manifesto: theme.plate não é hexadecimal")
    if not isinstance(theme["box"], int) or not 0 < theme["box"] <= theme["canvas"]:
        raise ValueError("manifesto: theme.box fora da tela")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", str(theme["id"])):
        raise ValueError("manifesto: theme.id inválido")

    apps = data.get("apps")
    if not isinstance(apps, list) or not apps:
        raise ValueError("manifesto: apps vazio")
    seen: set[str] = set()
    for app in apps:
        for key in ("id", "label", "kind", "required", "license", "upstream"):
            if key not in app:
                raise ValueError(f"manifesto: app sem {key}: {app!r}")
        if not SLUG.match(str(app["id"])):
            raise ValueError(f"manifesto: id inválido: {app['id']!r}")
        if app["id"] in seen:
            raise ValueError(f"manifesto: id repetido: {app['id']}")
        seen.add(app["id"])
        if app["kind"] not in KINDS:
            raise ValueError(f"manifesto: kind inválido em {app['id']}: {app['kind']!r}")
        if not isinstance(app["required"], bool):
            raise ValueError(f"manifesto: required não é booleano em {app['id']}")
        symbolic = app.get("symbolic", "auto")
        if symbolic not in SYMBOLIC_MODES:
            raise ValueError(f"manifesto: symbolic inválido em {app['id']}: {symbolic!r}")
        if "symbolic_path" in app:
            if not isinstance(app["symbolic_path"], str) or not app["symbolic_path"]:
                raise ValueError(f"manifesto: symbolic_path inválido em {app['id']}")
        digest = app.get("sha256")
        if digest is not None and not re.fullmatch(r"[0-9a-f]{64}", str(digest)):
            raise ValueError(f"manifesto: sha256 inválido em {app['id']}")
        if app["kind"] == "upstream" and not digest:
            raise ValueError(f"manifesto: {app['id']} upstream precisa de sha256")
        if app["kind"] == "system":
            names = app.get("names")
            if not isinstance(names, list) or not names:
                raise ValueError(f"manifesto: {app['id']} precisa de names")
            for name in names:
                if not SLUG.match(str(name)):
                    raise ValueError(f"manifesto: nome inválido em {app['id']}: {name!r}")
        else:
            if not app.get("path"):
                raise ValueError(f"manifesto: {app['id']} precisa de path")


# --------------------------------------------------------------------------- #
# SVG
# --------------------------------------------------------------------------- #

def parse_length(value: str | None) -> float | None:
    if value is None:
        return None
    match = LENGTH.match(value)
    if not match:
        return None
    return float(match.group(1)) * UNITS[match.group(2) or "px"]


def root_attrs_of(text: str) -> dict[str, str]:
    match = SVG_OPEN.search(text)
    if not match:
        raise ValueError("SVG sem <svg>")
    attrs: dict[str, str] = {}
    for name, double, single in ATTR.findall(match.group(1)):
        attrs[name] = double if double != "" else single
    return attrs


def viewbox_of(text: str) -> tuple[float, float, float, float]:
    attrs = root_attrs_of(text)
    raw = attrs.get("viewBox") or attrs.get("viewbox")
    if raw:
        parts = [part for part in re.split(r"[\s,]+", raw.strip()) if part]
        if len(parts) != 4:
            raise ValueError(f"viewBox inválido: {raw!r}")
        try:
            vx, vy, vw, vh = (float(part) for part in parts)
        except ValueError as exc:
            raise ValueError(f"viewBox inválido: {raw!r}") from exc
    else:
        vw = parse_length(attrs.get("width"))
        vh = parse_length(attrs.get("height"))
        if vw is None or vh is None:
            raise ValueError("SVG sem viewBox e sem width/height em px")
        vx = vy = 0.0
    if vw <= 0 or vh <= 0:
        raise ValueError(f"viewBox sem área: {vw}x{vh}")
    return vx, vy, vw, vh


def check_vector(text: str, name: str) -> None:
    if len(text.encode("utf-8", "ignore")) > MAX_BYTES:
        raise ValueError(f"{name}: SVG acima de {MAX_BYTES} bytes")
    lower = text.lower()
    for token in FORBIDDEN:
        if token in lower:
            raise ValueError(f"{name}: usa {token}; o tema é só vetor")
    if ANCHOR.search(text):
        raise ValueError(f"{name}: usa <a>; ícone não é link")
    if EVENT_HANDLER.search(text):
        raise ValueError(f"{name}: usa atributo de evento (on*)")
    if EXTERNAL_REF.search(text):
        raise ValueError(f"{name}: referencia arquivo/rede externa")
    if EXTERNAL_CSS.search(text):
        raise ValueError(f"{name}: CSS busca @import/url externo")
    if DATA_HREF.search(text) or DATA_CSS.search(text):
        raise ValueError(f"{name}: embute dado em data:")
    if CSS_ACTIVE.search(text):
        raise ValueError(f"{name}: CSS ativo (expression/behavior/binding)")


def inner_of(text: str) -> str:
    match = SVG_OPEN.search(text)
    if not match:
        raise ValueError("SVG sem <svg>")
    close = SVG_CLOSE.search(text)
    if not close:
        raise ValueError("SVG sem </svg> no fim")
    inner = text[match.end():close.start()]
    inner = re.sub(r"<(title|desc|metadata)\b[^>]*>.*?</\1>", "", inner, flags=re.S | re.I)
    inner = re.sub(
        r"<(sodipodi:namedview|inkscape:page)\b[^>]*(?:/>|>.*?</\1>)",
        "",
        inner,
        flags=re.S | re.I,
    )
    inner = re.sub(r"<\?xml\b[^>]*\?>", "", inner, flags=re.I)
    inner = inner.strip()
    if not inner:
        raise ValueError("SVG sem desenho")
    return inner


def _fmt(value: float) -> str:
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def normalize_official(text: str, label: str, theme: dict, name: str = "<svg>") -> str:
    """Logo oficial na tela 108: placa navy + logo centralizado, cor original preservada."""
    check_vector(text, name)
    attrs = root_attrs_of(text)
    vx, vy, vw, vh = viewbox_of(text)
    inner = inner_of(text)
    canvas = int(theme["canvas"])
    box = int(theme["box"])
    scale = box / max(vw, vh)
    tx = canvas / 2 - (vx + vw / 2) * scale
    ty = canvas / 2 - (vy + vh / 2) * scale
    body = "\n".join("    " + line if line.strip() else line for line in inner.splitlines())
    namespaces = [
        f'{name}="{value}"'
        for name, value in attrs.items()
        if name.startswith("xmlns:") and name != "xmlns:xlink"
    ]
    extra = (" " + " ".join(namespaces)) if namespaces else ""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'
        f"{extra} "
        f'width="{canvas}" height="{canvas}" viewBox="0 0 {canvas} {canvas}">\n'
        f"  <title>{sax.escape(label)}</title>\n"
        f'  <rect width="{canvas}" height="{canvas}" fill="{theme["plate"]}"/>\n'
        f'  <g transform="translate({_fmt(tx)} {_fmt(ty)}) scale({_fmt(scale)})">\n'
        f"{body}\n"
        "  </g>\n"
        "</svg>\n"
    )


def validate_own(text: str, name: str, canvas: int) -> None:
    check_vector(text, name)
    if f'viewBox="0 0 {canvas} {canvas}"' not in text:
        raise ValueError(f"{name}: ícone próprio fora da grade {canvas}")
    if f'width="{canvas}"' not in text or f'height="{canvas}"' not in text:
        raise ValueError(f"{name}: ícone próprio sem width/height {canvas}")


# --------------------------------------------------------------------------- #
# Resolução
# --------------------------------------------------------------------------- #

def default_icon_dirs(extra: list[pathlib.Path] | None = None) -> list[pathlib.Path]:
    """Pastas de ícone, do usuário para o sistema; só leitura, nunca escrita."""
    home = pathlib.Path.home()
    data_home = pathlib.Path(os.environ.get("XDG_DATA_HOME", home / ".local/share"))
    data_dirs = [
        pathlib.Path(part)
        for part in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":")
        if part
    ]
    dirs: list[pathlib.Path] = []
    if extra:
        dirs.extend(extra)
    dirs += [
        data_home / "icons/hicolor/scalable/apps",
        data_home / "flatpak/exports/share/icons/hicolor/scalable/apps",
        home / ".local/share/flatpak/exports/share/icons/hicolor/scalable/apps",
    ]
    for base in data_dirs:
        dirs.append(base / "icons/hicolor/scalable/apps")
    dirs.append(pathlib.Path("/var/lib/flatpak/exports/share/icons/hicolor/scalable/apps"))
    for base in data_dirs:
        dirs.append(base / "icons/Adwaita/scalable/apps")
    seen: set[pathlib.Path] = set()
    unique: list[pathlib.Path] = []
    for directory in dirs:
        if directory not in seen:
            seen.add(directory)
            unique.append(directory)
    return unique


def resolve_system(app: dict, icon_dirs: list[pathlib.Path]) -> pathlib.Path | None:
    for directory in icon_dirs:
        for name in app["names"]:
            candidate = directory / f"{name}.svg"
            if candidate.is_file():
                return candidate
    return None


def resolve_local(app: dict) -> pathlib.Path:
    path = (BRAND_ROOT / app["path"]).resolve()
    if not path.is_relative_to(BRAND_ROOT):
        raise ValueError(f"{app['id']}: path sai da raiz da identidade")
    if not path.is_file():
        raise ValueError(f"{app['id']}: não achei {path}")
    return path


def verify_sha256(path: pathlib.Path, app: dict) -> None:
    expected = app.get("sha256")
    if not expected:
        return
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError(f"{app['id']}: sha256 não bate ({actual} != {expected})")


# --------------------------------------------------------------------------- #
# Chapado/tintável (symbolic)
# --------------------------------------------------------------------------- #

RECT = re.compile(r"<rect\b[^>]*/>", re.I)
COLOR_ATTR = re.compile(
    r"""\b(fill|stroke|stop-color|color)\s*=\s*(["'])#[0-9a-fA-F]{3,8}\2""", re.I
)
STYLE_HEX = re.compile(r"""\b(fill|stroke|stop-color|color)\s*:\s*#[0-9a-fA-F]{3,8}""", re.I)
HEX_COLOR = re.compile(
    r"""\b(?:fill|stroke|stop-color|color)\s*[:=]\s*["']?#[0-9a-fA-F]{3,8}""", re.I
)


def remove_full_rect(text: str, canvas: float) -> str:
    """Remove o retângulo de fundo que cobre a tela; o simbólico é transparente."""
    def repl(match: re.Match[str]) -> str:
        tag = match.group(0)
        width = re.search(r"""\bwidth\s*=\s*["']([0-9.]+)["']""", tag, re.I)
        height = re.search(r"""\bheight\s*=\s*["']([0-9.]+)["']""", tag, re.I)
        if width and height and float(width.group(1)) >= canvas and float(height.group(1)) >= canvas:
            return ""
        return tag

    return RECT.sub(repl, text)


def clean_metadata(text: str) -> str:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"<(metadata)\b[^>]*>.*?</\1>", "", text, flags=re.S | re.I)
    text = re.sub(
        r"<(sodipodi:namedview|inkscape:page)\b[^>]*(?:/>|>.*?</\1>)",
        "",
        text,
        flags=re.S | re.I,
    )
    return text


def recolor_current(text: str) -> str:
    text = COLOR_ATTR.sub(lambda match: f'{match.group(1)}="currentColor"', text)
    text = STYLE_HEX.sub(lambda match: f"{match.group(1)}:currentColor", text)
    text = text.replace("context-fill-opacity", "1")
    text = text.replace("context-fill", "currentColor")
    text = text.replace("context-stroke", "currentColor")
    return text


def ensure_title(text: str, label: str, suffix: str) -> str:
    text = re.sub(r"<title>.*?</title>", "", text, flags=re.S | re.I)
    text = SVG_OPEN.sub(
        lambda match: match.group(0) + f"\n  <title>{sax.escape(label)}{suffix}</title>",
        text,
        count=1,
    )
    return text if text.endswith("\n") else text + "\n"


def validate_symbolic(text: str, name: str) -> None:
    check_vector(text, name)
    if HEX_COLOR.search(text):
        raise ValueError(f"{name}: símbolo com cor fixa; use currentColor")
    if "currentColor" not in text:
        raise ValueError(f"{name}: símbolo sem currentColor")


def symbolic_from_own(text: str, label: str, canvas: int, name: str) -> str:
    check_vector(text, name)
    out = clean_metadata(text)
    out = remove_full_rect(out, canvas)
    out = recolor_current(out)
    out = ensure_title(out, label, " (symbolic)")
    validate_symbolic(out, name)
    return out


def symbolic_from_source(text: str, label: str, name: str) -> str:
    check_vector(text, name)
    out = clean_metadata(text)
    out = recolor_current(out)
    out = ensure_title(out, label, " (symbolic)")
    validate_symbolic(out, name)
    return out


def derive_symbolic(text: str, label: str, theme: dict, name: str) -> str:
    """Silhueta derivada do logo oficial; só com `symbolic: "derive"` explícito."""
    check_vector(text, name)
    attrs = root_attrs_of(text)
    vx, vy, vw, vh = viewbox_of(text)
    inner = recolor_current(inner_of(text))
    if HEX_COLOR.search(inner):
        raise ValueError(f"{name}: cor fixa no logo; não dá para derivar")
    canvas = int(theme["canvas"])
    box = int(theme["box"])
    scale = box / max(vw, vh)
    tx = canvas / 2 - (vx + vw / 2) * scale
    ty = canvas / 2 - (vy + vh / 2) * scale
    body = "\n".join("    " + line if line.strip() else line for line in inner.splitlines())
    namespaces = [
        f'{key}="{value}"'
        for key, value in attrs.items()
        if key.startswith("xmlns:") and key != "xmlns:xlink"
    ]
    extra = (" " + " ".join(namespaces)) if namespaces else ""
    out = (
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'
        f"{extra} "
        f'width="{canvas}" height="{canvas}" viewBox="0 0 {canvas} {canvas}" fill="currentColor">\n'
        f"  <title>{sax.escape(label)} (symbolic)</title>\n"
        f'  <g transform="translate({_fmt(tx)} {_fmt(ty)}) scale({_fmt(scale)})">\n'
        f"{body}\n"
        "  </g>\n"
        "</svg>\n"
    )
    validate_symbolic(out, name)
    return out


def symbolic_dirs(icon_dirs: list[pathlib.Path]) -> list[pathlib.Path]:
    dirs: list[pathlib.Path] = []
    for directory in icon_dirs:
        dirs.append(directory)
        dirs.append(directory / "symbolic" / "apps")
        if directory.name == "apps" and directory.parent.name == "scalable":
            dirs.append(directory.parent.parent / "symbolic" / "apps")
    seen: set[pathlib.Path] = set()
    unique: list[pathlib.Path] = []
    for directory in dirs:
        if directory not in seen:
            seen.add(directory)
            unique.append(directory)
    return unique


def resolve_symbolic(app: dict, icon_dirs: list[pathlib.Path]) -> pathlib.Path | None:
    for directory in symbolic_dirs(icon_dirs):
        for name in app["names"]:
            candidate = directory / f"{name}-symbolic.svg"
            if candidate.is_file():
                return candidate
    return None


# --------------------------------------------------------------------------- #
# Tema XDG
# --------------------------------------------------------------------------- #

def index_theme(theme: dict, example: str) -> str:
    return "\n".join([
        f"# {HEADER}",
        "",
        "[Icon Theme]",
        f"Name={theme['name']}",
        f"Comment={theme['comment']}",
        f"Inherits={theme['inherits']}",
        f"Example={example}",
        "",
        "Directories=scalable/apps,symbolic/apps",
        "",
        "[scalable/apps]",
        f"Size={theme['canvas']}",
        "Type=Scalable",
        "MinSize=16",
        "MaxSize=512",
        "Context=Applications",
        "",
        "[symbolic/apps]",
        "Size=16",
        "Type=Scalable",
        "MinSize=16",
        "MaxSize=512",
        "Context=Applications",
        "",
    ])


def build_theme(manifest: dict, out: pathlib.Path, icon_dirs: list[pathlib.Path],
                strict: bool = False, only: set[str] | None = None,
                symbolic: bool = True) -> tuple[pathlib.Path, list[dict]]:
    theme = manifest["theme"]
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="redemoinho-icons-"))
    theme_tmp = tmp / theme["id"]
    apps_tmp = theme_tmp / "scalable" / "apps"
    symbolic_tmp = theme_tmp / "symbolic" / "apps"
    apps_tmp.mkdir(parents=True)
    symbolic_tmp.mkdir(parents=True)
    canvas = int(theme["canvas"])
    report: list[dict] = []
    try:
        for app in manifest["apps"]:
            if only and app["id"] not in only:
                continue
            entry = {"id": app["id"], "kind": app["kind"], "source": None,
                     "status": "written", "symbolic": "off"}
            try:
                if app["kind"] == "own":
                    source = resolve_local(app)
                    verify_sha256(source, app)
                    text = source.read_text(encoding="utf-8")
                    validate_own(text, str(source.name), canvas)
                    (apps_tmp / f"{app['id']}.svg").write_text(
                        text if text.endswith("\n") else text + "\n", encoding="utf-8"
                    )
                elif app["kind"] == "system":
                    source = resolve_system(app, icon_dirs)
                    if source is None:
                        entry["status"] = "missing"
                        entry["source"] = ", ".join(app["names"])
                        if app["required"] or strict:
                            raise ValueError(
                                f"{app['id']}: nenhum SVG em {', '.join(str(d) for d in icon_dirs)}"
                            )
                        report.append(entry)
                        continue
                    text = source.read_text(encoding="utf-8")
                    (apps_tmp / f"{app['id']}.svg").write_text(
                        normalize_official(text, app["label"], theme, str(source)), encoding="utf-8"
                    )
                else:  # upstream
                    source = resolve_local(app)
                    verify_sha256(source, app)
                    text = source.read_text(encoding="utf-8")
                    (apps_tmp / f"{app['id']}.svg").write_text(
                        normalize_official(text, app["label"], theme, str(source)), encoding="utf-8"
                    )

                mode = app.get("symbolic", "auto")
                if symbolic and mode != "off":
                    try:
                        custom = app.get("symbolic_path")
                        if custom:
                            sym_path = resolve_local({"id": app["id"], "path": custom})
                            out = symbolic_from_source(
                                sym_path.read_text(encoding="utf-8"), app["label"], str(sym_path)
                            )
                            (symbolic_tmp / f"{app['id']}-symbolic.svg").write_text(
                                out, encoding="utf-8"
                            )
                            entry["symbolic"] = f"own: {sym_path}"
                        elif app["kind"] == "own":
                            out = symbolic_from_own(text, app["label"], canvas, str(source))
                            (symbolic_tmp / f"{app['id']}-symbolic.svg").write_text(out, encoding="utf-8")
                            entry["symbolic"] = "generated"
                        else:
                            sym = resolve_symbolic(app, icon_dirs) if app["kind"] == "system" else None
                            if sym is not None:
                                out = symbolic_from_source(
                                    sym.read_text(encoding="utf-8"), app["label"], str(sym)
                                )
                                (symbolic_tmp / f"{app['id']}-symbolic.svg").write_text(
                                    out, encoding="utf-8"
                                )
                                entry["symbolic"] = f"source: {sym}"
                            elif mode == "derive":
                                out = derive_symbolic(text, app["label"], theme, str(source))
                                (symbolic_tmp / f"{app['id']}-symbolic.svg").write_text(
                                    out, encoding="utf-8"
                                )
                                entry["symbolic"] = "derived"
                            elif mode == "require":
                                raise ValueError(f"{app['id']}: symbolic requerido e não encontrado")
                            else:
                                entry["symbolic"] = "missing"
                    except ValueError as exc:
                        if custom or app["kind"] == "own" or mode in ("require", "derive"):
                            raise
                        entry["symbolic"] = f"invalid: {exc}"
            except ValueError as exc:
                shutil.rmtree(tmp, ignore_errors=True)
                raise ValueError(str(exc)) from exc
            entry["source"] = str(source)
            report.append(entry)

        written = [entry for entry in report if entry["status"] == "written"]
        example = written[0]["id"] if written else manifest["apps"][0]["id"]
        (theme_tmp / "index.theme").write_text(index_theme(theme, example), encoding="utf-8")
        return theme_tmp, report
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise


def compare_dirs(expected: pathlib.Path, actual: pathlib.Path) -> list[str]:
    if not actual.is_dir():
        return [f"falta o tema em {actual}"]
    expected_files = sorted(p.relative_to(expected) for p in expected.rglob("*") if p.is_file())
    actual_files = sorted(p.relative_to(actual) for p in actual.rglob("*") if p.is_file())
    problems: list[str] = []
    for rel in expected_files:
        if rel not in actual_files:
            problems.append(f"falta {rel}")
        elif (expected / rel).read_bytes() != (actual / rel).read_bytes():
            problems.append(f"diferente: {rel}")
    for rel in actual_files:
        if rel not in expected_files:
            problems.append(f"sobra: {rel}")
    return problems


def commit(theme_tmp: pathlib.Path, out: pathlib.Path, theme_id: str) -> pathlib.Path:
    out.mkdir(parents=True, exist_ok=True)
    target = out / theme_id
    if target.exists():
        shutil.rmtree(target)
    shutil.move(str(theme_tmp), str(target))
    parent = theme_tmp.parent
    shutil.rmtree(parent, ignore_errors=True)
    return target


def run(manifest_path: pathlib.Path, out: pathlib.Path, check: bool, strict: bool,
        icon_dirs: list[pathlib.Path], only: set[str] | None,
        symbolic: bool = True) -> int:
    manifest = verify_manifest(load_manifest(manifest_path))
    theme = manifest["theme"]
    theme_tmp, report = build_theme(
        manifest, out, icon_dirs, strict=strict, only=only, symbolic=symbolic
    )
    if check:
        problems = compare_dirs(theme_tmp, out / theme["id"])
        shutil.rmtree(theme_tmp.parent, ignore_errors=True)
        if problems:
            print(f"Redemoinho: tema de ícones desatualizado em {out / theme['id']}", file=sys.stderr)
            for problem in problems:
                print(f"  {problem}", file=sys.stderr)
            print("  rode: python3 apps/brand-generator/desktop/make_icon_theme.py", file=sys.stderr)
            return 1
        print(f"Redemoinho: tema de ícones ok ({len([e for e in report if e['status'] == 'written'])} ícones)")
        return 0
    target = commit(theme_tmp, out, theme["id"])
    written = [entry for entry in report if entry["status"] == "written"]
    missing = [entry for entry in report if entry["status"] == "missing"]
    print(f"Redemoinho: {len(written)} ícones em {target}")
    for entry in written:
        extra = ""
        if entry.get("symbolic") not in (None, "off", "missing"):
            extra = f" + symbolic ({entry['symbolic']})"
        print(f"  {entry['id']} ({entry['kind']}) <- {entry['source']}{extra}")
    for entry in missing:
        print(f"  pulado: {entry['id']} (não achei SVG oficial: {entry['source']})")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Gera o tema de ícones XDG do Redemoinho (userland, só SVG)."
    )
    parser.add_argument("--manifest", type=pathlib.Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT)
    parser.add_argument("--check", action="store_true", help="confere sem escrever")
    parser.add_argument("--strict", action="store_true", help="app opcional ausente vira erro")
    parser.add_argument("--no-symbolic", action="store_true",
                        help="não gera a variante chapada/tintável")
    parser.add_argument("--icon-dir", type=pathlib.Path, action="append", default=[],
                        help="pasta extra de ícones (pode repetir)")
    parser.add_argument("--only", default="", help="ids separados por vírgula")
    args = parser.parse_args(argv)
    only = {part.strip() for part in args.only.split(",") if part.strip()} or None
    icon_dirs = default_icon_dirs(args.icon_dir)
    try:
        return run(args.manifest, args.out, args.check, args.strict, icon_dirs, only,
                   symbolic=not args.no_symbolic)
    except (ValueError, OSError) as exc:
        print(f"Redemoinho: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
