"""`redemoinho lab apply`: bootstrap and base roles through the real `redemoinho deploy`.

The deploy runs as a child process of the CLI with the lab's own control plane: AT_WS_CONFIG and
WS_STATE in the lab state, `deploy.root` absolute in the synthetic instance, a private ssh-agent that
holds only the lab key, Ansible's home, temporary files, control sockets and collections in the lab
state, and sops opened by the lab age key. The person's ANSIBLE_*, SOPS_*, AT_*/WS_* and agent never
reach it. Become needs no password because the disposable guests carry the cloud-init sudo rule
(`--no-ask-become-pass`); root stays inside the guest.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import lab_android
import lab_controller
import lab_desktop
import lab_edge
import lab_house
import lab_instance
import lab_reuse
import lab_ssh
import lab_state
from lab_state import Paths
from lab_topology import Topology

PROG = "redemoinho lab"
CLI_ENTRY = lab_instance.REPO / "tools" / "desktop" / "redemoinho-cli" / "redemoinho"
REQUIREMENTS = lab_instance.REPO / "ansible" / "requirements.yml"
REQUIRED = ("ansible-playbook", "ansible-galaxy", "sops", "age-keygen", "ssh-agent", "ssh-add",
            "tailscale", "tailscaled")
ORDER = ("vps", "nas", "desktop")
# Passes per node. The NAS playbook has no bootstrap (cloud-init already made the account). The
# edge passes of the VPS (`tailnet`, then `roles` again by tailnet and `ssh_lock`) and the joins of
# the NAS and the desktop run around these (see `apply`).
PASSES = {
    "vps": (("bootstrap", ("--tags", "bootstrap")), ("roles", ())),
    "nas": (("roles", ()),),
    "desktop": (("bootstrap", ("--tags", "bootstrap")), ("roles", ())),
}
TAILNET_PASS = ("tailnet", ("--tags", "tailnet"))
LOCK_PASS = ("ssh_lock", ("--tags", "ssh_lock"))
SCRUB_PREFIXES = ("ANSIBLE_", "SOPS_", "AT_", "WS_", "REDEMOINHO_")
SCRUB_NAMES = ("SSH_AUTH_SOCK", "SSH_AGENT_PID")
RECAP = re.compile(r"^(?P<host>\S+)\s*:\s*ok=(?P<ok>\d+)\s+changed=(?P<changed>\d+)\s+"
                   r"unreachable=(?P<unreachable>\d+)\s+failed=(?P<failed>\d+)")


class ApplyError(RuntimeError):
    """Refusal or failure of `apply`, explained to the person."""


@dataclass
class Result:
    node: str
    step: str
    code: int
    ok: int = 0
    changed: int = 0
    unreachable: int = 0
    failed: int = 0
    recap: bool = False

    @property
    def good(self) -> bool:
        return self.code == 0 and self.recap and not (self.failed or self.unreachable)


def say(text: str = "") -> None:
    print(text, flush=True)


def missing_tools() -> list[str]:
    return [name for name in REQUIRED if shutil.which(name) is None]


# --- collections ----------------------------------------------------------------------------

def pinned_collections() -> dict[str, str]:
    """`{name: version}` from `ansible/requirements.yml` (community.sops and any other pin)."""
    data = lab_reuse.yaml_min().loads(REQUIREMENTS.read_text(encoding="utf-8")) or {}
    pins = {}
    for item in data.get("collections", []):
        if isinstance(item, dict) and item.get("name") and item.get("version"):
            pins[str(item["name"])] = str(item["version"])
    return pins


def installed_version(paths: Paths, name: str) -> str | None:
    namespace, _, collection = name.partition(".")
    manifest = paths.collections / "ansible_collections" / namespace / collection / "MANIFEST.json"
    try:
        return json.loads(manifest.read_text(encoding="utf-8"))["collection_info"]["version"]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def collections_status(paths: Paths) -> list[tuple[str, str, str | None]]:
    return [(name, version, installed_version(paths, name))
            for name, version in pinned_collections().items()]


def ensure_collections(paths: Paths, env: dict[str, str]) -> None:
    """Install the pinned collections into the lab state when absent or at another version."""
    stale = [name for name, want, have in collections_status(paths) if have != want]
    if not stale:
        return
    say(f"coleções: instalando {', '.join(stale)} ({REQUIREMENTS.name}) em {paths.collections}")
    lab_state.ensure_private_dir(paths.collections)
    result = subprocess.run(
        ["ansible-galaxy", "collection", "install", "--force", "-r", str(REQUIREMENTS),
         "-p", str(paths.collections)],
        env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    still = [name for name, want, have in collections_status(paths) if have != want]
    if result.returncode != 0 or still:
        raise ApplyError(f"ansible-galaxy não instalou {', '.join(still or stale)}: "
                         f"{(result.stderr or result.stdout).strip()[-400:]}")


# --- environment and agent ------------------------------------------------------------------

def deploy_env(paths: Paths, base: dict[str, str] | None = None) -> dict[str, str]:
    """Environment of the deploy child: the lab control plane, nothing of the person's."""
    source = os.environ if base is None else base
    env = {k: v for k, v in source.items()
           if not k.startswith(SCRUB_PREFIXES) and k not in SCRUB_NAMES}
    known_hosts = paths.known_hosts
    env.update({
        "AT_WS_CONFIG": str(paths.config_file),
        "WS_STATE": str(paths.ws_state),
        "REDEMOINHO_ROOT": str(lab_instance.REPO),
        "SSH_AUTH_SOCK": str(paths.agent_sock),
        "SOPS_AGE_KEY_FILE": str(paths.age_key),
        "TMPDIR": str(paths.tmp),
        "ANSIBLE_HOME": str(paths.ansible_home),
        "ANSIBLE_LOCAL_TEMP": str(paths.ansible_home / "tmp"),
        "ANSIBLE_COLLECTIONS_PATH": str(paths.collections),
        "ANSIBLE_SSH_CONTROL_PATH_DIR": str(paths.control_dir),
        "ANSIBLE_NOCOLOR": "1",
        "ANSIBLE_RETRY_FILES_ENABLED": "0",
        # No host ssh config, the lab known_hosts only; one connection reused per node.
        "ANSIBLE_SSH_ARGS": (f"-F /dev/null -o UserKnownHostsFile={known_hosts} "
                             "-o StrictHostKeyChecking=accept-new -o ControlMaster=auto "
                             "-o ControlPersist=60s -o ServerAliveInterval=15"),
    })
    return env


def start_agent(paths: Paths, timeout: float = 10.0) -> subprocess.Popen:
    """A private ssh-agent on the lab socket, holding only the lab key."""
    paths.agent_sock.unlink(missing_ok=True)
    lab_state.ensure_private_dir(paths.control_dir)
    proc = subprocess.Popen(["ssh-agent", "-D", "-a", str(paths.agent_sock)],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, start_new_session=True)
    deadline = time.monotonic() + timeout
    while not paths.agent_sock.exists():
        if proc.poll() is not None or time.monotonic() > deadline:
            stop_agent(proc, paths)
            raise ApplyError("o ssh-agent do lab não subiu")
        time.sleep(0.05)
    env = {"SSH_AUTH_SOCK": str(paths.agent_sock), "PATH": os.environ.get("PATH", "")}
    added = subprocess.run(["ssh-add", "-q", str(paths.ssh_key)], env=env, capture_output=True,
                           text=True, stdin=subprocess.DEVNULL)
    if added.returncode != 0:
        stop_agent(proc, paths)
        raise ApplyError(f"ssh-add da chave do lab falhou: {added.stderr.strip()}")
    return proc


def stop_agent(proc: subprocess.Popen, paths: Paths) -> None:
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(5)
    paths.agent_sock.unlink(missing_ok=True)


# --- deploy ---------------------------------------------------------------------------------

def deploy_argv(node: str, extra: tuple[str, ...]) -> list[str]:
    return [sys.executable, "-I", "-u", str(CLI_ENTRY), "deploy", node, "--no-ask-become-pass",
            *extra]


def parse_recap(node: str, lines: list[str]) -> dict[str, int] | None:
    """Counters of `node` in the PLAY RECAP, or None when the recap did not show it."""
    found = None
    for line in lines:
        match = RECAP.match(line.strip())
        if match and match.group("host") == node:
            found = {key: int(match.group(key)) for key in ("ok", "changed", "unreachable",
                                                             "failed")}
    return found


def run_step(paths: Paths, node: str, step: str, extra: tuple[str, ...],
             env: dict[str, str]) -> Result:
    """Run one deploy pass, echo it and append it to `logs/apply-<node>.log`."""
    argv = deploy_argv(node, extra)
    say(f"--- {node}: {step} (redemoinho deploy {node} {' '.join(argv[6:])})")
    lines: list[str] = []
    fd = os.open(paths.apply_log(node), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as log:
        log.write(f"### {time.strftime('%Y-%m-%dT%H:%M:%S')} {step}\n")
        proc = subprocess.Popen(argv, env=env, cwd=str(lab_instance.REPO),
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True)
        assert proc.stdout is not None
        for line in proc.stdout:
            sys.stdout.write(line)
            sys.stdout.flush()
            log.write(line)
            lines.append(line)
        code = proc.wait()
    counts = parse_recap(node, lines)
    result = Result(node, step, code)
    if counts:
        result.recap = True
        result.ok, result.changed = counts["ok"], counts["changed"]
        result.unreachable, result.failed = counts["unreachable"], counts["failed"]
    return result


def select_nodes(topology: Topology, node: str | None) -> list[str]:
    if node is None:
        return [name for name in ORDER if name in topology.names()]
    topology.node(node)
    return [node]


def edge_result(node: str, step: str, changes: list[str]) -> Result:
    """A lab step outside Ansible, counted like a pass (changed = what it changed)."""
    for change in changes:
        say(f"    {node}: {change}")
    return Result(node, step, 0, ok=1, changed=len(changes), recap=True)


class Run:
    """One `apply`: the results so far and the Ansible passes, each with a fresh instance."""

    def __init__(self, topology: Topology, paths: Paths, env: dict[str, str]):
        self.topology, self.paths, self.env = topology, paths, env
        self.results: list[Result] = []

    def ok(self) -> bool:
        return all(item.good for item in self.results)

    def deploy(self, node: str, step: str, extra: tuple[str, ...]) -> bool:
        via = lab_edge.refresh_instance(self.topology, self.paths)
        say(f"--- {node}: conexão pela {'tailnet' if node in via else 'gerência'}")
        result = run_step(self.paths, node, step, extra, self.env)
        self.results.append(result)
        return result.good

    def step(self, node: str, step: str, action) -> bool:
        say(f"--- {node}: {step}")
        try:
            changes = action()
        except (lab_edge.EdgeError, lab_house.HouseError, lab_ssh.SshError,
                lab_controller.ControllerError, lab_desktop.DesktopError,
                lab_android.AndroidError) as exc:
            say(f"    falhou: {exc}")
            self.results.append(Result(node, step, 1))
            return False
        self.results.append(edge_result(node, step, changes))
        return True


def _vps_edge(run: Run, topology: Topology, paths: Paths) -> dict[str, int] | None:
    """VPS from empty to the tailnet: bootstrap, roles, Headscale users, controller, `tailnet`."""
    if not run.step("vps", "preparo", lambda: lab_edge.prepare(topology, paths, "vps")):
        return None
    for step, extra in PASSES["vps"]:
        if not run.deploy("vps", step, extra):
            return None
    users: dict[str, int] = {}

    def controller() -> list[str]:
        users.update(lab_edge.headscale_users(topology, paths))
        ip, joined = lab_edge.join_controller(topology, paths, users)
        return [f"controlador na tailnet ({ip})"] if joined else []

    if not run.step("vps", "controlador", controller):
        return None
    if lab_edge.vps_ip(topology, paths) is None and not run.deploy("vps", *TAILNET_PASS):
        return None

    def record() -> list[str]:
        ip = lab_edge.vps_ip(topology, paths)
        if ip is None:
            raise lab_edge.EdgeError("a VPS não aparece com tag:proxy depois do role tailnet")
        known = lab_instance.tailnet_ips(paths).get("vps")
        lab_edge.record_ip(paths, "vps", ip)
        return [] if known == ip else [f"VPS na tailnet ({ip})"]

    return users if run.step("vps", "tailnet", record) else None


def _vps_lock(run: Run, topology: Topology, paths: Paths) -> bool:
    """Roles again by tailnet (real addresses), then `ssh_lock` once; the lock is recorded."""
    if not run.deploy("vps", "roles", ()):
        return False
    state = lab_state.read_state(paths)
    if state.get("ssh_lock"):
        say("--- vps: ssh_lock já aplicado nesta VPS (lab.json); pulo")
        return True
    if not lab_controller.reachable(paths, lab_instance.tailnet_ips(paths)["vps"]):
        say("--- vps: o controlador não alcança a 22 da VPS pela tailnet; ssh_lock não roda")
        run.results.append(Result("vps", "ssh_lock", 1))
        return False
    if not run.deploy("vps", *LOCK_PASS):
        return False
    state = lab_state.read_state(paths)
    state["ssh_lock"] = True
    lab_state.write_state(paths, state)
    return True


def _house(run: Run, topology: Topology, paths: Paths, name: str, users: dict[str, int]) -> bool:
    """NAS or desktop: preparation, passes and the join with its tag; the NAS ends with the house
    (slice 4: AdGuard with its tailnet address and the first `caddy-sync`)."""
    for step, extra in PASSES[name]:
        if step == "roles" and name == "nas" and not (
                run.step(name, "preparo", lambda: lab_edge.prepare(topology, paths, name))
                and run.step(name, "casa: preparo", lambda: lab_house.prepare(topology, paths))):
            return False
        if step == "roles" and name == "desktop" and not run.step(
                name, "checkout", lambda: lab_desktop.publish_checkout(topology, paths)):
            return False
        if not run.deploy(name, step, extra):
            return False
    if name == "desktop" and not run.step(name, "preparo",
                                          lambda: lab_edge.prepare(topology, paths, name)):
        return False

    def join() -> list[str]:
        ip, joined = lab_edge.join_node(topology, paths, name, users)
        return [f"{name} na tailnet ({ip})"] if joined else []

    if not run.step(name, "tailnet", join):
        return False
    if name == "desktop":
        # Slice 5: the headless Sway session, then the phone (Waydroid, lab CA, APK) on top of it.
        return (run.step(name, "sessão Sway", lambda: lab_desktop.session(topology, paths))
                and run.step(name, "celular", lambda: lab_android.prepare(topology, paths)))
    return name != "nas" or run.step(name, "casa", lambda: lab_house.finish(topology, paths))


def apply(topology: Topology, paths: Paths, node: str | None = None) -> int:
    names = select_nodes(topology, node)
    if os.geteuid() == 0:
        raise ApplyError("recuso rodar como root: o apply usa root só dentro das VMs")
    tools = missing_tools()
    if tools:
        raise ApplyError(f"faltam {', '.join(tools)} (deps/arch/core.txt e deps/arch/security.txt)")
    if not lab_state.unix_sockets_allowed():
        raise ApplyError("o sistema recusa socket unix (sandbox?); o ssh-agent do lab precisa "
                         "dele: rode o lab fora desse sandbox")
    alive = lab_state.running(paths, topology.names())
    state = lab_state.read_state(paths)
    ports = {name: state.get("nodes", {}).get(name, {}).get("port") for name in topology.names()}
    ports = {name: port for name, port in ports.items() if name in alive and isinstance(port, int)}
    down = [name for name in names if name not in ports]
    if down:
        raise ApplyError(f"fora do ar: {', '.join(down)}; `{PROG} up` primeiro")
    if not isinstance(state.get("edge_port"), int):
        raise ApplyError(f"o lab subiu sem a porta da borda (fatia 3); `{PROG} down` e "
                         f"`{PROG} up` religam as VMs com ela, sem apagar discos")
    os.umask(0o077)
    if lab_instance.ensure(topology, paths, ports):
        say("instância: chave age e cofre sops do lab gerados")
    say(f"instância sintética: {paths.instance}; AT_WS_CONFIG={paths.config_file}")
    if lab_instance.tailnet_ips(paths).get("controller"):
        for started in lab_controller.start(topology, paths):
            say(f"controlador: {started}")
    via = lab_edge.refresh_instance(topology, paths)
    silent = [name for name in names if name not in via
              and not lab_state.ssh_banner(ports[name], timeout=3)]
    if silent:
        raise ApplyError(f"ssh ainda não responde em {', '.join(silent)} (o Arch leva uns 50 s "
                         f"após o boot; pela tailnet, a VPS precisa do Headscale no ar); "
                         f"veja `{PROG} status`")
    env = deploy_env(paths)
    lab_state.ensure_private_dir(paths.ansible_home)
    ensure_collections(paths, env)
    agent = start_agent(paths)
    run = Run(topology, paths, env)
    try:
        users: dict[str, int] | None = None
        if "vps" in names:
            users = _vps_edge(run, topology, paths)
        else:
            box: dict[str, int] = {}

            def load() -> list[str]:
                box.update(lab_edge.headscale_users(topology, paths))
                return []

            users = box if run.step("vps", "usuários do Headscale", load) else None
        if users is not None:
            for name in (n for n in ("nas", "desktop") if n in names):
                if not _house(run, topology, paths, name, users):
                    break
            if "vps" in names and run.ok():
                _vps_lock(run, topology, paths)
    finally:
        stop_agent(agent, paths)
    return summary(paths, run.results)


def deploy_once(topology: Topology, paths: Paths, node: str, step: str,
                extra: tuple[str, ...]) -> Result:
    """One deploy pass outside `apply` (the house test sends the revocation by `--tags panel`)."""
    lab_edge.refresh_instance(topology, paths)
    env = deploy_env(paths)
    lab_state.ensure_private_dir(paths.ansible_home)
    ensure_collections(paths, env)
    agent = start_agent(paths)
    try:
        return run_step(paths, node, step, extra, env)
    finally:
        stop_agent(agent, paths)


def summary(paths: Paths, results: list[Result]) -> int:
    say("")
    say("resumo do apply:")
    for item in results:
        if item.recap:
            mark = "ok" if item.good else "FALHOU"
            say(f"  {item.node:<8} {item.step:<22} {mark:<7} ok={item.ok} changed={item.changed} "
                f"unreachable={item.unreachable} failed={item.failed}")
        else:
            say(f"  {item.node:<8} {item.step:<22} FALHOU  saída {item.code}, sem PLAY RECAP "
                f"(veja {paths.apply_log(item.node)})")
    bad = [item for item in results if not item.good]
    if bad:
        return 1
    total = sum(item.changed for item in results)
    say(f"changed total: {total}" + (" (convergido)" if total == 0 else
                                     "; a próxima rodada deve ficar changed=0"))
    return 0
