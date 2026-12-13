#!/usr/bin/env python3
"""redemoinho teach: live teaching recorder for the Autonomia Tecnológica channel.

Modes (global Sway shortcuts, installed by install.sh):
  Ctrl+1  câmera em tela cheia
  Ctrl+2  desenho, com a câmera média no canto inferior direito
  Ctrl+3  motor de mídias (slides à mão, sem câmera)
  Ctrl+4  vinheta, sozinha; depois volta para a câmera
  Ctrl+5  desktop (a tela inteira do monitor da lousa)
  Ctrl+6  pausa
  Ctrl+Enter        inicia/para gravação
  Ctrl+Shift+Enter  pausa/retoma gravação
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from teach import config
from teach import ui
from teach.ui import t

ROOT = Path(__file__).resolve().parents[1]


def http_json(url: str, payload: dict | None = None) -> dict:
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode("utf-8"))
            message = body.get("error", str(exc))
        except Exception:
            message = str(exc)
        raise RuntimeError(message) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"servidor do redemoinho teach não respondeu: {exc.reason}") from exc


def server_state() -> dict | None:
    state = config.read_state()
    if not state:
        return None
    pid = int(state.get("pid", 0))
    if pid > 0:
        try:
            os.kill(pid, 0)
        except OSError:
            config.clear_state()
            return None
    return state


def api(path: str, payload: dict | None = None) -> dict:
    state = server_state()
    if not state:
        raise RuntimeError("redemoinho teach não está rodando; use `redemoinho teach start`")
    return http_json(f"http://127.0.0.1:{state['port']}{path}", payload)


def show(result: dict) -> None:
    """Machine output (JSON) when piped, so scripts keep working; nothing else is printed here."""
    print(json.dumps(result, ensure_ascii=False, indent=2))


def _lesson_arg(args: argparse.Namespace) -> str | None:
    """The lesson named on the command line, checked before anything starts (no typo folders)."""
    name = getattr(args, "lesson", None)
    config.resolve_lesson(name)  # raises ValueError with the list of lessons
    return name


def _start_summary(result: dict) -> None:
    lesson = result.get("lesson") or ""
    say = ui.say
    say(ui.ok(f"{ui.paint('brand', 'redemoinho teach')} {t('start.ready')}"))
    say(ui.row(t("start.lesson"), lesson, style="brand"))
    say(ui.row(t("start.folder"), str(config.record_dir(lesson)), style="link"))
    say()
    say(ui.muted(f"  {t('start.keys')}"))
    say(ui.muted(f"  {t('start.record')}"))


def cmd_start(args: argparse.Namespace) -> int:
    lesson = _lesson_arg(args)
    state = server_state()
    if not state:
        config.ensure_dirs()
        config.CACHE.mkdir(parents=True, exist_ok=True)
        with config.SERVER_LOG.open("ab") as log:
            subprocess.Popen(
                [sys.executable, "-m", "teach", "serve"],
                cwd=str(ROOT),
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        for _ in range(80):
            if server_state():
                break
            time.sleep(0.1)
        if not server_state():
            raise RuntimeError(f"servidor não subiu; veja {config.SERVER_LOG}")
    result = api("/api/start", {"lesson": lesson})
    if ui.interactive():
        _start_summary(result)
    else:
        show(result)
    return 0


def cmd_stop(_args: argparse.Namespace) -> int:
    state = server_state()
    if not state:
        ui.say(ui.muted(t("stop.not_running")))
        return 0
    try:
        api("/api/stop", {})
    except RuntimeError as exc:
        ui.say_warn(str(exc))
    pid = int(state.get("pid", 0))
    if pid > 0:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    for _ in range(30):
        if not server_state():
            break
        time.sleep(0.1)
    config.clear_state()
    ui.say(ui.ok(t("stop.done")))
    return 0


def cmd_status(_args: argparse.Namespace) -> int:
    state = server_state()
    if not state:
        if ui.interactive():
            ui.say(ui.muted(t("status.stopped")))
        else:
            print("parado")
        return 0
    data = api("/api/state")
    record = api("/api/record", {"action": "status"})
    if not ui.interactive():
        show({"state": data, "record": record})
        return 0
    lesson = data.get("lesson") or ""
    recording = (
        t("status.rec_paused") if record.get("paused")
        else t("status.rec_on") if record.get("active")
        else t("status.rec_off")
    )
    style = "warn" if record.get("paused") else "error" if record.get("active") else "muted"
    say = ui.say
    say(ui.ok(f"{ui.paint('brand', 'redemoinho teach')} {t('status.running')}"))
    say(ui.row(t("status.lesson"), lesson, style="brand"))
    say(ui.row(t("status.mode"), str(data.get("mode", ""))))
    if data.get("media"):
        say(ui.row(t("status.media"), str(data["media"])))
    say(ui.row(t("status.recording"), recording, style=style))
    if lesson:
        say(ui.row(t("status.folder"), str(config.record_dir(lesson)), style="link"))
    return 0


def cmd_scene(args: argparse.Namespace) -> int:
    result = api("/api/scene", {"n": str(args.number)})
    if ui.interactive():
        ui.say(f"{ui.paint('command', str(args.number))}  {t('key.' + str(args.number))}")
    else:
        show(result)
    return 0


def cmd_record(args: argparse.Namespace) -> int:
    result = api("/api/record", {"action": args.action})
    if ui.interactive():
        ui.say(ui.ok(f"{t('status.recording')}: {args.action}"))
    else:
        show(result)
    return 0


def cmd_pool(args: argparse.Namespace) -> int:
    if args.action == "list":
        data = api("/api/pool")
        for item in data.get("items", []):
            print(f"{item['kind']:5} {item['name']}")
        return 0
    if args.action == "open":
        print(json.dumps(api("/api/scene", {"n": "3"}), ensure_ascii=False, indent=2))
        return 0
    raise RuntimeError("ação inválida; use list ou open")


def cmd_media(args: argparse.Namespace) -> int:
    print(json.dumps(api("/api/select", {"name": args.name}), ensure_ascii=False, indent=2))
    return 0


def check_layout(cfg: dict, problems: list[str]) -> str | None:
    """Compare the running OBS scene "Program" with the expected layers (GetSceneItemList)."""
    from teach import layout
    from teach.obs_client import Obs, ObsError, port_open

    obs_cfg = cfg["obs"]
    if not port_open(obs_cfg["host"], int(obs_cfg["port"])):
        return "OBS fechado; layout of scene Program not checked"
    obs = Obs(obs_cfg)
    try:
        items = obs.scene_items(layout.PROGRAM)
    except ObsError as exc:
        problems.append(f"cena {layout.PROGRAM} não lida no OBS: {exc}")
        return None
    finally:
        obs.close()
    names = [item["name"] for item in items]
    if names != layout.PROGRAM_ITEMS:
        problems.append(
            f"cena {layout.PROGRAM}: camadas {names}, esperado {layout.PROGRAM_ITEMS}; "
            "feche o OBS e rode `redemoinho teach install`"
        )
    for item in items:
        if item["name"] != layout.CAMERA_SCENE and not item["enabled"]:
            problems.append(f"cena {layout.PROGRAM}: {item['name']} está desabilitado")
    return None


def cmd_doctor(_args: argparse.Namespace) -> int:
    cfg = config.load()
    problems = []
    warnings = []

    for binary in ("obs", "chromium", "swaymsg"):
        if not shutil.which(binary):
            problems.append(f"{binary} não encontrado no PATH")

    ws_config = Path.home() / ".config" / "obs-studio" / "plugin_config" / "obs-websocket" / "config.json"
    if not ws_config.exists():
        problems.append("config do OBS WebSocket não existe; rode `redemoinho teach install`")
    else:
        try:
            ws = json.loads(ws_config.read_text(encoding="utf-8"))
            if not ws.get("server_enabled"):
                problems.append("OBS WebSocket está desligado; rode `redemoinho teach install`")
        except Exception as exc:
            problems.append(f"config do OBS WebSocket inválido: {exc}")

    obs_config = Path.home() / ".config" / "obs-studio"
    if not (obs_config / "basic" / "scenes" / "teach-helper.json").exists():
        problems.append("coleção teach-helper não instalada")
    if not (obs_config / "basic" / "profiles" / "teach-helper" / "basic.ini").exists():
        problems.append("perfil teach-helper não instalado")

    for name in ("camera-off.png", "pause.png", "at-logo-dark.png"):
        if not (ROOT / "assets" / name).exists():
            problems.append(f"asset ausente: {name}")
    if not (ROOT / "assets" / "fonts" / "Quicksand.ttf").exists():
        problems.append("asset ausente: fonts/Quicksand.ttf")

    if not list(Path("/dev").glob("video*")):
        warnings.append("nenhuma câmera/captura em /dev/video*; Ctrl+1 mostra o aviso")
    if not (Path.home() / ".config" / "sway" / "config.d" / "teach-helper.conf").exists():
        warnings.append("atalhos do Sway ainda não instalados; rode `redemoinho teach install`")
    if not config.pool_dir(cfg).exists():
        warnings.append(f"pool de mídia não existe: {config.pool_dir(cfg)}")
    layout_note = check_layout(cfg, problems)
    if layout_note:
        warnings.append(layout_note)

    ui.say(ui.heading(t("doctor.title")))
    for item in problems:
        ui.say(ui.fail(item))
    for item in warnings:
        ui.say(ui.warn(item))
    if not problems:
        ui.say(ui.ok(t("doctor.ok")))
    return 1 if problems else 0


def cmd_install(_args: argparse.Namespace) -> int:
    script = ROOT / "install.sh"
    if not script.exists():
        raise RuntimeError(f"install.sh não encontrado: {script}")
    return subprocess.run([str(script)], check=False).returncode


def cmd_lessons(_args: argparse.Namespace) -> int:
    """Lists the lessons, the last one opened first. Piped it is `folder TAB title`, for completion."""
    try:
        last = config.LESSON_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        last = ""
    rows = config.lesson_titles()
    rows.sort(key=lambda row: row[0] != last)
    if not ui.interactive():
        for slug, title in rows:
            print(f"{slug}\t{title}")
        return 0
    if not rows:
        ui.say(ui.muted(t("lessons.empty")))
        return 0
    width = max(len(slug) for slug, _ in rows)
    ui.say(ui.heading(f"  {t('lessons.head_folder').ljust(width)}  {t('lessons.head_title')}"))
    for slug, title in rows:
        mark = f"  {ui.muted('← ' + t('lessons.last'))}" if slug == last else ""
        ui.say(f"  {ui.command(slug.ljust(width))}  {title}{mark}")
    return 0


def cmd_lesson(args: argparse.Namespace) -> int:
    from teach import script as script_doc

    return script_doc.cmd_lesson_new(args)


def cmd_script(args: argparse.Namespace) -> int:
    from teach import script as script_doc

    return script_doc.main(args)


def render_name(suffix: str, ext: str, now: datetime | None = None) -> str:
    """`<data> <hora> <sufixo>.<ext>`: ordena a pasta de renders e o último é o mais recente."""
    return f"{(now or datetime.now()).strftime('%Y-%m-%d %H-%M-%S')} {suffix}.{ext}"


def cmd_polish(args: argparse.Namespace) -> int:
    """Edits a recording: opening vignette, stabilization, short pauses, loud voice (post/polish.py)."""
    slug = args.lesson or (config.LESSON_FILE.read_text(encoding="utf-8").strip() if config.LESSON_FILE.exists() else "")
    folder = config.record_dir(slug)
    takes = sorted((p for p in folder.glob("*.mp4") if not p.stem.endswith((" editado", " preview"))),
                   key=lambda p: p.stat().st_mtime)
    if not slug or not takes:
        ui.say_error(t("polish.no_takes", folder=folder))
        return 1
    if args.take and Path(args.take).is_file():
        take = Path(args.take)
    elif args.take:
        by_name = [p for p in takes if args.take in p.name]
        if not by_name:
            ui.say_error(t("polish.no_take", take=args.take))
            return 1
        take = by_name[-1]
    else:
        take = max(takes, key=lambda p: p.stat().st_size)  # the long one; --take picks another
    suffix = "preview" if args.preview else "projeto" if args.project else "editado"
    ext = "kdenlive" if args.project else "mp4"
    out_dir = config.render_dir(slug)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / render_name(suffix, ext)
    cmd = [sys.executable, "-I", str(ROOT / "post" / "polish.py"), str(take), str(out), "--start", str(args.start)]
    for flag in ("preview", "project", "no_stabilize", "no_vignette"):
        if getattr(args, flag):
            cmd.append("--" + flag.replace("_", "-"))
    ui.say(t("polish.running", take=take.name, out=out.name))
    code = subprocess.run(cmd, check=False).returncode
    if code == 0:
        ui.say(t("polish.done", out=out))
    return code


def cmd_subtitles(args: argparse.Namespace) -> int:
    """Transcribes the latest render into a pt-BR SRT (faster-whisper) and checks it."""
    module = str(ROOT / "post" / "subtitles.py")
    if args.check:
        return subprocess.run([sys.executable, "-I", module, "check", args.check],
                              check=False).returncode
    slug = config.resolve_lesson(args.lesson) if args.lesson else config.resolve_lesson(None)
    if args.video:
        video = Path(args.video)
    else:
        renders = sorted(config.render_dir(slug).glob("* editado.mp4"),
                         key=lambda path: path.stat().st_mtime)
        if not renders:
            ui.say_error(t("subtitles.no_video", folder=config.render_dir(slug)))
            return 1
        video = renders[-1]
    out = Path(args.out) if args.out else config.scripts_dir() / slug / f"{slug}.pt-BR.srt"
    words = config.CACHE / "subtitles" / f"{slug}.words.json"
    cmd = [sys.executable, "-I", module, "make", str(video), str(out),
           "--words", str(words),
           "--python", args.python or config.whisper_python(),
           "--model", args.model or str(config.whisper_model())]
    if args.refresh:
        cmd.append("--refresh")
    ui.say(t("subtitles.running", video=video.name, out=out.name))
    return subprocess.run(cmd, check=False).returncode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="redemoinho teach",
        description="Gravação de aula ao vivo com OBS, câmera, desenho e pool de mídia.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("start", help=t("cmd.start"))
    p.add_argument("lesson", nargs="?", metavar="aula", help=t("arg.lesson"))
    p.set_defaults(func=cmd_start)
    p = sub.add_parser("stop", help=t("cmd.stop"))
    p.set_defaults(func=cmd_stop)
    p = sub.add_parser("status", help=t("cmd.status"))
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("scene", help=t("cmd.scene"))
    p.add_argument("number", type=int, choices=range(1, 7))
    p.set_defaults(func=cmd_scene)

    p = sub.add_parser("record", help=t("cmd.record"))
    p.add_argument(
        "action",
        choices=["start", "stop", "toggle", "pause", "resume", "toggle_pause", "status"],
    )
    p.set_defaults(func=cmd_record)

    p = sub.add_parser("pool", help=t("cmd.pool"))
    p.add_argument("action", nargs="?", default="open", choices=["list", "open"])
    p.set_defaults(func=cmd_pool)

    p = sub.add_parser("media", help=t("cmd.media"))
    p.add_argument("name")
    p.set_defaults(func=cmd_media)

    p = sub.add_parser("lessons", help=t("cmd.lessons"))
    p.set_defaults(func=cmd_lessons)

    p = sub.add_parser("lesson", help=t("cmd.lesson"))
    p.add_argument("action", choices=["new"])
    p.add_argument("title", help=t("arg.title"))
    p.add_argument("--slug", help=t("arg.slug"))
    p.add_argument("-d", "--description", help=t("arg.description"))
    p.set_defaults(func=cmd_lesson)

    p = sub.add_parser("script", help=t("cmd.script"))
    p.set_defaults(func=cmd_script)
    p.add_argument(
        "action",
        nargs="?",
        default="harness",
        choices=["harness", "new", "check", "print", "open"],
    )
    p.add_argument("path", nargs="?")
    p.add_argument("--study", action="store_true", help="print/open do guia de estudo (study.md)")

    p = sub.add_parser("polish", help=t("cmd.polish"))
    p.add_argument("lesson", nargs="?", metavar="aula", help=t("arg.polish_lesson"))
    p.add_argument("--take", help=t("arg.take"))
    p.add_argument("--start", type=float, default=0.0, help=t("arg.start"))
    p.add_argument("--preview", action="store_true", help=t("arg.preview"))
    p.add_argument("--project", action="store_true", help=t("arg.project"))
    p.add_argument("--no-stabilize", action="store_true", help=t("arg.no_stabilize"))
    p.add_argument("--no-vignette", action="store_true", help=t("arg.no_vignette"))
    p.set_defaults(func=cmd_polish)

    p = sub.add_parser("subtitles", help=t("cmd.subtitles"))
    p.add_argument("lesson", nargs="?", metavar="aula", help=t("arg.subtitle_lesson"))
    p.add_argument("--video", help=t("arg.subtitle_video"))
    p.add_argument("--out", help=t("arg.subtitle_out"))
    p.add_argument("--check", help=t("arg.subtitle_check"))
    p.add_argument("--refresh", action="store_true", help=t("arg.subtitle_refresh"))
    p.add_argument("--python", help=t("arg.subtitle_python"))
    p.add_argument("--model", help=t("arg.subtitle_model"))
    p.set_defaults(func=cmd_subtitles)

    p = sub.add_parser("doctor", help=t("cmd.doctor"))
    p.set_defaults(func=cmd_doctor)
    p = sub.add_parser("install", help=t("cmd.install"))
    p.set_defaults(func=cmd_install)

    p = sub.add_parser("serve", help=argparse.SUPPRESS)
    p.set_defaults(func=lambda _args: _serve())

    return parser


def _serve() -> int:
    from teach import server

    server.serve()
    return 0


def main(ctx=None, argv: list[str] | None = None) -> int:
    """`redemoinho teach ...` (the CLI passes `ctx` and the arguments) or `python -m teach ...`.

    The banner and the help of `redemoinho teach` (with or without `--help`) are drawn by the CLI
    from `redemoinho-extension.json`; this module keeps no help text of its own."""
    argv = sys.argv[1:] if argv is None else list(argv)
    parser = build_parser()
    if not argv:
        parser.print_help()
        return 0
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (RuntimeError, ValueError) as exc:
        ui.say_error(f"{t('error.prefix')}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
