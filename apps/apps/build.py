#!/usr/bin/env python3
"""Gera o APK do app de aplicações (Android), sem Gradle: aapt2, javac, d8, zipalign, apksigner.

Tudo o que é da demanda (URL do servidor, nome, id do pacote, cor do ícone, saída, SDK)
vem de config.json ao lado deste arquivo; os argumentos sobrepõem.

A chave de assinatura fica fora da pasta (keystore_dir, 0700), criada na primeira vez.
Guarde-a: um APK assinado com outra chave não instala por cima do anterior.

Uso: build.py [--config config.json] [--output CAMINHO] [--server-url URL]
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

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ANDROID = HERE / "android"
MIN_SDK = 29
TARGET_SDK = 34


def run(*cmd: str | Path) -> None:
    subprocess.run([str(c) for c in cmd], check=True)


def draw_grid(size: int, span: float, fg, bg=None, radius: float = 0.0) -> Image.Image:
    """Grade 2x2 de quadrados arredondados (o mesmo desenho do PWA), em supersample."""
    s = size * 4
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if bg is not None:
        d.rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * radius), fill=bg)
    g = s * span
    x0 = (s - g) / 2
    gap = g * 0.14
    c = (g - gap) / 2
    for i in range(2):
        for j in range(2):
            x = x0 + i * (c + gap)
            y = x0 + j * (c + gap)
            d.rounded_rectangle([x, y, x + c, y + c], radius=int(c * 0.28), fill=fg)
    return im.resize((size, size), Image.LANCZOS)


def write_resources(res: Path, cfg: dict) -> None:
    color = cfg["icon_color"]
    (res / "values").mkdir(parents=True, exist_ok=True)
    (res / "values" / "strings.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
        f'    <string name="app_name">{escape_xml(cfg["app_name"])}</string>\n'
        f'    <color name="ic_bg">{color}</color>\n</resources>\n',
        encoding="utf-8",
    )
    # Ícone adaptável: fundo na cor, primeiro plano branco dentro da zona segura (66 de 108 dp).
    (res / "mipmap-xxxhdpi").mkdir(parents=True, exist_ok=True)
    draw_grid(432, 0.40, (255, 255, 255)).save(res / "mipmap-xxxhdpi" / "ic_launcher_fg.png", optimize=True)
    (res / "mipmap-anydpi").mkdir(parents=True, exist_ok=True)
    (res / "mipmap-anydpi" / "ic_launcher.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '    <background android:drawable="@color/ic_bg" />\n'
        '    <foreground android:drawable="@mipmap/ic_launcher_fg" />\n'
        '    <monochrome android:drawable="@mipmap/ic_launcher_fg" />\n'
        '</adaptive-icon>\n',
        encoding="utf-8",
    )


def escape_xml(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("'", "\\'").replace('"', '\\"'))


def write_config_class(src: Path, cfg: dict) -> None:
    url = cfg["server_url"].rstrip("/")
    (src / "apps" / "launcher").mkdir(parents=True, exist_ok=True)
    (src / "apps" / "launcher" / "Config.java").write_text(
        "package apps.launcher;\n\n/** Gerado por build.py a partir de config.json. */\n"
        f"final class Config {{\n    static final String SERVER_URL = {json.dumps(url)};\n\n"
        "    private Config() {}\n}\n",
        encoding="utf-8",
    )


def ensure_keystore(keystore_dir: Path) -> tuple[Path, str]:
    keystore_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    ks = keystore_dir / "release.keystore"
    pw_file = keystore_dir / "keystore.pass"
    if not ks.exists():
        password = secrets.token_urlsafe(24)
        fd = os.open(pw_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(password)
        run("keytool", "-genkeypair", "-keystore", ks, "-storetype", "PKCS12", "-alias", "apps",
            "-keyalg", "EC", "-groupname", "secp256r1", "-validity", "36500",
            "-dname", "CN=apps-launcher", "-storepass:file", pw_file)
        os.chmod(ks, 0o600)
        print(f"chave nova em {ks} (guarde: sem ela não dá para atualizar o app)")
    return ks, str(pw_file)


def build(cfg: dict) -> Path:
    sdk = Path(cfg["sdk_dir"])
    tools = sdk / "build-tools" / cfg["build_tools"]
    android_jar = sdk / "platforms" / cfg["platform"] / "android.jar"
    for needed in (tools / "aapt2", tools / "d8", tools / "zipalign", tools / "apksigner", android_jar):
        if not needed.exists():
            sys.exit(f"falta {needed} (confira sdk_dir, build_tools e platform no config.json)")
    output = Path(cfg["output"]).expanduser()
    version_code = int(time.time() // 60)  # minutos desde 1970: sempre cresce, cabe em int32

    with tempfile.TemporaryDirectory(prefix="apps-launcher-") as tmp_name:
        tmp = Path(tmp_name)
        res = tmp / "res"
        if (ANDROID / "res").is_dir():  # recursos fixos, se um dia houver; os gerados vêm abaixo
            shutil.copytree(ANDROID / "res", res)
        write_resources(res, cfg)
        src = tmp / "src"
        shutil.copytree(ANDROID / "src", src)
        write_config_class(src, cfg)

        flat = tmp / "res.zip"
        run(tools / "aapt2", "compile", "--dir", res, "-o", flat)
        base = tmp / "base.apk"
        run(tools / "aapt2", "link", "-I", android_jar, "--manifest", ANDROID / "AndroidManifest.xml",
            "--rename-manifest-package", cfg["package_id"],
            "--min-sdk-version", str(MIN_SDK), "--target-sdk-version", str(TARGET_SDK),
            "--version-code", str(version_code), "--version-name", time.strftime("%Y.%m.%d.%H%M"),
            "-o", base, flat)

        classes = tmp / "classes"
        sources = sorted(str(p) for p in src.rglob("*.java"))
        run("javac", "--release", "17", "-encoding", "UTF-8", "-classpath", android_jar,
            "-d", classes, *sources)
        dex = tmp / "dex"
        dex.mkdir()
        run(tools / "d8", "--release", "--min-api", str(MIN_SDK), "--lib", android_jar,
            "--output", dex, *sorted(str(p) for p in classes.rglob("*.class")))

        with zipfile.ZipFile(base, "a", zipfile.ZIP_DEFLATED) as apk:
            apk.write(dex / "classes.dex", "classes.dex")
        aligned = tmp / "aligned.apk"
        run(tools / "zipalign", "-f", "-p", "4", base, aligned)

        ks, pw_file = ensure_keystore(Path(cfg["keystore_dir"]).expanduser())
        output.parent.mkdir(parents=True, exist_ok=True)
        run(tools / "apksigner", "sign", "--ks", ks, "--ks-pass", f"file:{pw_file}",
            "--out", output, aligned)
        run(tools / "apksigner", "verify", output)
    idsig = output.with_name(output.name + ".idsig")
    if idsig.exists():
        idsig.unlink()
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=HERE / "config.json")
    parser.add_argument("--output")
    parser.add_argument("--server-url")
    args = parser.parse_args(argv)
    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    if args.output:
        cfg["output"] = args.output
    if args.server_url:
        cfg["server_url"] = args.server_url
    out = build(cfg)
    print(f"APK: {out} ({out.stat().st_size // 1024} KiB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
