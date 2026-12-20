"""Fake binaries and shared setup for the `redemoinho lab` suite.

No image is downloaded and no QEMU runs: `curl`, `qemu-img`, `xorriso`, `ssh-keygen`,
`qemu-system-x86_64`, `age-keygen`, `sops`, `ansible-playbook` and `ssh-add` are small Python scripts
that log their argv. The fake QEMU "daemonizes" a
process whose command line names the state directory and that answers QMP on the `-qmp` socket,
so the real `down` path (QMP powerdown from `redemoinho vm`) runs against it.
"""
from __future__ import annotations

import hashlib
import os
import stat
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
TOOL = REPO / "tools" / "desktop" / "redemoinho-cli" / "lab"
ENTRY = TOOL / "redemoinho-lab"
if str(TOOL) not in sys.path:
    sys.path.insert(0, str(TOOL))

IMAGE_BYTES = b"fake-qcow2-image\n"
IMAGE_SHA = hashlib.sha256(IMAGE_BYTES).hexdigest()

_LOG = """
import os, pathlib, sys
def log(name):
    state = pathlib.Path(os.environ["FAKE_STATE"])
    with (state / f"{name}.log").open("a", encoding="utf-8") as handle:
        handle.write("\\x1f".join(sys.argv[1:]) + "\\n")
"""

FAKE_CURL = "#!/usr/bin/env python3\n" + _LOG + """
log("curl")
args = sys.argv[1:]
out = args[args.index("--output") + 1]
pathlib.Path(out).write_bytes(os.environ.get("FAKE_IMAGE", "fake-qcow2-image\\n").encode())
"""

FAKE_QEMU_IMG = "#!/usr/bin/env python3\n" + _LOG + """
log("qemu-img")
args = sys.argv[1:]
if args[:1] == ["create"]:
    pathlib.Path(args[-2]).write_text("qcow2 overlay\\n", encoding="utf-8")
"""

FAKE_XORRISO = "#!/usr/bin/env python3\n" + _LOG + """
log("xorriso")
args = sys.argv[1:]
out = args[args.index("-output") + 1]
label = os.environ.get("FAKE_LABEL") or args[args.index("-volid") + 1]
pvd = b"\\x01CD001\\x01\\x00" + b" " * 32 + label.encode().ljust(32, b" ")
pathlib.Path(out).write_bytes(b"\\x00" * 32768 + pvd.ljust(2048, b"\\x00"))
"""

FAKE_SSH_KEYGEN = "#!/usr/bin/env python3\n" + _LOG + """
log("ssh-keygen")
args = sys.argv[1:]
key = pathlib.Path(args[args.index("-f") + 1])
key.write_text("fake private key\\n", encoding="utf-8")
key.with_suffix(".pub").write_text("ssh-ed25519 " + "A" * 68 + " redemoinho-lab\\n",
                                   encoding="utf-8")
"""

FAKE_QEMU = "#!/usr/bin/env python3\n" + _LOG + """
import subprocess
log("qemu")
if os.environ.get("FAKE_QEMU_FAIL"):
    sys.stderr.write("fake qemu: falhei\\n")
    sys.exit(1)
args = sys.argv[1:]
qmp = args[args.index("-qmp") + 1].split(",")[0].removeprefix("unix:")
pidfile = args[args.index("-pidfile") + 1]
daemon = pathlib.Path(__file__).with_name("fake_qemu_daemon.py")
subprocess.Popen([sys.executable, str(daemon), qmp, pidfile], start_new_session=True,
                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
import time
for _ in range(100):
    if pathlib.Path(pidfile).exists():
        break
    time.sleep(0.05)
"""

FAKE_QEMU_DAEMON = """#!/usr/bin/env python3
import json, os, pathlib, socket, sys
qmp, pidfile = sys.argv[1], sys.argv[2]
try:
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(qmp)
    server.listen(4)
except OSError:
    # Sandbox without AF_UNIX: no QMP, so `down` falls back to signals.
    server = None
pathlib.Path(pidfile).write_text(f"{os.getpid()}\\n")
if server is None:
    import time
    while True:
        time.sleep(1)
ignore = os.environ.get("FAKE_IGNORE_POWERDOWN")
while True:
    conn, _ = server.accept()
    f = conn.makefile("rwb")
    f.write(b'{"QMP": {"version": {}, "capabilities": []}}\\n'); f.flush()
    stop = False
    for raw in f:
        cmd = json.loads(raw).get("execute")
        f.write(b'{"return": {}}\\n'); f.flush()
        if cmd == "quit" or (cmd == "system_powerdown" and not ignore):
            stop = True
            break
    conn.close()
    if stop:
        os.unlink(qmp)
        pathlib.Path(pidfile).unlink()
        sys.exit(0)
"""

FAKE_AGE_KEYGEN = "#!/usr/bin/env python3\n" + _LOG + """
log("age-keygen")
args = sys.argv[1:]
out = pathlib.Path(args[args.index("-o") + 1])
out.write_text("# created: fake\\n# public key: age1" + "q" * 58 + "\\nAGE-SECRET-KEY-1FAKE\\n",
               encoding="utf-8")
"""

# Records argv and the SOPS_* names; "encrypts" by replacing every value with ENC[fake].
FAKE_SOPS = "#!/usr/bin/env python3\n" + _LOG + """
log("sops")
import json
args = sys.argv[1:]
plain = pathlib.Path(args[-1]).read_text(encoding="utf-8")
if "--input-type" in args and args[args.index("--input-type") + 1] == "json":
    keys = list(json.loads(plain))
else:
    keys = [line.split(":", 1)[0] for line in plain.splitlines() if ":" in line]
out = pathlib.Path(args[args.index("--output") + 1])
out.write_text("".join(f"{key}: ENC[fake]\\n" for key in keys) + "sops:\\n    age: fake\\n",
               encoding="utf-8")
"""

# `ansible-playbook` records argv, cwd, the ANSIBLE_*/SOPS_*/AT_* environment and a copy of every
# `-e @file` (the CLI removes it after the run), then prints a PLAY RECAP for the `--limit` host.
FAKE_ANSIBLE = "#!/usr/bin/env python3\n" + _LOG + """
import json, shutil
log("ansible-playbook")
args = sys.argv[1:]
state = pathlib.Path(os.environ["FAKE_STATE"])
host = args[args.index("--limit") + 1] if "--limit" in args else "all"
env = {k: v for k, v in os.environ.items()
       if k.startswith(("ANSIBLE_", "SOPS_", "AT_", "WS_", "REDEMOINHO_", "SSH_AUTH"))}
record = {"argv": args, "cwd": os.getcwd(), "env": env, "extra": []}
for i, arg in enumerate(args):
    if arg == "-e" and args[i + 1].startswith("@"):
        record["extra"].append(json.loads(pathlib.Path(args[i + 1][1:]).read_text()))
with (state / "ansible-runs.jsonl").open("a", encoding="utf-8") as handle:
    handle.write(json.dumps(record) + "\\n")
changed = os.environ.get("FAKE_CHANGED", "0")
failed = os.environ.get("FAKE_FAILED", "0")
print("PLAY RECAP *********")
print(f"{host:<26}: ok=5    changed={changed}    unreachable=0    failed={failed}    skipped=1")
sys.exit(2 if failed != "0" else 0)
"""

FAKE_SSH_ADD = "#!/usr/bin/env python3\n" + _LOG + """
log("ssh-add")
"""

FAKES = {
    "curl": FAKE_CURL,
    "qemu-img": FAKE_QEMU_IMG,
    "xorriso": FAKE_XORRISO,
    "ssh-keygen": FAKE_SSH_KEYGEN,
    "qemu-system-x86_64": FAKE_QEMU,
    "fake_qemu_daemon.py": FAKE_QEMU_DAEMON,
    "age-keygen": FAKE_AGE_KEYGEN,
    "sops": FAKE_SOPS,
    "ansible-playbook": FAKE_ANSIBLE,
    "ssh-add": FAKE_SSH_ADD,
}


def install_fakes(bin_dir: Path) -> None:
    bin_dir.mkdir(parents=True, exist_ok=True)
    for name, body in FAKES.items():
        path = bin_dir / name
        path.write_text(body, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)


def fake_env(base: Path) -> dict[str, str]:
    """Environment with the fakes first on PATH and HOME/XDG inside `base`."""
    bin_dir = base / "bin"
    install_fakes(bin_dir)
    state = base / "fake-state"
    state.mkdir(exist_ok=True)
    env = dict(os.environ)
    env.update({
        "PATH": f"{bin_dir}:{os.environ.get('PATH', '')}",
        "HOME": str(base / "home"),
        "XDG_DATA_HOME": str(base / "data"),
        "FAKE_STATE": str(state),
    })
    for key in ("FAKE_IMAGE", "FAKE_LABEL", "FAKE_QEMU_FAIL", "FAKE_IGNORE_POWERDOWN",
                "FAKE_CHANGED", "FAKE_FAILED"):
        env.pop(key, None)
    return env


def pins_text(sha: str = IMAGE_SHA) -> str:
    return "\n".join([
        "# test pins",
        f"debian-13 debian-test.qcow2 https://example.invalid/img/debian-test.qcow2 sha256:{sha}",
        f"arch arch-test.qcow2 https://example.invalid/img/arch-test.qcow2 sha256:{sha}",
        "",
    ])


def read_log(env: dict[str, str], name: str) -> list[list[str]]:
    path = Path(env["FAKE_STATE"]) / f"{name}.log"
    if not path.exists():
        return []
    return [line.split("\x1f") for line in path.read_text(encoding="utf-8").splitlines()]
