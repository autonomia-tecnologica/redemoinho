"""`redemoinho lab test desktop|celular`: the desktop (Sway, dotfiles, theme) and the phone cases.

`desktop`: the base packages of `dotfiles/pkg/arch-base.txt` are installed, the dotfiles are links
into the checkout of the VM, the theme stamp matches `brand/tokens.json`, Sway runs headless with the
dotfiles config and a screenshot of the session is saved in `screenshots/`.

`celular` (lab_test_phone): binder and Waydroid, the lab CA in the Android trust store, the APK, the
enrollment made by the app itself (C12), the request without certificate (C13) and the revocation
(C14). Each case prints the command and a short summary; it passes only on that evidence.
"""
from __future__ import annotations

import lab_desktop
import lab_instance
from lab_state import Paths
from lab_test import Case, remote, say
from lab_topology import Topology


def base_packages() -> list[str]:
    names = []
    for line in lab_instance.DESKTOP_BASE_LIST.read_text(encoding="utf-8").splitlines():
        name = line.split("#", 1)[0].strip()
        if name and name not in names:
            names.append(name)
    return names


def packages(topology: Topology, paths: Paths) -> Case:
    case = Case("D1", "pacotes do arch-base e do acréscimo do lab instalados")
    wanted = base_packages() + [n for n in lab_instance.DESKTOP_PACKAGES if n not in base_packages()]
    res = remote(topology, paths, "desktop", f"pacman -T {' '.join(wanted)}; echo \"rc=$?\"")
    lines = [line.strip() for line in res.stdout.splitlines() if line.strip()]
    missing = [line for line in lines if not line.startswith("rc=")]
    case.note(f"desktop$ pacman -T <{len(wanted)} pacotes> -> "
              f"{'nenhum faltando' if not missing else 'faltam ' + ' '.join(missing)}")
    case.passed = not missing and "rc=0" in lines
    return case


def dotfiles(topology: Topology, paths: Paths) -> Case:
    case = Case("D2", "dotfiles do repo ligados no $HOME do desktop VM")
    checkout = lab_desktop.checkout_dir(topology)
    script = (f"for f in .config/sway/config .config/waybar/config .zshrc; do "
              f"echo \"$f -> $(readlink ~/$f || echo ausente)\"; done; "
              f"echo \"links: $(find ~ -maxdepth 4 -type l -lname '{checkout}/*' 2>/dev/null | wc -l)\"; "
              f"echo \"ohmyzsh: $(test -d ~/.oh-my-zsh && echo sim || echo não)\"")
    res = remote(topology, paths, "desktop", script)
    found = dict(line.split(" -> ", 1) if " -> " in line else line.split(": ", 1)
                 for line in res.stdout.splitlines() if " -> " in line or ": " in line)
    for key, value in found.items():
        case.note(f"desktop$ {key} -> {value}")
    sway = found.get(".config/sway/config", "")
    case.passed = (sway == f"{checkout}/dotfiles/home/.config/sway/config"
                   and int(found.get("links", "0") or 0) > 5)
    return case


def theme(topology: Topology, paths: Paths) -> Case:
    case = Case("D3", "tema aplicado pelo role trusted_device_theme (redemoinho theme)")
    checkout = lab_desktop.checkout_dir(topology)
    script = (f"echo \"tokens: $(sha256sum {checkout}/brand/tokens.json | cut -c1-64)\"; "
              "echo \"carimbo: $(cat ~/.local/state/redemoinho/theme.sha256 2>/dev/null)\"; "
              "echo \"cores: $(grep -c 'client\\.' ~/.config/sway/redemoinho-colors.conf "
              "2>/dev/null || echo 0)\"; "
              "echo \"gtk: $(test -s ~/.config/gtk-3.0/gtk.css && echo sim || echo não)\"; "
              "echo \"waybar: $(test -s ~/.config/waybar/style.css && echo sim || echo não)\"")
    res = remote(topology, paths, "desktop", script)
    found = dict(line.split(": ", 1) for line in res.stdout.splitlines() if ": " in line)
    for key in ("tokens", "carimbo", "cores", "gtk", "waybar"):
        case.note(f"desktop$ {key} -> {found.get(key, '?')[:64]}")
    case.passed = (bool(found.get("tokens")) and found.get("tokens") == found.get("carimbo")
                   and int(found.get("cores", "0") or 0) > 0 and found.get("gtk") == "sim")
    return case


def sway(topology: Topology, paths: Paths) -> Case:
    case = Case("D4", "Sway headless no ar com a config dos dotfiles")
    script = lab_desktop.env_prefix() + (
        "echo \"unit: $(systemctl --user is-active lab-sway)\"; "
        "echo \"versão: $(swaymsg -t get_version -r | jq -r .human_readable)\"; "
        "echo \"saídas: $(swaymsg -t get_outputs -r | jq -r "
        "'[.[] | \"\\(.name) \\(.current_mode.width)x\\(.current_mode.height)\"] | join(\", \")')\"; "
        "echo \"config: $(swaymsg -t get_config -r | jq -r .config | grep -c redemoinho)\"; "
        "echo \"barra: $(pgrep -x waybar >/dev/null && echo waybar || echo sem-waybar)\"")
    res = remote(topology, paths, "desktop", script)
    found = dict(line.split(": ", 1) for line in res.stdout.splitlines() if ": " in line)
    for key in ("unit", "versão", "saídas", "config", "barra"):
        case.note(f"desktop$ {key} -> {found.get(key, '?')}")
    case.passed = (found.get("unit") == "active" and lab_desktop.OUTPUT in found.get("saídas", "")
                   and int(found.get("config", "0") or 0) > 0)
    return case


def colors(path) -> str:
    """Distinct colours and the dominant one, when Pillow is on the host (evidence, not a gate)."""
    try:
        from PIL import Image
    except ImportError:
        return "sem Pillow no host para contar cores"
    with Image.open(path) as image:
        small = image.convert("RGB").resize((192, 108))
        counts = small.getcolors(192 * 108) or []
    counts.sort(reverse=True)
    top = "#%02x%02x%02x" % counts[0][1] if counts else "?"
    return f"{len(counts)} cores distintas (192x108), dominante {top}"


def screenshot(topology: Topology, paths: Paths) -> Case:
    case = Case("D5", "screenshot da sessão (grim sobre WLR_BACKENDS=headless)")
    try:
        out = lab_desktop.screenshot(topology, paths, "desktop", "teste")
    except lab_desktop.DesktopError as exc:
        case.note(str(exc))
        return case
    width, height = lab_desktop.png_size(out)
    case.note(f"desktop$ grim -o {lab_desktop.OUTPUT} - -> {out} ({width}x{height}, "
              f"{out.stat().st_size // 1024} KiB); {colors(out)}")
    case.passed = (width, height) == tuple(int(v) for v in lab_desktop.RESOLUTION.split("x"))
    return case


def run_desktop(topology: Topology, paths: Paths) -> int:
    cases = [packages(topology, paths), dotfiles(topology, paths), theme(topology, paths),
             sway(topology, paths), screenshot(topology, paths)]
    return report(cases)


def report(cases: list[Case], skipped: tuple[str, ...] = ()) -> int:
    for case in cases:
        mark = "não exercitado" if case.ident in skipped else (
            "passou" if case.passed else "NÃO PASSOU")
        say(f"{case.ident} {case.title}: {mark}")
        for line in case.evidence:
            say(f"    {line}")
    failed = [c.ident for c in cases if c.ident not in skipped and not c.passed]
    say("")
    say("resultado: " + ("todos os casos exercitados passaram" if not failed else
                         f"não passaram: {', '.join(failed)}"))
    return 1 if failed else 0


def run(topology: Topology, paths: Paths, scenario: str) -> int:
    if scenario == "desktop":
        return run_desktop(topology, paths)
    import lab_test_phone

    return lab_test_phone.run(topology, paths)

