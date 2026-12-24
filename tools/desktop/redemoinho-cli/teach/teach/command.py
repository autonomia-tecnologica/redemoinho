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

ROOT = Path(__file__).resolve().parents[1]


def http_json(url: str, payload: dict | None = None) -> dict:
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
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


def interactive() -> bool:
    return sys.stdout.isatty()


def show(result: dict) -> None:
    """Machine output (JSON) when piped, so scripts keep working; nothing else is printed here."""
    print(json.dumps(result, ensure_ascii=False, indent=2))


def _lesson_arg(args: argparse.Namespace) -> str | None:
    """The lesson named on the command line, checked before anything starts (no typo folders)."""
    name = getattr(args, "lesson", None)
    config.resolve_lesson(name)  # raises ValueError with the list of lessons
    return name


def _start_summary(ctx, result: dict) -> None:
    lesson = result.get("lesson") or ""
    out, theme, t = ctx.out, ctx.theme, ctx.t
    out.ok(f"{theme.paint('brand', 'redemoinho teach')} {t('start.ready')}")
    out.row(t("start.lesson"), lesson, style="brand")
    out.row(t("start.folder"), str(config.record_dir(lesson)), style="link")
    out.say()
    out.say(theme.paint("muted", f"  {t('start.keys')}"))
    out.say(theme.paint("muted", f"  {t('start.record')}"))


def cmd_start(ctx, args: argparse.Namespace) -> int:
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
    if interactive():
        _start_summary(ctx, result)
    else:
        show(result)
    return 0


def cmd_stop(ctx, _args: argparse.Namespace) -> int:
    state = server_state()
    if not state:
        ctx.out.say(ctx.theme.paint("muted", ctx.t("stop.not_running")))
        return 0
    try:
        api("/api/stop", {})
    except RuntimeError as exc:
        ctx.out.warn(str(exc))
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
    ctx.out.ok(ctx.t("stop.done"))
    return 0


def cmd_status(ctx, _args: argparse.Namespace) -> int:
    out, theme, t = ctx.out, ctx.theme, ctx.t
    state = server_state()
    if not state:
        if interactive():
            out.say(theme.paint("muted", t("status.stopped")))
        else:
            print(t("status.stopped"))
        return 0
    data = api("/api/state")
    record = api("/api/record", {"action": "status"})
    if not interactive():
        show({"state": data, "record": record})
        return 0
    lesson = data.get("lesson") or ""
    recording = (
        t("status.rec_paused") if record.get("paused")
        else t("status.rec_on") if record.get("active")
        else t("status.rec_off")
    )
    style = "warn" if record.get("paused") else "error" if record.get("active") else "muted"
    out.ok(f"{theme.paint('brand', 'redemoinho teach')} {t('status.running')}")
    out.row(t("status.lesson"), lesson, style="brand")
    out.row(t("status.mode"), str(data.get("mode", "")))
    if data.get("media"):
        out.row(t("status.media"), str(data["media"]))
    out.row(t("status.recording"), recording, style=style)
    if lesson:
        out.row(t("status.folder"), str(config.record_dir(lesson)), style="link")
    return 0


def cmd_scene(ctx, args: argparse.Namespace) -> int:
    result = api("/api/scene", {"n": str(args.number)})
    if interactive():
        ctx.out.say(f"{ctx.theme.paint('command', str(args.number))}  {ctx.t('key.' + str(args.number))}")
    else:
        show(result)
    return 0


def cmd_record(ctx, args: argparse.Namespace) -> int:
    result = api("/api/record", {"action": args.action})
    if interactive():
        ctx.out.ok(f"{ctx.t('status.recording')}: {args.action}")
    else:
        show(result)
    return 0


def cmd_pool(ctx, args: argparse.Namespace) -> int:
    if args.action == "list":
        data = api("/api/pool")
        for item in data.get("items", []):
            print(f"{item['kind']:5} {item['name']}")
        return 0
    if args.action == "open":
        print(json.dumps(api("/api/scene", {"n": "3"}), ensure_ascii=False, indent=2))
        return 0
    raise RuntimeError("ação inválida; use list ou open")


def cmd_media(ctx, args: argparse.Namespace) -> int:
    print(json.dumps(api("/api/select", {"name": args.name}), ensure_ascii=False, indent=2))
    return 0


def check_layout(cfg: dict, problems: list[str], t) -> str | None:
    """Compare the running OBS scene "Program" with the expected layers (GetSceneItemList)."""
    from teach import layout
    from teach.obs_client import Obs, ObsError, port_open

    obs_cfg = cfg["obs"]
    if not port_open(obs_cfg["host"], int(obs_cfg["port"])):
        return t("doctor.obs_closed", scene=layout.PROGRAM)
    obs = Obs(obs_cfg)
    try:
        items = obs.scene_items(layout.PROGRAM)
    except ObsError as exc:
        problems.append(t("doctor.scene_unread", scene=layout.PROGRAM, reason=str(exc)))
        return None
    finally:
        obs.close()
    names = [item["name"] for item in items]
    if names != layout.PROGRAM_ITEMS:
        problems.append(
            t("doctor.scene_layers", scene=layout.PROGRAM, found=names, expected=layout.PROGRAM_ITEMS)
        )
    for item in items:
        if item["name"] not in (layout.CAMERA_SCENE, layout.DESKTOP) and not item["enabled"]:
            problems.append(t("doctor.scene_disabled", scene=layout.PROGRAM, item=item["name"]))
    return None


def check_camera(cfg: dict, problems: list[str], t) -> None:
    """The device can exist and still not deliver frames (HDMI off, USB stall). OBS knows."""
    from teach import layout
    from teach.obs_client import Obs, ObsError, port_open

    obs_cfg = cfg["obs"]
    if not port_open(obs_cfg["host"], int(obs_cfg["port"])):
        return
    try:
        obs = Obs(obs_cfg)
    except ObsError:
        return
    try:
        active = obs.source_active(layout.CAMERA_SOURCE)
    except ObsError:
        active = None
    finally:
        obs.close()
    if active is False:
        problems.append(t("doctor.camera_stalled", source=layout.CAMERA_SOURCE))


def cmd_doctor(ctx, _args: argparse.Namespace) -> int:
    t = ctx.t
    cfg = config.load()
    problems = []
    warnings = []

    for binary in ("obs", "chromium", "swaymsg"):
        if not shutil.which(binary):
            problems.append(t("doctor.no_binary", binary=binary))

    ws_config = Path.home() / ".config" / "obs-studio" / "plugin_config" / "obs-websocket" / "config.json"
    if not ws_config.exists():
        problems.append(t("doctor.ws_missing"))
    else:
        try:
            ws = json.loads(ws_config.read_text(encoding="utf-8"))
            if not ws.get("server_enabled"):
                problems.append(t("doctor.ws_disabled"))
        except Exception as exc:
            problems.append(t("doctor.ws_invalid", reason=str(exc)))

    obs_config = Path.home() / ".config" / "obs-studio"
    if not (obs_config / "basic" / "scenes" / "teach-helper.json").exists():
        problems.append(t("doctor.no_collection"))
    if not (obs_config / "basic" / "profiles" / "teach-helper" / "basic.ini").exists():
        problems.append(t("doctor.no_profile"))

    for name in ("camera-off.png", "pause.png", "at-logo-dark.png", "fonts/Quicksand.ttf"):
        if not (ROOT / "assets" / name).exists():
            problems.append(t("doctor.no_asset", name=name))

    if not list(Path("/dev").glob("video*")):
        warnings.append(t("doctor.no_camera"))
    if not (Path.home() / ".config" / "sway" / "config.d" / "teach-helper.conf").exists():
        warnings.append(t("doctor.no_shortcuts"))
    if not config.pool_dir(cfg).exists():
        warnings.append(t("doctor.no_pool", path=config.pool_dir(cfg)))
    layout_note = check_layout(cfg, problems, t)
    if layout_note:
        warnings.append(layout_note)
    check_camera(cfg, problems, t)

    ctx.out.heading(t("doctor.title"))
    for item in problems:
        ctx.out.error(item)
    for item in warnings:
        ctx.out.warn(item)
    if not problems:
        ctx.out.ok(t("doctor.ok"))
    return 1 if problems else 0


def cmd_list(ctx, _args: argparse.Namespace) -> int:
    """Lists the lessons, the last one opened first. Piped it is `folder TAB title`, for completion."""
    try:
        last = config.LESSON_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        last = ""
    rows = config.lesson_titles()
    rows.sort(key=lambda row: row[0] != last)
    if not interactive():
        for slug, title in rows:
            print(f"{slug}\t{title}")
        return 0
    if not rows:
        ctx.out.say(ctx.theme.paint("muted", ctx.t("lessons.empty")))
        return 0
    width = max(len(slug) for slug, _ in rows)
    ctx.out.heading(f"  {ctx.t('lessons.head_folder').ljust(width)}  {ctx.t('lessons.head_title')}")
    for slug, title in rows:
        mark = f"  {ctx.theme.paint('muted', '← ' + ctx.t('lessons.last'))}" if slug == last else ""
        ctx.out.say(f"  {ctx.theme.paint('command', slug.ljust(width))}  {title}{mark}")
    return 0


def cmd_new(ctx, args: argparse.Namespace) -> int:
    from teach import script as script_doc

    return script_doc.cmd_lesson_new(ctx, args)


def cmd_script(ctx, args: argparse.Namespace) -> int:
    from teach import script as script_doc

    return script_doc.main(args)


def render_name(suffix: str, ext: str, now: datetime | None = None) -> str:
    """`<data> <time> <suffix>.<ext>`: ordena a pasta de renders e o último é o mais recente."""
    return f"{(now or datetime.now()).strftime('%Y-%m-%d %H-%M-%S')} {suffix}.{ext}"


def cmd_polish(ctx, args: argparse.Namespace) -> int:
    """Edits a recording: opening vignette, stabilization, short pauses, loud voice (post/polish.py)."""
    slug = config.resolve_lesson(args.lesson)
    folder = config.record_dir(slug)
    takes = sorted((p for p in folder.glob("*.mp4") if not p.stem.endswith((" editado", " preview"))),
                   key=lambda p: p.stat().st_mtime)
    if not takes:
        ctx.out.error(ctx.t("polish.no_takes", folder=folder))
        return 1
    if args.take and Path(args.take).is_file():
        take = Path(args.take)
    elif args.take:
        by_name = [p for p in takes if args.take in p.name]
        if not by_name:
            ctx.out.error(ctx.t("polish.no_take", take=args.take))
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
    ctx.out.say(ctx.t("polish.running", take=take.name, out=out.name))
    code = subprocess.run(cmd, check=False).returncode
    if code == 0:
        ctx.out.say(ctx.t("polish.done", out=out))
    return code


def cmd_edit(ctx, args: argparse.Namespace) -> int:
    """Um pedido de edição: entrega o projeto do Kdenlive e solta o whisper em paralelo."""
    slug = config.resolve_lesson(args.lesson)
    folder = config.record_dir(slug)
    takes = sorted((p for p in folder.glob("*.mp4") if not p.stem.endswith((" editado", " preview"))),
                   key=lambda p: p.stat().st_mtime)
    if not takes:
        ctx.out.error(ctx.t("polish.no_takes", folder=folder))
        return 1
    take = max(takes, key=lambda p: p.stat().st_size)
    out_dir = config.output_dir() / slug / "edicao"
    out_dir.mkdir(parents=True, exist_ok=True)
    project = out_dir / f"{slug}-previa.kdenlive"
    words = config.CACHE / "subtitles" / f"{slug}.words.json"
    words.parent.mkdir(parents=True, exist_ok=True)
    polish = [sys.executable, "-I", str(ROOT / "post" / "polish.py"), str(take), str(project),
              "--project", "--pause-min", "1.0", "--pause-keep", "0.5", "--words", str(words)]
    cuts = config.scripts_dir() / slug / "cortes.json"  # repetições marcadas na revisão da aula
    if cuts.is_file():
        polish += ["--cuts", str(cuts)]
    whisper = [sys.executable, "-I", str(ROOT / "post" / "subtitles.py"), "transcribe", str(take),
               str(words), "--python", config.whisper_python(),
               "--model", str(config.whisper_model())]
    if args.project_only:
        if not words.is_file():
            ctx.out.say(ctx.t("subtitles.running", video=take.name, out=words.name))
            if subprocess.run(whisper, check=False).returncode:
                return 1
        code = subprocess.run(polish, check=False).returncode
        if code == 0:
            ctx.out.say(ctx.t("polish.done", out=project))
        return code
    ctx.out.say(ctx.t("polish.running", take=take.name, out=project.name))
    ctx.out.say(ctx.t("subtitles.running", video=take.name, out=words.name))
    # o corte usa as palavras: o projeto só sai depois que o whisper escreve a transcrição
    code = subprocess.run(whisper, check=False).returncode
    if code:
        return code
    code = subprocess.run(polish, check=False).returncode
    if code == 0:
        ctx.out.ok(ctx.t("polish.done", out=project))
    return code


def cmd_subtitles(ctx, args: argparse.Namespace) -> int:
    """Transcribes the latest render into a pt-BR SRT (faster-whisper) and checks it."""
    module = str(ROOT / "post" / "subtitles.py")
    if args.check:
        return subprocess.run([sys.executable, "-I", module, "check", args.check],
                              check=False).returncode
    slug = config.resolve_lesson(args.lesson)
    if args.video:
        video = Path(args.video)
    else:
        renders = sorted(config.render_dir(slug).glob("* editado.mp4"),
                         key=lambda path: path.stat().st_mtime)
        if not renders:
            ctx.out.error(ctx.t("subtitles.no_video", folder=config.render_dir(slug)))
            return 1
        video = renders[-1]
    out = Path(args.out) if args.out else config.scripts_dir() / slug / f"{slug}.pt-BR.srt"
    # as palavras do render ficam à parte das do take (`edit`): os tempos são outros
    words = config.CACHE / "subtitles" / f"{slug}.render.words.json"
    cmd = [sys.executable, "-I", module, "make", str(video), str(out),
           "--words", str(words),
           "--python", args.python or config.whisper_python(),
           "--model", args.model or str(config.whisper_model())]
    if args.refresh:
        cmd.append("--refresh")
    ctx.out.say(ctx.t("subtitles.running", video=video.name, out=out.name))
    return subprocess.run(cmd, check=False).returncode


def cmd_final(ctx, args: argparse.Namespace) -> int:
    """Render final com o kit de publicação (post/final.py)."""
    cmd = [sys.executable, str(ROOT / "post" / "final.py"), args.lesson]
    return subprocess.run(cmd + (["--check"] if args.check else []), check=False).returncode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="redemoinho teach")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("start")
    p.add_argument("lesson", nargs="?", metavar="lesson")
    p.set_defaults(func=cmd_start)
    p = sub.add_parser("stop")
    p.set_defaults(func=cmd_stop)
    p = sub.add_parser("status")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("scene")
    p.add_argument("number", type=int, choices=range(1, 7))
    p.set_defaults(func=cmd_scene)

    p = sub.add_parser("record")
    p.add_argument(
        "action",
        choices=["start", "stop", "toggle", "pause", "resume", "toggle_pause", "status"],
    )
    p.set_defaults(func=cmd_record)

    p = sub.add_parser("pool")
    p.add_argument("action", nargs="?", default="open", choices=["list", "open"])
    p.set_defaults(func=cmd_pool)

    p = sub.add_parser("media")
    p.add_argument("name")
    p.set_defaults(func=cmd_media)

    p = sub.add_parser("list")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("new")
    p.add_argument("title")
    p.add_argument("--slug")
    p.add_argument("-d", "--description")
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("script")
    p.set_defaults(func=cmd_script)
    p.add_argument(
        "action",
        nargs="?",
        default="harness",
        choices=["harness", "new", "check", "print", "open"],
    )
    p.add_argument("path", nargs="?")
    p.add_argument("--article", action="store_true")

    p = sub.add_parser("polish")
    p.add_argument("lesson", nargs="?", metavar="lesson")
    p.add_argument("--take")
    p.add_argument("--start", type=float, default=0.0)
    p.add_argument("--preview", action="store_true")
    p.add_argument("--project", action="store_true")
    p.add_argument("--no-stabilize", action="store_true")
    p.add_argument("--no-vignette", action="store_true")
    p.set_defaults(func=cmd_polish)

    p = sub.add_parser("edit")
    p.add_argument("lesson", nargs="?", metavar="lesson")
    p.add_argument("--project-only", action="store_true")
    p.set_defaults(func=cmd_edit)

    p = sub.add_parser("subtitles")
    p.add_argument("lesson", nargs="?", metavar="lesson")
    p.add_argument("--video")
    p.add_argument("--out")
    p.add_argument("--check")
    p.add_argument("--refresh", action="store_true")
    p.add_argument("--python")
    p.add_argument("--model")
    p.set_defaults(func=cmd_subtitles)

    p = sub.add_parser("final")
    p.add_argument("lesson", metavar="lesson")
    p.add_argument("--check", action="store_true")
    p.set_defaults(func=cmd_final)

    p = sub.add_parser("doctor")
    p.set_defaults(func=cmd_doctor)

    sub.add_parser("serve")

    return parser


def _serve() -> int:
    from teach import server

    server.serve()
    return 0


def main(ctx=None, argv: list[str] | None = None) -> int:
    """`redemoinho teach ...` (the CLI passes `ctx` and the arguments).

    `python -m teach serve`, how the background server starts, is the only standalone use. The
    banner and every help text are drawn by the CLI from `redemoinho-extension.json`."""
    argv = sys.argv[1:] if argv is None else list(argv)
    parser = build_parser()
    if not argv:
        parser.print_help()
        return 0
    args = parser.parse_args(argv)
    if args.cmd == "serve":
        return _serve()
    if ctx is None:
        print("use `redemoinho teach`; `python -m teach` só sobe o servidor (serve)", file=sys.stderr)
        return 2
    try:
        return args.func(ctx, args)
    except (RuntimeError, ValueError) as exc:
        ctx.out.error(f"{ctx.t('error.prefix')}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
