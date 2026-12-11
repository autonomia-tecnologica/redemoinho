"""The `3d` command of the model3d extension: parse the arguments and run the loopback viewer."""

from __future__ import annotations

import argparse
import webbrowser
from pathlib import Path

from redemoinho_cli.ext.api import Context

from .server import SUFFIX, VIEWER, make_server

TOKENS = Path("brand") / "dist" / "web" / "tokens.css"


def main(ctx: Context, argv: list[str], opener=webbrowser.open) -> int:
    """Run `redemoinho 3d`; `opener` is injectable so the test does not open a browser."""
    parser = argparse.ArgumentParser(prog="redemoinho 3d", description=ctx.t("view3d.description"))
    parser.add_argument("file", help=ctx.t("view3d.arg_file"))
    parser.add_argument("--port", type=int, default=0, help=ctx.t("view3d.arg_port"))
    parser.add_argument("--no-open", action="store_true", help=ctx.t("view3d.arg_no_open"))
    args = parser.parse_args(argv)
    glb = Path(args.file).expanduser()
    if glb.suffix.lower() != SUFFIX:
        ctx.out.error(ctx.t("view3d.not_glb", file=args.file))
        return 2
    if not glb.is_file():
        ctx.out.error(ctx.t("view3d.missing", file=args.file))
        return 1
    if not (VIEWER / "index.html").is_file():
        ctx.out.error(ctx.t("view3d.no_viewer", path=str(VIEWER)))
        return 1
    try:
        server, url = make_server(glb, ctx.paths.repo / TOKENS, args.port)
    except OSError as error:
        ctx.out.error(ctx.t("view3d.port", reason=str(error)))
        return 1
    ctx.out.say(ctx.t("view3d.serving", file=glb.name, url=url))
    if not args.no_open:
        opener(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        ctx.out.say(ctx.t("view3d.stopped"))
    finally:
        server.server_close()
    return 0
