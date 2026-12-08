#!/usr/bin/env python3
"""Gera o APK do painel (Android), sem Gradle e sem AndroidX: aapt2, javac, d8, zipalign, apksigner.

O app único da suíte (Início, Alertas e Apps). Tudo o que é da demanda (URL da API, URL do portal,
nome, cor e SVG do ícone, CA do painel, saída, SDK) vem da config do app:
`instance/apps/panel/config.json` (real, privada), ou REDEMOINHO_PAINEL_CONFIG, ou --config. O modelo
público, com placeholders, é `config.example.json` ao lado deste arquivo; sem config, o build para e
diz o que copiar. Os argumentos sobrepõem. Saída relativa (como `dist/painel.apk`) conta a partir da raiz do
repo, nunca do diretório de onde o build roda.

O tema escuro vem do artefato gerado por `apps/brand-generator/theme/make_theme.py` (Luna.java + values/colors.xml). O
ícone é a espiral da marca. A CA pública do painel entra como `res/raw/ca.pem` quando `ca_file`
aponta para um arquivo existente (o build da PKI é de `apps/panel/backend/`); sem ela, o app usa a
confiança do sistema e o mTLS só passa a valer com a CA embarcada.

A chave de assinatura fica fora do repo (keystore_dir, 0700), criada na primeira vez. Guarde-a: um
APK assinado com outra chave não instala por cima do anterior.

Uso: build.py [--config CAMINHO] [--output CAMINHO] [--ca CA.pem]
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent / "shared"))  # módulo comum, em apps/shared (build pode rodar com -I)
from brand_icon import OPTICAL_SCALE, brand_foreground  # noqa: E402
from android_theme import copy as copy_theme  # noqa: E402
from app_config import find as find_config, load as load_config  # noqa: E402

ANDROID = HERE / "android"
PACKAGE = "stream.redemoinho.panel"
PKG_DIR = Path(*PACKAGE.split("."))
MIN_SDK = 29
TARGET_SDK = 35

# Sondas de Java puro (sem Android) que o `--probe` compila e roda com javac/java.
PROBES = {
    "EntryStateProbe": ("EntryState.java",),
    "NetmapGeometryProbe": ("NetmapGeometry.java", "NetmapNode.java", "NetmapEdge.java",
                            "NetmapState.java"),
}


def run(*cmd: str | Path) -> str:
    res = subprocess.run([str(c) for c in cmd], check=True, text=True,
                         stdout=subprocess.PIPE)
    return res.stdout


def resolve_output(value: str) -> Path:
    """Caminho de saída: relativo conta da raiz do repo, não do cwd."""
    path = Path(value).expanduser()
    return path if path.is_absolute() else ROOT / path


def write_resources(res: Path, cfg: dict, ca: Path | None) -> None:
    (res / "values").mkdir(parents=True, exist_ok=True)
    (res / "values" / "icon.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
        f'    <color name="ic_bg">{cfg["icon_color"]}</color>\n</resources>\n',
        encoding="utf-8",
    )
    # Ícone adaptável: fundo navy da marca e a espiral no tamanho óptico da tela de apps.
    (res / "mipmap-xxxhdpi").mkdir(parents=True, exist_ok=True)
    brand_foreground(432, cfg["icon_svg"], scale=OPTICAL_SCALE).save(
        res / "mipmap-xxxhdpi" / "ic_launcher_fg.png", optimize=True
    )
    (res / "mipmap-anydpi").mkdir(parents=True, exist_ok=True)
    (res / "mipmap-anydpi" / "ic_launcher.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '    <background android:drawable="@color/ic_bg" />\n'
        '    <foreground android:drawable="@mipmap/ic_launcher_fg" />\n'
        '</adaptive-icon>\n',
        encoding="utf-8",
    )
    (res / "raw").mkdir(parents=True, exist_ok=True)
    placeholder = ("# CA do painel ausente no build; o app usa a confiança do sistema.\n"
                   "# Rode apps/panel/backend/admin.py init e gere o APK de novo.\n")
    if ca is not None and ca.is_file():
        shutil.copy2(ca, res / "raw" / "ca.pem")
    else:
        (res / "raw" / "ca.pem").write_text(placeholder, encoding="utf-8")


def ensure_private_dir(path: Path) -> None:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path, 0o700)


def ensure_keystore(keystore_dir: Path) -> tuple[Path, str]:
    ensure_private_dir(keystore_dir)
    ks = keystore_dir / "release.keystore"
    pw_file = keystore_dir / "keystore.pass"
    if not ks.exists():
        password = secrets.token_urlsafe(24)
        fd = os.open(pw_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(password)
        run("keytool", "-genkeypair", "-keystore", ks, "-storetype", "PKCS12", "-alias", "painel",
            "-keyalg", "EC", "-groupname", "secp256r1", "-validity", "36500",
            "-dname", "CN=painel-app", "-storepass:file", pw_file)
        os.chmod(ks, 0o600)
        print(f"chave nova em {ks} (guarde: sem ela não dá para atualizar o app)")
    return ks, str(pw_file)


def write_config_class(src: Path, cfg: dict) -> None:
    api = cfg["api_url"].rstrip("/")
    lines = [
        f"package {PACKAGE};",
        "",
        "/** Gerado por build.py a partir de config.json; não editar à mão. */",
        "final class Config {",
        f"    static final String API_BASE = {json.dumps(api)};",
        f"    static final String API_HOST = {json.dumps(urlparse(api).hostname)};",
        f"    static final String APPS_URL = {json.dumps(cfg['apps_url'].rstrip('/'))};",
        "    static final int ALERT_LIMIT = 50;",
        "",
        "    private Config() {}",
        "}",
        "",
    ]
    (src / PKG_DIR).mkdir(parents=True, exist_ok=True)
    (src / PKG_DIR / "Config.java").write_text("\n".join(lines), encoding="utf-8")


def cache_dir() -> Path:
    """Build fora de /tmp: o diretório temporário mora no cache do usuário (XDG quando definido)."""
    base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
    path = base / "redemoinho-build"
    path.mkdir(parents=True, exist_ok=True)
    return path


def run_probes() -> int:
    """Compila e roda as sondas de Java puro; não precisa do SDK nem do config do APK."""
    with tempfile.TemporaryDirectory(prefix="painel-probe-", dir=cache_dir()) as tmp_name:
        classes = Path(tmp_name) / "classes"
        classes.mkdir()
        for probe, sources in PROBES.items():
            java_sources = [ANDROID / "src" / PKG_DIR / source for source in sources]
            java_sources.append(ROOT / "tests" / "apps" / "panel" / "java" / f"{probe}.java")
            run("javac", "--release", "17", "-encoding", "UTF-8", "-Xlint:-options",
                "-d", classes, *java_sources)
            print(run("java", "-cp", classes, f"{PACKAGE}.{probe}"), end="")
    return 0


def build(cfg: dict, ca: Path | None) -> Path:
    sdk = Path(cfg["sdk_dir"])
    tools = sdk / "build-tools" / cfg["build_tools"]
    android_jar = sdk / "platforms" / cfg["platform"] / "android.jar"
    for needed in (tools / "aapt2", tools / "d8", tools / "zipalign", tools / "apksigner", android_jar):
        if not needed.exists():
            sys.exit(f"falta {needed} (confira sdk_dir, build_tools e platform no config.json)")
    keystore_dir = Path(cfg["keystore_dir"]).expanduser()
    output = resolve_output(cfg["output"])
    version_code = int(time.time() // 60)  # minutos desde 1970: sempre cresce, cabe em int32

    with tempfile.TemporaryDirectory(prefix="painel-app-", dir=cache_dir()) as tmp_name:
        tmp = Path(tmp_name)
        res = tmp / "res"
        shutil.copytree(ANDROID / "res", res)
        write_resources(res, cfg, ca)
        src = tmp / "src"
        shutil.copytree(ANDROID / "src", src)
        copy_theme(res, src)  # Luna.java + values/colors.xml (escuro) gerados pelo dono do tema
        write_config_class(src, cfg)
        gen = tmp / "gen"
        gen.mkdir()

        flat = tmp / "res.zip"
        run(tools / "aapt2", "compile", "--dir", res, "-o", flat)
        base = tmp / "base.apk"
        run(tools / "aapt2", "link", "-I", android_jar, "--manifest", ANDROID / "AndroidManifest.xml",
            "--min-sdk-version", str(MIN_SDK), "--target-sdk-version", str(TARGET_SDK),
            "--version-code", str(version_code), "--version-name", time.strftime("%Y.%m.%d.%H%M"),
            "--java", gen, "-o", base, flat)

        classes = tmp / "classes"
        sources = sorted(str(p) for p in list(src.rglob("*.java")) + list(gen.rglob("*.java")))
        run("javac", "--release", "17", "-encoding", "UTF-8", "-Xlint:-options",
            "-classpath", android_jar, "-d", classes, *sources)
        dex = tmp / "dex"
        dex.mkdir()
        run(tools / "d8", "--release", "--min-api", str(MIN_SDK), "--lib", android_jar,
            "--output", dex, *sorted(str(p) for p in classes.rglob("*.class")))

        with zipfile.ZipFile(base, "a", zipfile.ZIP_DEFLATED) as apk:
            apk.write(dex / "classes.dex", "classes.dex")
        aligned = tmp / "aligned.apk"
        run(tools / "zipalign", "-f", "-p", "4", base, aligned)

        ks, pw_file = ensure_keystore(keystore_dir)
        output.parent.mkdir(parents=True, exist_ok=True)
        run(tools / "apksigner", "sign", "--ks", ks, "--ks-pass", f"file:{pw_file}",
            "--out", output, aligned)
        run(tools / "apksigner", "verify", "--print-certs", output)
    idsig = output.with_name(output.name + ".idsig")
    if idsig.exists():
        idsig.unlink()
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path)
    parser.add_argument("--output")
    parser.add_argument("--ca", type=Path)
    parser.add_argument("--probe", action="store_true",
                        help="compila e roda as sondas de Java puro, sem build do APK")
    args = parser.parse_args(argv)
    if args.probe:
        return run_probes()
    cfg = load_config(find_config("panel", args.config))
    if args.output:
        cfg["output"] = args.output
    ca = args.ca if args.ca else Path(cfg["ca_file"]).expanduser()
    if ca is not None and not ca.is_file():
        print(f"aviso: CA do painel ausente em {ca}; o APK usa a confiança do sistema", file=sys.stderr)
        ca = None
    out = build(cfg, ca)
    print(f"APK: {out} ({out.stat().st_size // 1024} KiB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
