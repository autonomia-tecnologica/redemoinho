"""`redemoinho deploy <host>`: one command for the whole deploy of a machine.

The engine is Ansible; this module is only the shell around it. It checks the preconditions and runs the
host playbook with the administrator password asked once (`-K`: in memory, never in argv, environment or
log). There is no git in the server path: the playbook publishes the working-tree artifact from this
checkout, so the desktop is the only machine that clones.

Layout: the playbooks and roles are the public `ansible/`; the instance (`<deploy.root>/ansible/inventory`)
supplies only inventory, `host_vars`, `group_vars` and the NAS manifest. `tools/` does not import
`ansible/files/`; the playbook is run as a subprocess.

The VPS house values (domain, IPs, users and suite apps) are read from `instance/redemoinho.yaml`
and passed as `-e @<temporary file>`; the instance host_vars keeps only structure. The temporary
file is 0600, lives outside the repository and is removed after the playbook.

Config (`~/.config/forced-harness/config.yaml`), all optional:

    deploy:
      root: instance            # where the instance data lives, relative to the checkout
      hosts:
        nas:
          playbook: ansible/playbooks/nas.yml    # public playbook, relative to the checkout
          inventory: instance/ansible/inventory  # relative to the checkout (no `dir`)
          workdir: ansible                       # cwd of ansible-playbook, relative to the checkout
          limit: nas                             # --limit, so the shared inventory runs one host
          ssh: true                              # false = local connection, no SSH agent needed
          # With `dir`, `inventory` is relative to <root>/<dir>/ansible (the legacy host layout).

Extension of the CLI: it imports only `redemoinho_cli.ext.api`.

Environment: REDEMOINHO_ROOT (default: the checkout this CLI runs from).
"""
import os
import shutil
import subprocess
from pathlib import Path

from redemoinho_cli.ext import api
from redemoinho_deploy import house_vars, plan

PROGRAM = "redemoinho deploy"
DEFAULT_ROOT = "instance"
# The hosts the CLI knows (docs/architecture.md: nas, vps, desktop). `dir` and the rest can be overridden in config.
DEFAULT_HOSTS = {
    # The NAS and the VPS are pure Ansible: public playbook, instance inventory and variables only.
    "nas": {"playbook": "ansible/playbooks/nas.yml", "inventory": "instance/ansible/inventory",
            "workdir": "ansible", "limit": "nas", "ssh": True},
    "vps": {"playbook": "ansible/playbooks/site.yml", "inventory": "instance/ansible/inventory",
            "workdir": "ansible", "limit": "vps", "ssh": True},
    # The desktop still keeps its inventory folder in the instance host tree.
    "desktop": {"dir": "hosts/desktop", "ssh": False,
                "playbook": "ansible/playbooks/site.yml", "inventory": "inventory",
                "workdir": "ansible"},
}
# Reuse one SSH connection for the whole run (and the next few minutes); not a secret.
SSH_ARGS = "-o ControlMaster=auto -o ControlPersist=10m"


def session_socket():
    """Socket of the session node `redemoinho auth login` starts, while it is up."""
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    path = Path(runtime) / "redemoinho" / "tailnet.sock" if runtime else None
    return path if path and path.exists() else None


def settings():
    """Hosts and root, defaults overridden by the `deploy:` section of the config."""
    section = api.config_section("deploy")
    root = section.get("root") if isinstance(section.get("root"), str) else DEFAULT_ROOT
    hosts = {name: dict(spec) for name, spec in DEFAULT_HOSTS.items()}
    custom = section.get("hosts")
    if isinstance(custom, dict):
        for name, spec in custom.items():
            if isinstance(spec, dict):
                merged = {"dir": f"hosts/{name}", "ssh": True}
                merged.update(hosts.get(name, {}))
                merged.update(spec)
                # A host moved back to the legacy `<root>/<dir>/ansible` layout keeps its own
                # inventory and playbook unless the config says otherwise.
                if spec.get("dir"):
                    merged.setdefault("inventory", "inventory.yml")
                    if "workdir" not in spec:
                        merged.pop("workdir", None)
                hosts[name] = merged
    return root, hosts


def say(ctx, key, **kw):
    ctx.out.say(ctx.t(key, **kw))


def warn(ctx, key, **kw):
    ctx.out.err(ctx.t(key, **kw))


def parse(ctx, argv):
    """(host, check, tags, login_user, ask_become) or an int exit code (0 for help, 2 for a usage error)."""
    host, check, tags, login_user, ask_become = None, False, None, None, True
    args = list(argv)
    while args:
        arg = args.pop(0)
        if arg in ("-h", "--help"):
            say(ctx, "deploy.usage", program=PROGRAM)
            return 0
        if arg == "--check":
            check = True
        elif arg in ("-K", "--ask-become-pass"):
            ask_become = True
        elif arg == "--no-ask-become-pass":
            ask_become = False
        elif arg == "--tags":
            if not args:
                warn(ctx, "deploy.unknown_option", option=arg, program=PROGRAM)
                return 2
            tags = args.pop(0)
        elif arg == "--login-user":
            if not args:
                warn(ctx, "deploy.unknown_option", option=arg, program=PROGRAM)
                return 2
            login_user = args.pop(0)
            if not login_user:
                warn(ctx, "deploy.unknown_option", option=arg, program=PROGRAM)
                return 2
        elif arg.startswith("-"):
            warn(ctx, "deploy.unknown_option", option=arg, program=PROGRAM)
            return 2
        elif host is None:
            host = arg
        else:
            warn(ctx, "deploy.usage", program=PROGRAM)
            return 2
    if host is None:
        warn(ctx, "deploy.usage", program=PROGRAM)
        return 2
    return host, check, tags, login_user, ask_become


def agent_ready():
    """True when ssh-agent holds at least one key (`ssh-add -l` exits 0)."""
    try:
        return subprocess.run(["ssh-add", "-l"], capture_output=True, check=False).returncode == 0
    except OSError:
        return False


def house_extra_vars(ctx):
    """(extra-vars dict, error code): the VPS values rendered from `instance/redemoinho.yaml`.

    The instance root follows `redemoinho vars` (REDEMOINHO_ROOT + `deploy.root`), so the conf
    is the same file the CLI writes. A missing key stops before the playbook and names only the key.
    """
    instance = api.house_values.instance_root()
    conf = instance / api.house_values.FILE_NAME
    try:
        _, values = api.house_values.load_document(instance)
        return house_vars.extra_vars(values), 0
    except house_vars.MissingHouseValue as error:
        warn(ctx, "deploy.missing_house_value", path=str(conf), keys=", ".join(error.keys))
    except house_vars.InvalidHouseValue as error:
        warn(ctx, "deploy.invalid_house_value", path=str(conf), key=error.key, expected=error.expected)
    except ValueError:
        warn(ctx, "deploy.broken_conf", path=str(conf))
    return None, 1


def write_extra_vars(ctx, mapping):
    """(path, error code): the temporary `-e @file`, or a clear failure when it cannot be written."""
    try:
        return house_vars.write_extra_vars(mapping), 0
    except OSError:
        warn(ctx, "deploy.extra_vars_write_failed")
        return None, 1


def run(ctx, host, check, tags, login_user=None, ask_become=True):
    root = api.checkout_root()
    deploy_root, hosts = settings()
    if host not in hosts:
        warn(ctx, "deploy.unknown_host", host=host, hosts=", ".join(sorted(hosts)))
        return 2
    spec = hosts[host]
    ansible_dir = (
        root / deploy_root / spec["dir"] / "ansible" if spec.get("dir") else root / "ansible"
    )
    playbook = root / spec["playbook"] if spec.get("playbook") else ansible_dir / "site.yml"
    raw_inventory = spec.get("inventory", "inventory.yml")
    if spec.get("dir"):
        inventory = ansible_dir / raw_inventory
    elif "/" not in raw_inventory:
        # No `dir`: a bare name (`inventory`) is the instance inventory folder, the same place the
        # default uses; a path with `/` is relative to the checkout.
        inventory = root / deploy_root / "ansible" / raw_inventory
    else:
        inventory = root / raw_inventory
    workdir = root / spec["workdir"] if spec.get("workdir") else ansible_dir
    for needed in (playbook, inventory):
        if not needed.exists():
            warn(ctx, "deploy.no_playbook", path=str(needed))
            return 1
    if shutil.which("ansible-playbook") is None:
        warn(ctx, "deploy.no_ansible")
        return 1
    # Logado (`redemoinho auth login`): o NAS entra pelo nó de sessão, sem chave nem senha de sudo.
    session = session_socket() if host == "nas" else None
    if session:
        ask_become = False
    if spec.get("ssh", True) and not session and not agent_ready():
        warn(ctx, "deploy.no_agent")
        return 1
    # The VPS values live only in the conf; render them before touching the host.
    extra = None
    plan_file = None
    if host == "vps":
        extra, code = house_extra_vars(ctx)
        if code:
            return code
    # The instance may declare extensions. The catalogs feed the render; the NAS manifest is
    # merged in memory and passed as a temporary file, so the extension fragment is never copied
    # into the instance.
    instance = api.house_values.instance_root()
    try:
        # Opt-in dos serviços: a instância liga pelo `SERVICES_ENABLED` do redemoinho.yaml; o
        # manifesto do host (stacks) e os catálogos de render são filtrados por essa lista.
        enabled = plan.services_enabled(instance)
        catalog_paths = plan.catalogs(root, instance)
        render_args = [arg for path in catalog_paths for arg in ("--extra-catalog", str(path))]
        render_args += [arg for name in (enabled or [""]) for arg in ("--enabled", name)]
        if host == "vps":
            extra = extra or {}
            extra["stacks_render_args"] = render_args
            extra["vps_services_enabled"] = list(enabled)
        if host == "nas":
            # A página apps. mora no NAS (arch-328): o apps.json sai do mesmo render, e os ícones das
            # extensões vão para a pasta de dados dela.
            extra = extra or {}
            extra["local_server_apps_render_args"] = render_args
            extra["local_server_apps_extra_icons"] = [str(path) for path in plan.icon_dirs(root, instance)]
            manifest_path = instance / "hosts" / host / "deploy.yaml"
            merged, _ = plan.merge_host(root, instance, host, manifest_path)
            if merged is not None:
                cat = plan.catalog(root)
                disabled = plan.disabled_services(merged, enabled, cat)
                merged = plan.filter_stacks(merged, enabled, cat)
                plan_file = plan.write_manifest(merged)
                extra = extra or {}
                extra["local_server_manifest_file"] = str(plan_file)
                extra["nas_services_enabled"] = list(enabled)
                extra["local_server_services_disabled"] = [
                    {"name": str(e.get("name")), "file": str(e.get("file")), "project": str(e.get("project") or e.get("name"))}
                    for e in disabled if isinstance(e, dict) and e.get("name")
                ]
    except plan.PlanError as error:
        if error.code:
            warn(ctx, error.code, **error.fields)
            return 1
        warn(ctx, "deploy.plan_error", message=str(error))
        return 1
    except OSError:
        warn(ctx, "deploy.extra_vars_write_failed")
        return 1
    argv = ["ansible-playbook", "-i", str(inventory), str(playbook)]
    # A senha do become é lida do terminal pelo próprio Ansible (`--ask-become-pass`); nunca vai
    # em argv, ambiente ou arquivo. Vale também no `--check`; `--no-ask-become-pass` só para
    # máquina com elevação sem senha.
    if ask_become:
        argv += ["--ask-become-pass"]
    if check:
        argv += ["--check", "--diff"]
    if spec.get("limit"):
        argv += ["--limit", spec["limit"]]
    if tags:
        argv += ["--tags", tags]
    # A primeira rodada da migração de login ainda roda na conta antiga; a flag vence o inventário
    # sem editar valor pessoal e sem passo manual (`-e ansible_user=<old>`).
    if login_user:
        argv += ["-e", f"ansible_user={login_user}"]
    # A sessão não cobre a VPS: o NAS não pede sudo lá. O digest que o NAS lê dela fica o que ele já tem.
    if session:
        argv += ["-e", "local_server_border_server_become=false"]
    env = dict(os.environ)
    env.setdefault("ANSIBLE_SSH_ARGS", SSH_ARGS)
    if session:
        # Sem conexão persistente: nada sobrevive ao `auth logout`.
        env["ANSIBLE_SSH_ARGS"] = ("-o ControlMaster=no -o ControlPath=none "
                                   f'-o "ProxyCommand=tailscale --socket={session} nc %h %p"')
    config = workdir / "ansible.cfg"
    if config.is_file():
        env["ANSIBLE_CONFIG"] = str(config)
    extra_file = None
    if extra is not None:
        extra_file, code = write_extra_vars(ctx, extra)
        if code:
            return code
        argv += ["-e", f"@{extra_file}"]
    say(ctx, "deploy.running", host=host, mode=ctx.t("deploy.mode_check" if check else "deploy.mode_apply"))
    try:
        return subprocess.run(argv, cwd=str(workdir), env=env, check=False).returncode
    finally:
        if extra_file is not None:
            try:
                extra_file.unlink()
            except OSError:
                pass
        if plan_file is not None:
            try:
                plan_file.unlink()
            except OSError:
                pass


def main(ctx, argv):
    parsed = parse(ctx, argv)
    if isinstance(parsed, int):
        return parsed
    return run(ctx, *parsed)
