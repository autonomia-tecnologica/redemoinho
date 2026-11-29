#!/usr/bin/env python3
"""Read and compare the settings a Nikon DSLR exposes over USB (PTP, via gphoto2).

Subcommands:
  detect                 show the connected camera
  dump [-o FILE]         save every exposed property to JSON (read-only)
  diff A.json B.json     list properties whose value differs between two dumps
  restore FILE [--apply] write a dump back to the camera (dry run without --apply);
                         the clock is never restored from the dump, it is synced to this PC
  save-profile NAME [--from DUMP]  keep the video-relevant subset (config profile_keys)
  apply NAME [--apply]   restore profiles/NAME.json (dry run without --apply)
  sync-clock [--apply]   set the camera clock to this PC's time (dry run without --apply)

Defaults come from config.json next to this file; command-line arguments override.
"""
import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load_config():
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    return cfg


CFG = load_config()
_MESSAGES = json.loads(
    (HERE / "locales" / f"{CFG['locale']}.json").read_text(encoding="utf-8")
)


def t(key, **kw):
    return _MESSAGES[key].format(**kw)


def run_gphoto2(*args):
    try:
        proc = subprocess.run(
            [CFG["gphoto2"], *args], capture_output=True, text=True, timeout=120
        )
    except FileNotFoundError:
        sys.exit(t("gphoto2_missing"))
    if proc.returncode != 0:
        sys.exit(t("gphoto2_failed", detail=(proc.stderr or proc.stdout).strip()))
    return proc.stdout


def try_gphoto2(*args):
    """Like run_gphoto2 but returns (ok, detail) instead of exiting."""
    try:
        proc = subprocess.run(
            [CFG["gphoto2"], *args], capture_output=True, text=True, timeout=120
        )
    except FileNotFoundError:
        sys.exit(t("gphoto2_missing"))
    return proc.returncode == 0, (proc.stderr or proc.stdout).strip()


def detect():
    lines = run_gphoto2("--auto-detect").splitlines()[2:]
    cams = [ln for ln in lines if ln.strip()]
    if not cams:
        sys.exit(t("camera_not_found"))
    for ln in cams:
        model, port = ln[:30].strip(), ln[30:].strip()
        print(t("camera_found", model=model, port=port))
    return cams


def parse_all_config(text):
    """Parse `gphoto2 --list-all-config` into {path: {label, readonly, type, current, choices, ...}}."""
    props, cur = {}, None
    for raw in text.splitlines():
        line = raw.rstrip()
        if line == "END":
            cur = None
        elif cur is None:
            if line.startswith("/main/"):
                cur = props.setdefault(line, {})
        else:
            key, _, val = line.partition(":")
            val = val[1:] if val.startswith(" ") else val  # empty values come as "Key:"
            if key == "Choice":
                idx, _, label = val.partition(" ")
                cur.setdefault("choices", {})[idx] = label
            elif key == "Readonly":
                cur["readonly"] = val == "1"
            else:
                cur[key.lower()] = val
    return props


def dump(out):
    detect()
    text = run_gphoto2("--list-all-config")
    props = parse_all_config(text)
    skip = tuple(CFG["exclude_prefixes"])
    props = {p: v for p, v in props.items() if not p.startswith(skip)}
    out = Path(out) if out else HERE / CFG["dump_dir"] / (
        datetime.now().strftime("%Y%m%d-%H%M%S") + ".json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(props, indent=2, ensure_ascii=False), encoding="utf-8")
    print(t("dump_saved", count=len(props), path=out))


def load_dump(path):
    p = Path(path)
    if not p.is_file():
        sys.exit(t("file_missing", path=p))
    return json.loads(p.read_text(encoding="utf-8"))


def diff(a_path, b_path):
    a, b = load_dump(a_path), load_dump(b_path)
    lines = []
    for path in sorted(set(a) | set(b)):
        if path not in b:
            lines.append(t("diff_added", path=path, label=a[path].get("label", ""), name=Path(a_path).name))
        elif path not in a:
            lines.append(t("diff_added", path=path, label=b[path].get("label", ""), name=Path(b_path).name))
        elif a[path].get("current") != b[path].get("current"):
            lines.append(t("diff_line", path=path, label=a[path].get("label", ""),
                           old=a[path].get("current"), new=b[path].get("current")))
    names = {"a": Path(a_path).name, "b": Path(b_path).name}
    if lines:
        print(t("diff_header", count=len(lines), **names))
        print("\n".join(lines))
    else:
        print(t("diff_none", **names))


def camera_clock_drift():
    """Seconds the camera clock is ahead of (+) or behind (-) this PC."""
    out = run_gphoto2("--get-config", "datetime")
    cam = next(int(ln.split(": ", 1)[1]) for ln in out.splitlines() if ln.startswith("Current:"))
    return cam - int(time.time())


def sync_clock(apply):
    drift = camera_clock_drift()
    print(t("clock_before", cam=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() + drift)),
            drift=drift))
    if not apply:
        print(t("clock_dry"))
        return
    good, detail = try_gphoto2("--set-config-value", "datetime=now")
    if not good:
        print(t("clock_failed", detail=detail.splitlines()[-1] if detail else ""))
        return
    print(t("clock_synced", drift=camera_clock_drift()))


def apply_live_view_props(items):
    """Apply movie settings that only unlock inside ONE gphoto2 session.

    Learned on the D7100: movie ISO, shutter and aperture are read-only until the session
    sets applicationmode=1 and starts the viewfinder (live view), and the camera needs a
    short settle time before accepting writes. The unlock does not outlive the session, but
    the written values persist on the camera.
    """
    settle = f"--wait-event={CFG['live_view_settle_seconds']}s"
    args = ["--set-config-value", "/main/capturesettings/applicationmode=1",
            "--set-config", "viewfinder=1", settle]
    for path, value in items:
        args += ["--set-config-value", f"{path}={value}"]
    args += [settle, "--set-config", "viewfinder=0", "--wait-event=1s"]
    return try_gphoto2(*args)


def current_props():
    props = parse_all_config(run_gphoto2("--list-all-config"))
    skip = tuple(CFG["exclude_prefixes"])
    return {p: v for p, v in props.items() if not p.startswith(skip)}


def plan_restore(wanted, live):
    """Properties in `wanted` that exist on the camera and differ from its live value."""
    skip = tuple(CFG["restore_exclude"])
    first = CFG["restore_first"]
    paths = [p for p in wanted if p in live and not p.startswith(skip)
             and wanted[p].get("current") != live[p].get("current")]
    return sorted(paths, key=lambda p: (first.index(p) if p in first else len(first), p))


def restore(path, apply):
    wanted = load_dump(path)
    detect()
    live = current_props()
    todo = plan_restore(wanted, live)
    if not todo:
        print(t("restore_nothing"))
        if CFG["sync_clock_on_restore"]:
            sync_clock(apply)
        return
    print(t("restore_plan", count=len(todo)))
    for p in todo:
        print("  " + t("restore_line", path=p, label=live[p].get("label", ""),
                       old=live[p].get("current"), new=wanted[p].get("current")))
    if not apply:
        print(t("restore_dry"))
        if CFG["sync_clock_on_restore"]:
            sync_clock(False)
        return
    ok = failed = skipped = 0
    live_todo = [p for p in todo if p in CFG["live_view_props"]]
    todo = [p for p in todo if p not in live_todo]
    for p in todo:
        # read-only status can flip while applying (e.g. after changing the mode), so re-read it
        now = parse_all_config(run_gphoto2("--get-config", p)).get(p, {})
        if now.get("readonly", live[p].get("readonly")):
            print(t("restore_skip_readonly", path=p, label=live[p].get("label", "")))
            skipped += 1
            continue
        new = wanted[p]["current"]
        good, detail = try_gphoto2("--set-config-value", f"{p}={new}")
        if good:
            print(t("restore_ok", path=p, new=new))
            ok += 1
        else:
            print(t("restore_fail", path=p, new=new, detail=detail.splitlines()[-1] if detail else ""))
            failed += 1
    if live_todo:
        print(t("live_apply", count=len(live_todo)))
        good, detail = apply_live_view_props([(p, wanted[p]["current"]) for p in live_todo])
        after = current_props()
        for p in live_todo:
            new, now = wanted[p]["current"], after[p].get("current")
            if now == new:
                print("  " + t("live_ok", path=p, new=new))
                ok += 1
            else:
                print("  " + t("live_mismatch", path=p, new=new, now=now))
                failed += 1
    print(t("restore_summary", ok=ok, failed=failed, skipped=skipped))
    left = plan_restore(wanted, current_props())
    if left:
        print(t("restore_verify", count=len(left)))
    if CFG["sync_clock_on_restore"]:
        sync_clock(True)


def profile_path(name):
    return HERE / CFG["profile_dir"] / f"{name}.json"


def save_profile(name, source):
    """Save the video-relevant subset (profile_keys) from a dump, or from the live camera."""
    props = load_dump(source) if source else (detect(), current_props())[1]
    keys = CFG["profile_keys"]
    picked = {k: props[k] for k in keys if k in props}
    missing = [k for k in keys if k not in props]
    out = profile_path(name)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(picked, indent=2, ensure_ascii=False), encoding="utf-8")
    print(t("profile_saved", name=name, path=out, count=len(picked)))
    if missing:
        print(t("profile_missing_keys", keys=", ".join(missing)))


def apply_profile(name, apply):
    path = profile_path(name)
    if not path.is_file():
        sys.exit(t("profile_not_found", path=path))
    restore(path, apply)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("detect")
    d = sub.add_parser("dump")
    d.add_argument("-o", "--out")
    f = sub.add_parser("diff")
    f.add_argument("a")
    f.add_argument("b")
    c = sub.add_parser("sync-clock")
    c.add_argument("--apply", action="store_true")
    sp = sub.add_parser("save-profile")
    sp.add_argument("name")
    sp.add_argument("--from", dest="source", help="dump to read instead of the live camera")
    ap_ = sub.add_parser("apply")
    ap_.add_argument("name")
    ap_.add_argument("--apply", action="store_true")
    r = sub.add_parser("restore")
    r.add_argument("file")
    r.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    if args.cmd == "detect":
        detect()
    elif args.cmd == "dump":
        dump(args.out)
    elif args.cmd == "sync-clock":
        detect()
        sync_clock(args.apply)
    elif args.cmd == "save-profile":
        save_profile(args.name, args.source)
    elif args.cmd == "apply":
        apply_profile(args.name, args.apply)
    elif args.cmd == "restore":
        restore(args.file, args.apply)
    else:
        diff(args.a, args.b)


if __name__ == "__main__":
    main()
