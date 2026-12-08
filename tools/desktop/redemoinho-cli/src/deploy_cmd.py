"""`redemoinho deploy <host>`: one command for the whole deploy of a machine.

The engine is Ansible; this module is only the shell around it. It does what used to be typed by hand
before each deploy: check the preconditions, push the instance, make sure the core is on GitHub, and run
the host playbook with the administrator password asked once (`-K`: in memory, never in argv,
environment or log).

Layout: the playbooks and roles are the public `ansible/`; the instance (`<deploy.root>/ansible/inventory`)
supplies only inventory, `host_vars`, `group_vars` and the NAS manifest. `tools/` does not import
`ansible/files/`; the playbook is run as a subprocess.

The VPS house values (domain, IPs, users and suite apps) are read from `instance/redemoinho.conf`
and passed as `-e @<temporary file>`; the instance host_vars keeps only structure. The temporary
file is 0600, lives outside the repository and is removed after the playbook.

Config (`~/.config/ai-workspace/config.yaml`), all optional:

    deploy:
      root: instance            # where the instance data lives, relative to the checkout
      hosts:
        nas:
          playbook: ansible/playbooks/nas.yml    # public playbook, relative to the checkout
          inventory: instance/ansible/inventory  # relative to the checkout (no `dir`)
          workdir: ansible                       # cwd of ansible-playbook, relative to the checkout
          limit: nas                             # --limit, so the shared inventory runs one host
          ssh: true                              # false = local connection, no SSH agent needed
          repos:                                 # instance: pushed before apply; core: on GitHub
            - instance
            - core
          # With `dir`, `inventory` is relative to <root>/<dir>/ansible (the legacy host layout).

Environment: REDEMOINHO_ROOT (default: the checkout this CLI runs from).
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import deploy_vars
import lib
import values_cmd
from i18n import t

PROGRAM = "redemoinho deploy"
CLI_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ROOT = "instance"
# The hosts the CLI knows (docs/architecture.md: nas, vps, desktop). `dir` and the rest can be overridden in config.
DEFAULT_HOSTS = {
    # The NAS and the VPS are pure Ansible: public playbook, instance inventory and variables only.
    "nas": {"playbook": "ansible/playbooks/nas.yml", "inventory": "instance/ansible/inventory",
            "workdir": "ansible", "limit": "nas", "ssh": True, "repos": ["instance", "core"]},
    "vps": {"playbook": "ansible/playbooks/site.yml", "inventory": "instance/ansible/inventory",
            "workdir": "ansible", "limit": "vps", "ssh": True, "repos": []},
    # The desktop still keeps its inventory folder in the instance host tree.
    "desktop": {"dir": "hosts/desktop", "ssh": False, "repos": [],
                "playbook": "ansible/playbooks/site.yml", "inventory": "inventory",
                "workdir": "ansible"},
}
REPOS = ("instance", "core")
# Reuse one SSH connection for the whole run (and the next few minutes); not a secret.
SSH_ARGS = "-o ControlMaster=auto -o ControlPersist=10m"


def checkout_root():
    return Path(os.environ.get("REDEMOINHO_ROOT") or CLI_ROOT.parent.parent.parent)


def settings():
    """Hosts and root, defaults overridden by the `deploy:` section of the config."""
    section = lib.read_config().get("deploy")
    section = section if isinstance(section, dict) else {}
    root = section.get("root") if isinstance(section.get("root"), str) else DEFAULT_ROOT
    hosts = {name: dict(spec) for name, spec in DEFAULT_HOSTS.items()}
    custom = section.get("hosts")
    if isinstance(custom, dict):
        for name, spec in custom.items():
            if isinstance(spec, dict):
                merged = {"dir": f"hosts/{name}", "ssh": True, "repos": []}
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


def say(key, **kw):
    print(t(key, **kw))


def warn(key, **kw):
    print(t(key, **kw), file=sys.stderr)


def git(path, *args, capture=True):
    return subprocess.run(["git", "-C", str(path), *args], capture_output=capture, text=True,
                          check=False)


def ahead(path):
    """Commits not yet on the upstream, or None when it cannot be told (no upstream, not a repo)."""
    result = git(path, "rev-list", "--count", "@{u}..HEAD")
    text = result.stdout.strip()
    return int(text) if result.returncode == 0 and text.isdigit() else None


def parse(argv):
    """(host, check, tags, login_user, ask_become) or an int exit code (0 for help, 2 for a usage error)."""
    host, check, tags, login_user, ask_become = None, False, None, None, True
    args = list(argv)
    while args:
        arg = args.pop(0)
        if arg in ("-h", "--help"):
            say("deploy.help", program=PROGRAM)
            return 0
        if arg == "--check":
            check = True
        elif arg in ("-K", "--ask-become-pass"):
            ask_become = True
        elif arg == "--no-ask-become-pass":
            ask_become = False
        elif arg == "--tags":
            if not args:
                warn("deploy.unknown_option", option=arg, program=PROGRAM)
                return 2
            tags = args.pop(0)
        elif arg == "--login-user":
            if not args:
                warn("deploy.unknown_option", option=arg, program=PROGRAM)
                return 2
            login_user = args.pop(0)
            if not login_user:
                warn("deploy.unknown_option", option=arg, program=PROGRAM)
                return 2
        elif arg.startswith("-"):
            warn("deploy.unknown_option", option=arg, program=PROGRAM)
            return 2
        elif host is None:
            host = arg
        else:
            warn("deploy.usage", program=PROGRAM)
            return 2
    if host is None:
        warn("deploy.usage", program=PROGRAM)
        return 2
    return host, check, tags, login_user, ask_become


def agent_ready():
    """True when ssh-agent holds at least one key (`ssh-add -l` exits 0)."""
    try:
        return subprocess.run(["ssh-add", "-l"], capture_output=True, check=False).returncode == 0
    except OSError:
        return False


def verify_repos(repos, paths, check):
    """Stop before touching anything when the core is not on GitHub; warn on uncommitted work."""
    for repo in repos:
        dirty = [line for line in git(paths[repo], "status", "--porcelain",
                                      "--untracked-files=no").stdout.splitlines() if line.strip()]
        if dirty:
            warn("deploy.dirty", repo=repo, count=len(dirty))
        count = ahead(paths[repo]) if repo == "core" else None
        if repo == "core" and count:
            if not check:
                warn("deploy.core_ahead", count=count)
                return 1
            warn("deploy.core_ahead_check", count=count)
    return 0


def house_extra_vars():
    """(extra-vars dict, error code): the VPS values rendered from `instance/redemoinho.conf`.

    The instance root follows `redemoinho vars` (REDEMOINHO_ROOT + `deploy.root`), so the conf
    is the same file the CLI writes. A missing key stops before the push and names only the key.
    """
    instance = values_cmd.instance_root()
    conf = instance / values_cmd.FILE_NAME
    try:
        _, values = values_cmd.load_document(instance)
        return deploy_vars.extra_vars(values), 0
    except deploy_vars.MissingHouseValue as error:
        warn("deploy.missing_house_value", path=str(conf), keys=", ".join(error.keys))
    except deploy_vars.InvalidHouseValue as error:
        warn("deploy.invalid_house_value", path=str(conf), key=error.key, expected=error.expected)
    except ValueError:
        warn("deploy.broken_conf", path=str(conf))
    return None, 1


def write_extra_vars(mapping):
    """(path, error code): the temporary `-e @file`, or a clear failure when it cannot be written."""
    try:
        return deploy_vars.write_extra_vars(mapping), 0
    except OSError:
        warn("deploy.extra_vars_write_failed")
        return None, 1


def push_instance(repos, paths, check):
    """Push the instance so the host can `pull --ff-only`; a check never writes, so it only reports."""
    if "instance" not in repos:
        return 0
    count = ahead(paths["instance"])
    if check:
        if count:
            say("deploy.push_skipped_check", count=count)
        return 0
    say("deploy.pushing", count=count if count is not None else "?")
    if git(paths["instance"], "push", capture=False).returncode != 0:
        warn("deploy.push_failed")
        return 1
    return 0


def run(host, check, tags, login_user=None, ask_become=True):
    root = checkout_root()
    deploy_root, hosts = settings()
    if host not in hosts:
        warn("deploy.unknown_host", host=host, hosts=", ".join(sorted(hosts)))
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
            warn("deploy.no_playbook", path=str(needed))
            return 1
    if shutil.which("ansible-playbook") is None:
        warn("deploy.no_ansible")
        return 1
    if spec.get("ssh", True) and not agent_ready():
        warn("deploy.no_agent")
        return 1
    # The VPS values live only in the conf; render them before touching git or the host.
    extra = None
    if host == "vps":
        extra, code = house_extra_vars()
        if code:
            return code
    repos = [r for r in spec.get("repos", []) if r in REPOS]
    paths = {"instance": root / deploy_root, "core": root}
    code = verify_repos(repos, paths, check) or push_instance(repos, paths, check)
    if code:
        return code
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
    # sem editar valor pessoal e sem passo manual (`-e ansible_user=<antiga>`).
    if login_user:
        argv += ["-e", f"ansible_user={login_user}"]
    env = dict(os.environ)
    env.setdefault("ANSIBLE_SSH_ARGS", SSH_ARGS)
    config = workdir / "ansible.cfg"
    if config.is_file():
        env["ANSIBLE_CONFIG"] = str(config)
    extra_file = None
    if extra is not None:
        extra_file, code = write_extra_vars(extra)
        if code:
            return code
        argv += ["-e", f"@{extra_file}"]
    say("deploy.running", host=host, mode=t("deploy.mode_check" if check else "deploy.mode_apply"))
    try:
        return subprocess.run(argv, cwd=str(workdir), env=env, check=False).returncode
    finally:
        if extra_file is not None:
            try:
                extra_file.unlink()
            except OSError:
                pass


def main(argv=None):
    parsed = parse(sys.argv[1:] if argv is None else argv)
    if isinstance(parsed, int):
        return parsed
    return run(*parsed)
