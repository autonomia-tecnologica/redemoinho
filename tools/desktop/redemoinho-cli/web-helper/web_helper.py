#!/usr/bin/env python3
"""Run a web page in an isolated headless Chromium.

The person's Chromium is personal: this harness never touches its profile,
cache or desktop keyring. Every run gets a temporary profile with its own
XDG directories and `--password-store=basic`.

Contract:
    python3 tools/desktop/redemoinho-cli/web-helper/web_helper.py --url URL [options]

Return codes: 0 success, 2 usage or missing binary, 124 timeout, otherwise the
child return code.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "config.json"

DEFAULTS = {
    "chromium": "chromium",
    "timeout": 30,
    "window_size": "1280,720",
    "virtual_time_budget": 5000,
    "no_sandbox": False,
    "gpu": "auto",
    "extra_flags": [],
}

BASE_FLAGS = (
    "--headless=new",
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-sync",
    "--disable-background-networking",
    "--disable-component-update",
    "--disable-default-apps",
    "--disable-extensions",
    "--disable-crash-reporter",
    "--disable-breakpad",
    "--noerrdialogs",
    "--mute-audio",
    "--hide-scrollbars",
    "--ozone-platform=headless",
)

GPU_ANGLE_FLAGS = (
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-unsafe-swiftshader",
    "--ignore-gpu-blocklist",
)

PROFILE_PREFIX = "redemoinho-web-helper-"


def load_config(path: Path = CONFIG) -> dict:
    """Read config.json, merging over the built-in defaults."""
    config = dict(DEFAULTS)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return config
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object")
    for key in ("chromium", "window_size"):
        value = payload.get(key)
        if value is not None:
            if not isinstance(value, str) or not value:
                raise ValueError(f"config `{key}` must be a non-empty string")
            config[key] = value
    for key in ("timeout", "virtual_time_budget"):
        value = payload.get(key)
        if value is not None:
            if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
                raise ValueError(f"config `{key}` must be a non-negative number")
            config[key] = value
    if "no_sandbox" in payload:
        if not isinstance(payload["no_sandbox"], bool):
            raise ValueError("config `no_sandbox` must be a boolean")
        config["no_sandbox"] = payload["no_sandbox"]
    if "gpu" in payload:
        if payload["gpu"] not in ("auto", "cpu"):
            raise ValueError("config `gpu` must be `auto` or `cpu`")
        config["gpu"] = payload["gpu"]
    flags = payload.get("extra_flags", [])
    if not isinstance(flags, list) or not all(isinstance(item, str) for item in flags):
        raise ValueError("config `extra_flags` must be a list of strings")
    config["extra_flags"] = list(flags)
    return config


def normalize_window_size(value: str) -> str:
    """Accept `WxH` or `W,H` and return the `W,H` form Chromium wants."""
    parts = value.lower().replace("x", ",").split(",")
    if len(parts) != 2:
        raise ValueError(f"invalid window size: {value!r} (use WxH or W,H)")
    try:
        width, height = (int(part) for part in parts)
    except ValueError as exc:
        raise ValueError(f"invalid window size: {value!r} (use WxH or W,H)") from exc
    if width <= 0 or height <= 0:
        raise ValueError(f"invalid window size: {value!r} (values must be positive)")
    return f"{width},{height}"


def build_command(
    binary: str,
    profile: Path,
    url: str,
    window_size: str,
    virtual_time_budget: float,
    no_sandbox: bool,
    extra_flags: list[str],
    dump_dom: str | None,
    screenshot: str | None,
    gpu: str = "auto",
) -> list[str]:
    """Assemble the Chromium argv with the isolated-profile flags.

    ``gpu``: ``"auto"`` tries the GPU (ANGLE/SwiftShader fallback); ``"cpu"``
    force-disables it (the old safe default for pages that do not need WebGL).
    """
    command = [
        binary,
        *BASE_FLAGS,
        f"--user-data-dir={profile}",
        "--password-store=basic",
        f"--window-size={window_size}",
    ]
    if gpu == "cpu":
        command.append("--disable-gpu")
    else:
        command.extend(GPU_ANGLE_FLAGS)
    if no_sandbox:
        command.append("--no-sandbox")
    if virtual_time_budget > 0:
        command.append(f"--virtual-time-budget={int(virtual_time_budget)}")
    command.extend(extra_flags)
    if dump_dom is not None:
        command.append("--dump-dom")
    if screenshot is not None:
        command.append(f"--screenshot={screenshot}")
    command.append(url)
    return command


def make_profile(profile_arg: str | None) -> tuple[Path, bool]:
    """Return the profile directory and whether this run created it."""
    if profile_arg:
        profile = Path(profile_arg).expanduser().resolve()
        profile.mkdir(parents=True, exist_ok=True)
        return profile, False
    return Path(tempfile.mkdtemp(prefix=PROFILE_PREFIX)), True


def isolated_env(profile: Path) -> dict[str, str]:
    """Environment for the child: XDG dirs under the profile, real HOME kept."""
    env = os.environ.copy()
    for name in ("config", "cache", "data"):
        path = profile / "xdg" / name
        path.mkdir(parents=True, exist_ok=True)
    env["XDG_CONFIG_HOME"] = str(profile / "xdg" / "config")
    env["XDG_CACHE_HOME"] = str(profile / "xdg" / "cache")
    env["XDG_DATA_HOME"] = str(profile / "xdg" / "data")
    return env


def resolve_binary(binary: str) -> str | None:
    """Locate the Chromium binary; return None when it is missing."""
    return shutil.which(binary)


def write_output(path: str, data: bytes) -> int:
    """Write DOM bytes to a file or stdout (`-`)."""
    if path == "-":
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
        return 0
    try:
        Path(path).write_bytes(data)
    except OSError as exc:
        print(f"web-helper: cannot write {path}: {exc}", file=sys.stderr)
        return 2
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="redemoinho web-helper",
        description="Run a web page in an isolated headless Chromium.",
        epilog="The real Chromium profile, cache and desktop keyring are never used.",
    )
    parser.add_argument("--url", required=True, help="page to load")
    outputs = parser.add_mutually_exclusive_group()
    outputs.add_argument("--dump-dom", metavar="FILE", help="write the DOM to FILE (`-` for stdout)")
    outputs.add_argument("--screenshot", metavar="FILE", help="write a screenshot to FILE")
    parser.add_argument("--window-size", metavar="WxH", help="window size (`WxH` or `W,H`)")
    parser.add_argument("--timeout", type=float, metavar="SEC", help="kill the run after SEC seconds")
    parser.add_argument(
        "--virtual-time-budget",
        type=float,
        metavar="MS",
        help="virtual time budget in milliseconds (0 disables)",
    )
    parser.add_argument("--chromium", metavar="PATH", help="Chromium binary (env WEB_HELPER_CHROMIUM wins over config)")
    parser.add_argument("--profile", metavar="DIR", help="use DIR as the profile (not deleted)")
    parser.add_argument("--keep-profile", action="store_true", help="keep the temporary profile and print its path")
    parser.add_argument("--no-sandbox", action="store_true", help="pass --no-sandbox to Chromium")
    parser.add_argument(
        "--gpu",
        choices=("auto", "cpu"),
        help="auto (default) tries the GPU with a software fallback; cpu forces --disable-gpu",
    )
    parser.add_argument("--dry-run", action="store_true", help="print the command without executing it")
    parser.add_argument("--verbose", action="store_true", help="print the command to stderr")
    return parser.parse_args(argv)


def run(args: argparse.Namespace, config: dict) -> int:
    try:
        window_size = normalize_window_size(args.window_size or config["window_size"])
    except ValueError as exc:
        print(f"web-helper: {exc}", file=sys.stderr)
        return 2

    binary = args.chromium or os.environ.get("WEB_HELPER_CHROMIUM") or config["chromium"]
    timeout = args.timeout if args.timeout is not None else config["timeout"]
    virtual_time_budget = (
        args.virtual_time_budget
        if args.virtual_time_budget is not None
        else config["virtual_time_budget"]
    )
    no_sandbox = args.no_sandbox or config["no_sandbox"]

    profile, created = make_profile(args.profile)
    kept = False
    try:
        command = build_command(
            binary=binary,
            profile=profile,
            url=args.url,
            window_size=window_size,
            virtual_time_budget=virtual_time_budget,
            no_sandbox=no_sandbox,
            extra_flags=config["extra_flags"],
            dump_dom=args.dump_dom,
            screenshot=args.screenshot,
            gpu=args.gpu or config.get("gpu", "auto"),
        )

        if args.dry_run:
            print(shlex.join(command))
            print(f"profile: {profile}")
            kept = created and args.keep_profile
            return 0

        resolved = resolve_binary(binary)
        if resolved is None:
            print(
                f"web-helper: Chromium binary not found: {binary!r}; "
                "install `chromium` (the machine snapshot lists it in dotfiles/pkg/pkglist.txt) or pass --chromium PATH",
                file=sys.stderr,
            )
            return 2
        command[0] = resolved

        if args.verbose:
            print(shlex.join(command), file=sys.stderr)

        env = isolated_env(profile)
        try:
            result = subprocess.run(
                command,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout if timeout and timeout > 0 else None,
                check=False,
            )
        except subprocess.TimeoutExpired:
            print(f"web-helper: timed out after {timeout}s", file=sys.stderr)
            return 124

        if result.returncode != 0:
            if result.stderr:
                sys.stderr.buffer.write(result.stderr)
            return result.returncode

        if args.dump_dom is not None:
            status = write_output(args.dump_dom, result.stdout)
            if status:
                return status
        if args.screenshot is not None:
            print(args.screenshot)

        if args.keep_profile:
            print(f"profile: {profile}", file=sys.stderr)
            kept = created
        return 0
    finally:
        if created and not kept:
            shutil.rmtree(profile, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        config = load_config()
    except ValueError as exc:
        print(f"web-helper: {exc}", file=sys.stderr)
        return 2
    return run(args, config)


if __name__ == "__main__":
    sys.exit(main())
