#!/usr/bin/env python3
"""Gera o APK de alertas (Android), sem Gradle e sem AndroidX: aapt2, javac, d8, zipalign, apksigner.

Tudo o que é da demanda (URLs da central, tópicos, cor e SVGs dos ícones, saída, SDK) vem da config do
app: `instance/apps/alertas/config.json` (real, privada), ou o caminho em REDEMOINHO_ALERTAS_CONFIG, ou
--config. O modelo público, com placeholders, é `config.example.json` ao lado deste arquivo; sem config,
o build para e diz o que copiar. Os argumentos sobrepõem. Saída relativa (como `dist/alertas.apk`) conta a
partir da raiz do repo, nunca do diretório de onde o build roda. Não há segredo no repo: a chave de assinatura e o tópico
do ntfy.sh ficam em ~/.config/alerts-app/ (0700 o diretório, 0600 os arquivos), criados no primeiro
build se faltarem. Guarde-os: sem a chave, o APK novo não instala por cima do antigo.

Gera o ícone do app (o sino de `icon_svg`, adaptável), o da conta Redemoinho (a espiral de
`account_svg`, em `ic_account`) e o sino de notificação, além de Config.java com as URLs, o cliente
OAuth e o tópico.

Passo de aplicação: `make apks` (ou `python3 -I apps/alertas/build.py`). A config real já está em
`instance/apps/alertas/config.json`; para outro caminho, `REDEMOINHO_ALERTAS_CONFIG=...`.

Uso: build.py [--config CAMINHO] [--output CAMINHO] [--nas-url URL]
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

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent / "shared"))  # módulo comum, em apps/shared (build pode rodar com -I)
from brand_icon import OPTICAL_SCALE, brand_foreground  # noqa: E402
from android_theme import copy as copy_theme  # noqa: E402
from app_config import find as find_config, load as load_config  # noqa: E402

ANDROID = HERE / "android"
PACKAGE = "stream.redemoinho.alerts"
PKG_DIR = Path(*PACKAGE.split("."))
MIN_SDK = 29
TARGET_SDK = 35


def run(*cmd: str | Path, capture: bool = False) -> str:
    res = subprocess.run([str(c) for c in cmd], check=True, text=True,
                         stdout=subprocess.PIPE if capture else None)
    return res.stdout if capture else ""


def resolve_output(value: str) -> Path:
    """Caminho de saída: relativo conta da raiz do repo, não do cwd."""
    path = Path(value).expanduser()
    return path if path.is_absolute() else ROOT / path


def draw_bell(size: int, span: float, fg, bg=None, radius: float = 0.0) -> Image.Image:
    """Sino desenhado em supersample; span é a fração do lado que ele ocupa (centrado)."""
    s = size * 4
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if bg is not None:
        d.rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * radius), fill=bg)
    x0 = (1 - span) / 2
    k = s * span

    def p(u: float, v: float) -> tuple[float, float]:
        return (s * x0 + u * k, s * x0 + v * k)

    def box(u0, v0, u1, v1):
        return [*p(u0, v0), *p(u1, v1)]

    d.ellipse(box(0.46, 0.00, 0.54, 0.08), fill=fg)            # botão no topo
    d.ellipse(box(0.18, 0.06, 0.82, 0.66), fill=fg)            # cúpula
    d.polygon([p(0.18, 0.36), p(0.82, 0.36), p(0.92, 0.78), p(0.08, 0.78)], fill=fg)  # corpo
    d.rounded_rectangle(box(0.04, 0.74, 0.96, 0.84), radius=int(k * 0.05), fill=fg)   # aro
    d.ellipse(box(0.41, 0.84, 0.59, 1.00), fill=fg)            # badalo
    return im.resize((size, size), Image.LANCZOS)


def escape_xml(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("'", "\\'").replace('"', '\\"'))


def write_resources(res: Path, cfg: dict) -> None:
    (res / "values").mkdir(parents=True, exist_ok=True)
    (res / "values" / "strings.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
        f'    <string name="app_name">{escape_xml(cfg["app_name"])}</string>\n'
        '    <string name="account_label">Redemoinho</string>\n'  # nome da conta em Configurações > Contas
        f'    <color name="ic_bg">{cfg["icon_color"]}</color>\n</resources>\n',
        encoding="utf-8",
    )
    # Ícone adaptável: fundo navy da marca, o sino de `icon_svg` no tamanho óptico da tela de apps
    # (72 de 108) e dentro da zona segura (raio 33, que é máximo, não alvo).
    (res / "mipmap-xxxhdpi").mkdir(parents=True, exist_ok=True)
    brand_foreground(432, cfg["icon_svg"], scale=OPTICAL_SCALE).save(
        res / "mipmap-xxxhdpi" / "ic_launcher_fg.png", optimize=True
    )
    # Ícone da conta Redemoinho: a espiral de `account_svg`, sobre o navy, no tile inteiro (sem o
    # fator óptico: a conta não é ícone adaptativo). A conta é a identidade Redemoinho; o app é o
    # alerta (o `authenticator.xml` aponta para `ic_account`).
    account = brand_foreground(432, cfg["account_svg"])
    background = Image.new("RGBA", account.size, cfg["icon_color"])
    Image.alpha_composite(background, account).save(
        res / "mipmap-xxxhdpi" / "ic_account.png", optimize=True
    )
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
    # Ícone de notificação: branco sobre transparente (a barra de status pinta a cor).
    (res / "drawable-xxhdpi").mkdir(parents=True, exist_ok=True)
    draw_bell(72, 0.92, (255, 255, 255)).save(res / "drawable-xxhdpi" / "ic_stat_bell.png", optimize=True)


def ensure_private_dir(path: Path) -> None:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path, 0o700)


def ensure_topic(topic_file: Path) -> str:
    """Tópico aleatório do ntfy.sh (fora de ntfy.sh, ninguém adivinha). Criado uma vez, 0600."""
    ensure_private_dir(topic_file.parent)
    if not topic_file.exists():
        fd = os.open(topic_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write("alerts-" + secrets.token_hex(16) + "\n")
        print(f"tópico novo em {topic_file} (fora do repo)")
    os.chmod(topic_file, 0o600)
    topic = topic_file.read_text(encoding="utf-8").strip()
    if not topic.replace("-", "").replace("_", "").isalnum():
        sys.exit(f"tópico inválido em {topic_file}: só letras, números, - e _")
    return topic


def ensure_keystore(keystore_dir: Path) -> tuple[Path, str]:
    ensure_private_dir(keystore_dir)
    ks = keystore_dir / "release.keystore"
    pw_file = keystore_dir / "keystore.pass"
    if not ks.exists():
        password = secrets.token_urlsafe(24)
        fd = os.open(pw_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(password)
        run("keytool", "-genkeypair", "-keystore", ks, "-storetype", "PKCS12", "-alias", "alerts",
            "-keyalg", "EC", "-groupname", "secp256r1", "-validity", "36500",
            "-dname", "CN=alerts-app", "-storepass:file", pw_file)
        os.chmod(ks, 0o600)
        print(f"chave nova em {ks} (guarde: sem ela não dá para atualizar o app)")
    return ks, str(pw_file)


def write_config_class(src: Path, cfg: dict, topic: str) -> None:
    nas = cfg["nas_url"].rstrip("/")
    auth = cfg["auth_url"].rstrip("/")
    oauth = cfg["oauth"]
    lines = [
        f"package {PACKAGE};",
        "",
        "/** Gerado por build.py a partir de config.json e do tópico em ~/.config/alerts-app/. */",
        "final class Config {",
        f"    static final String NAS_URL = {json.dumps(nas)};",
        f"    static final String NAS_HOST = {json.dumps(urlparse(nas).hostname)};",
        f"    static final String AUTH_BASE = {json.dumps(auth)};",
        f"    static final String AUTH_HOST = {json.dumps(urlparse(auth).hostname)};",
        f"    static final String OAUTH_CLIENT_ID = {json.dumps(oauth['client_id'])};",
        f"    static final String OAUTH_REDIRECT_URI = {json.dumps(oauth['redirect_uri'])};",
        f"    static final String OAUTH_SCOPE = {json.dumps(oauth['scope'])};",
        "    static final String[] OAUTH_AUDIENCES = {"
        + ", ".join(json.dumps(a) for a in oauth["audience"]) + "};",
        f"    static final String METRICS_URL = {json.dumps(cfg['metrics_url'].rstrip('/'))};",
        f"    static final String[] MACHINE_ORDER = {{{', '.join(json.dumps(n) for n in cfg['machine_order'])}}};",
        f"    static final String NAS_TOPICS = {json.dumps(cfg['nas_topics'])};",
        f"    static final String HEARTBEAT_TOPIC = {json.dumps(cfg['heartbeat_topic'])};",
        f"    static final String PUBLIC_URL = {json.dumps(cfg['public_url'].rstrip('/'))};",
        f"    static final String PUBLIC_TOPIC = {json.dumps(topic)};",
        "",
        "    private Config() {}",
        "}",
        "",
    ]
    (src / PKG_DIR).mkdir(parents=True, exist_ok=True)
    (src / PKG_DIR / "Config.java").write_text("\n".join(lines), encoding="utf-8")


def build(cfg: dict, nas_url: str | None) -> Path:
    if nas_url:
        cfg["nas_url"] = nas_url
    sdk = Path(cfg["sdk_dir"])
    tools = sdk / "build-tools" / cfg["build_tools"]
    android_jar = sdk / "platforms" / cfg["platform"] / "android.jar"
    for needed in (tools / "aapt2", tools / "d8", tools / "zipalign", tools / "apksigner", android_jar):
        if not needed.exists():
            sys.exit(f"falta {needed} (confira sdk_dir, build_tools e platform no config.json)")
    keystore_dir = Path(cfg["keystore_dir"]).expanduser()
    topic = ensure_topic(Path(cfg["topic_file"]).expanduser())
    output = resolve_output(cfg["output"])
    version_code = int(time.time() // 60)  # minutos desde 1970: sempre cresce, cabe em int32

    with tempfile.TemporaryDirectory(prefix="alerts-app-") as tmp_name:
        tmp = Path(tmp_name)
        res = tmp / "res"
        write_resources(res, cfg)
        if (ANDROID / "res").is_dir():
            shutil.copytree(ANDROID / "res", res, dirs_exist_ok=True)  # xml/ (o autenticador da conta)
        src = tmp / "src"
        shutil.copytree(ANDROID / "src", src)
        copy_theme(res, src)  # Luna.java + values/colors.xml (escuro) gerados por brand/theme/make_theme.py
        write_config_class(src, cfg, topic)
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
    parser.add_argument("--nas-url")
    args = parser.parse_args(argv)
    cfg = load_config(find_config("alertas", args.config))
    if args.output:
        cfg["output"] = args.output
    out = build(cfg, args.nas_url)
    print(f"APK: {out} ({out.stat().st_size // 1024} KiB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
