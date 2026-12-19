"""`redemoinho lab test celular`: the phone cases, with the panel app itself in Waydroid.

The phone is Android (LineageOS) in Waydroid inside the desktop VM, the same tailnet node as the
desktop. The app is the real panel APK, built for `https://painel.<domain>` with no CA and no pin; the
lab CA is in the Android system trust store (overlay). The app is driven by `input tap` on the
buttons found by `uiautomator dump`, as a person would tap them, and its data is cleared first
(`pm clear`, which also drops its Keystore keys) so every run enrolls from zero.

- W1: binder (Rust binder of the guest kernel, binderfs), Waydroid session and Android booted.
- W2: the lab CA in `/system/etc/security/cacerts` of Android and the APK installed.
- C12: the app makes its key in the Keystore and posts the CSR (`POST /api/enroll` from Android);
  the nonce and the CSR are read from the app screen, the lab CA signs on the host and the desktop
  VM approves with the admin certificate (the split approval of slice 4, C6); the app polls, installs
  the certificate and its alert watcher (`WatchJob`, forced by `cmd jobscheduler run`) reads
  `/api/alerts` in mTLS with the Keystore key. `/api/status` is behind the biometric gate of the app,
  which Waydroid cannot open: that read is not made by the app here (known limit, A17).
- C13: `curl` of Android without a client certificate gets 401 (and verifies the lab CA).
- C14: the serial of the app is revoked by the real path; the next read of the app gets 401.
"""
from __future__ import annotations

import re
import subprocess
import time
import xml.etree.ElementTree as ET

import lab_android
import lab_apply
import lab_desktop
import lab_house
import lab_instance
import lab_test_house
from lab_state import Paths
from lab_test import Case, remote, say
from lab_test_desktop import report
from lab_topology import Topology

PKG = lab_android.PACKAGE
UI_FILE = "/data/local/tmp/lab-ui.xml"
BOUNDS = re.compile(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]")
NONCE = re.compile(r"Nonce:\s*([A-Za-z0-9_-]{16,128})")
# Texts of apps/panel/android/res/values/strings.xml the driver looks for.
ENROLL = "Inscrever este aparelho"
GENERATE = "Gerar pedido"
CHECK = "Verificar aprovação"
APPROVED = "Certificado emitido e guardado neste aparelho."
BACK = "Voltar"
# The entry screen once the device has its certificate and no biometric reader (Waydroid).
NO_HARDWARE = "Sem leitor biométrico"


def android(topology: Topology, paths: Paths, command: str, timeout: float = 120) -> str:
    try:
        res = remote(topology, paths, "desktop", lab_android.shell(command), timeout=timeout)
    except subprocess.TimeoutExpired:
        return ""
    return (res.stdout + res.stderr).strip()


class App:
    """Driver of the panel app: start, read the screen, tap a text."""

    def __init__(self, topology: Topology, paths: Paths):
        self.topology, self.paths = topology, paths

    def sh(self, command: str, timeout: float = 120) -> str:
        return android(self.topology, self.paths, command, timeout)

    def screen(self) -> list[tuple[str, tuple[int, int]]]:
        """Texts on screen and the centre of each one (uiautomator dump)."""
        # `waydroid shell` has no EXTERNAL_STORAGE; uiautomator dies in its static init without it.
        # The dump waits for the UI to be idle, which a polling screen may never be: 25 s at most.
        raw = self.sh(f"rm -f {UI_FILE}; EXTERNAL_STORAGE=/sdcard timeout 25 uiautomator dump "
                      f"{UI_FILE} >/dev/null 2>&1; cat {UI_FILE}", timeout=60)
        start = raw.find("<?xml")
        if start < 0:
            return []
        try:
            root = ET.fromstring(raw[start:raw.rfind(">") + 1])
        except ET.ParseError:
            return []
        out = []
        for node in root.iter("node"):
            text = node.get("text") or ""
            match = BOUNDS.match(node.get("bounds") or "")
            if text and match:
                x1, y1, x2, y2 = (int(v) for v in match.groups())
                out.append((text, ((x1 + x2) // 2, (y1 + y2) // 2)))
        return out

    def wait(self, predicate, timeout: float = 60) -> list[tuple[str, tuple[int, int]]]:
        deadline = time.monotonic() + timeout
        while True:
            texts = self.screen()
            if predicate([t for t, _ in texts]) or time.monotonic() > deadline:
                return texts
            time.sleep(2)

    def tap(self, label: str, timeout: float = 60) -> bool:
        texts = self.wait(lambda items: label in items, timeout)
        for text, (x, y) in texts:
            if text == label:
                self.sh(f"input tap {x} {y}")
                return True
        return False

    def shot(self, case: Case, label: str) -> None:
        try:
            out = lab_desktop.screenshot(self.topology, self.paths, "celular", label)
            width, height = lab_desktop.png_size(out)
            case.note(f"screenshot do Android ({label}): {out} ({width}x{height})")
        except lab_desktop.DesktopError as exc:
            case.note(f"screenshot do Android ({label}) falhou: {exc}")


def w1(topology: Topology, paths: Paths) -> Case:
    case = Case("W1", "binder no kernel do guest e Waydroid no ar na VM")
    script = ("echo \"kernel: $(uname -r)\"; "
              "echo \"config: $(zgrep -E 'ANDROID_BINDER_IPC(_RUST)?=' /proc/config.gz | tr '\\n' ' ')\"; "
              "echo \"binderfs: $(grep -cw binder /proc/filesystems)\"; "
              "echo \"devices: $(ls /dev/binderfs 2>/dev/null | tr '\\n' ' ')\"; "
              "echo \"sessão: $(waydroid status 2>/dev/null | awk -F'\\t' '/^Session/ {print $2}')\"; "
              f"echo \"android: $({lab_android.shell('getprop ro.build.version.release')}) "
              f"boot=$({lab_android.shell('getprop sys.boot_completed')})\"")
    res = remote(topology, paths, "desktop", script)
    found = dict(line.split(": ", 1) for line in res.stdout.splitlines() if ": " in line)
    for key in ("kernel", "config", "binderfs", "devices", "sessão", "android"):
        case.note(f"desktop$ {key} -> {found.get(key, '?').strip()}")
    case.passed = (found.get("binderfs") == "1" and "anbox-binder" in found.get("devices", "")
                   and found.get("sessão", "").strip() == "RUNNING"
                   and found.get("android", "").endswith("boot=1"))
    return case


def w2(topology: Topology, paths: Paths) -> Case:
    case = Case("W2", "CA do lab no armazém do sistema Android e APK do lab instalado")
    name = f"{lab_android.ca_hash(paths)}.0"
    got = android(topology, paths, f"ls -l /system/etc/security/cacerts/{name}; "
                                   f"pm path {PKG}; dumpsys package {PKG} | grep -m1 versionName")
    case.note(f"android$ ls cacerts/{name}; pm path; versionName -> {' | '.join(got.splitlines())}")
    case.note(f"APK: {lab_android.apk_path(paths)} (api_url {lab_android.build_config(topology, paths)['api_url']}, "
              "build.py sem --ca; o app usa a confiança do sistema)")
    case.passed = name in got and "package:" in got
    return case


def c13(topology: Topology, paths: Paths) -> Case:
    case = Case("C13", "pedido do celular sem certificado de cliente é recusado")
    base = f"https://{lab_house.PANEL_HOST}.{topology.domain}"
    got = android(topology, paths, f"curl -sS -o /dev/null -w '%{{http_code}}' --max-time 15 "
                                   f"{base}/api/status; echo; curl -sS -o /dev/null --max-time 15 "
                                   f"--cacert /dev/null {base}/api/status 2>&1 | tail -c 120")
    lines = got.splitlines() + ["", ""]
    case.note(f"android$ curl {base}/api/status (confiança do sistema Android, sem certificado) -> "
              f"{lines[0]}")
    case.note(f"android$ o mesmo sem nenhuma CA de confiança -> {lines[1][:120]}")
    case.passed = lines[0].strip() == "401"
    return case


def panel_log(topology: Topology, paths: Paths, since: str) -> list[str]:
    res = remote(topology, paths, "nas", f"docker logs --since {since} painel 2>&1 | "
                                         "grep -v 'indisponível' | tail -20")
    return [line.strip() for line in res.stdout.splitlines() if line.strip()]


def watch(topology: Topology, paths: Paths) -> str:
    """Force the alert watcher of the app (WatchJob, job 1) and return the NAS log of that window."""
    since = remote(topology, paths, "nas", "date -u +%Y-%m-%dT%H:%M:%SZ").stdout.strip()
    android(topology, paths, f"cmd jobscheduler run -f {PKG} 1")
    time.sleep(8)
    return " | ".join(line for line in panel_log(topology, paths, since) if "/api/" in line
                      or "revogado" in line)


def enroll(topology: Topology, paths: Paths, app: App) -> tuple[Case, str]:
    """C12 by the app; returns the case and the serial issued to the app."""
    case = Case("C12", "o app faz o enrollment e lê a API em mTLS pela tailnet")
    since = remote(topology, paths, "nas", "date -u +%Y-%m-%dT%H:%M:%SZ").stdout.strip()
    # Notification permission granted up front: its dialog would cover the entry screen.
    app.sh(f"pm clear {PKG} >/dev/null; pm grant {PKG} android.permission.POST_NOTIFICATIONS; "
           f"am start -W -n {PKG}/.MainActivity >/dev/null")
    case.note(f"android$ pm clear {PKG}; pm grant POST_NOTIFICATIONS; am start {PKG}/.MainActivity")
    if not app.tap(ENROLL):
        case.note(f"tela sem '{ENROLL}': {[t for t, _ in app.screen()][:8]}")
        app.shot(case, "entrada")
        return case, ""
    if not app.tap(GENERATE):
        case.note(f"tela sem '{GENERATE}'")
        return case, ""
    texts = [t for t, _ in app.wait(lambda items: any(NONCE.search(t) for t in items), 60)]
    nonce = next((m.group(1) for m in map(NONCE.search, texts) if m), "")
    csr = next((t for t in texts if "BEGIN CERTIFICATE REQUEST" in t), "")
    case.note(f"app: 'Gerar pedido' -> nonce {nonce[:8]}… e CSR na tela "
              f"({'presente' if csr else 'ausente'}); estado: "
              f"{next((t for t in texts if 'Pedido' in t or 'API' in t), '?')}")
    app.shot(case, "pedido")
    if not nonce or not csr:
        return case, ""
    device = lab_test_house.Enrollment(topology, paths)
    device.nonce, device.device = nonce, "app"
    approved = device.approve(case, csr.strip() + "\n")
    device.cleanup()
    if not approved:
        return case, ""
    # The app polls GET /api/enroll/<nonce> every 10 s, installs the certificate and goes back to
    # the entry screen, which in Waydroid is the "no biometric reader" state.
    app.tap(CHECK, 10)
    texts = [t for t, _ in app.wait(lambda items: APPROVED in items or NO_HARDWARE in items, 90)]
    installed = APPROVED in texts or NO_HARDWARE in texts
    case.note(f"app: depois da aprovação -> {' / '.join(texts[:3])}")
    app.shot(case, "aprovado")
    if not installed:
        return case, ""
    if APPROVED in texts:
        app.tap(BACK, 10)
        texts = [t for t, _ in app.wait(lambda items: NO_HARDWARE in items, 30)]
        case.note(f"app: tela de entrada depois do enrollment -> {' / '.join(texts[:3])}")
        app.shot(case, "entrada")
    log = panel_log(topology, paths, since)
    posts = [line for line in log if "/api/enroll" in line]
    case.note(f"nas$ docker logs painel (janela do enrollment) -> {' | '.join(posts)[:400]}")
    reads = watch(topology, paths)
    case.note(f"android$ cmd jobscheduler run -f {PKG} 1 (WatchJob, mTLS com a chave do Keystore); "
              f"nas$ docker logs painel -> {reads[:300]}")
    case.note("GET /api/status pelo app: não exercitado; a aba Início fica atrás do gate biométrico, "
              "que o Waydroid não abre (limite conhecido; A17)")
    good = (any("POST /api/enroll 201" in line for line in log)
            and any(f"GET /api/enroll/{nonce} 200" in line for line in log)
            and "GET /api/alerts 200" in reads)
    case.passed = good
    return case, device.serial if good else ""


def c14(topology: Topology, paths: Paths, serial: str) -> Case:
    case = Case("C14", "revogar o certificado do celular devolve 401 à leitura do app")
    if not serial:
        case.note("não exercitado: o enrollment pelo app não passou")
        return case
    lab_house.revoke(paths, serial)
    case.note(f"host$ admin.py --ca-dir <estado do lab>/keys/painel revoke {serial}")
    changes = lab_house.ensure_panel(topology, paths)
    case.note(f"host$ prepare-deploy.sh -> {'; '.join(changes) or 'sem mudança'}")
    result = lab_apply.deploy_once(topology, paths, "nas", "panel", ("--tags", "panel"))
    case.note(f"host$ redemoinho deploy nas --tags panel -> "
              f"{'ok' if result.good else 'FALHOU'} changed={result.changed}")
    reads = watch(topology, paths)
    case.note(f"android$ cmd jobscheduler run -f {PKG} 1; nas$ docker logs painel -> {reads[:300]}")
    case.passed = (result.good and "GET /api/alerts 401" in reads
                   and "revogado" in reads and serial.upper() in reads.upper())
    return case


def run(topology: Topology, paths: Paths) -> int:
    ips = lab_instance.tailnet_ips(paths)
    if "nas" not in ips or "desktop" not in ips:
        say("sem endereço da tailnet do NAS ou do desktop; rode `redemoinho lab apply` antes")
        return 1
    say("celular: Android do Waydroid no desktop VM (mesmo nó da tailnet); o host não entra")
    cases = [w1(topology, paths)]
    if not cases[0].passed:
        return report(cases)
    cases += [w2(topology, paths), c13(topology, paths)]
    first, serial = enroll(topology, paths, App(topology, paths))
    cases += [first, c14(topology, paths, serial)]
    return report(cases)
