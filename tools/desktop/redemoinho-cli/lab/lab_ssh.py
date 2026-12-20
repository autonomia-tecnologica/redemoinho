"""SSH of the lab into its VMs: the single owner of the client argv and of remote commands.

Always the lab key and the lab `known_hosts`, `-F /dev/null` and no agent: by the management port on
127.0.0.1 until the controller reaches the node by tailnet, then by the node's tailnet address
through the controller's userspace tailscaled (`tailscale nc` as ProxyCommand). After the
`ssh_lock` the management port of the VPS refuses, so the tailnet path is the only one left.
Commands go as one script on stdin (`bash -s`), never as argv with values in it.
"""
from __future__ import annotations

import subprocess

import lab_controller
import lab_state
from lab_state import Paths
from lab_topology import Topology


class SshError(RuntimeError):
    """The node cannot be reached or the remote command failed; the message is for the person."""


def ssh_argv(paths: Paths, port: int, user: str, command: list[str],
             tailnet_ip: str | None = None) -> list[str]:
    """SSH with the lab key and known_hosts only (no host config): by the management port on
    127.0.0.1, or by the node's tailnet address through the controller (`tailscale nc`)."""
    route = ["-p", str(port), f"{user}@127.0.0.1"]
    if tailnet_ip:
        route = ["-o", f"ProxyCommand={lab_controller.proxy_command(paths)}", "-p", "22",
                 f"{user}@{tailnet_ip}"]
    return ["ssh", "-F", "/dev/null", "-i", str(paths.ssh_key), "-o", "IdentitiesOnly=yes",
            "-o", "IdentityAgent=none", "-o", f"UserKnownHostsFile={paths.known_hosts}",
            "-o", "StrictHostKeyChecking=accept-new", "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=10", *route, *command]


def node_argv(topology: Topology, paths: Paths, name: str, command: list[str],
              mgmt: bool = False) -> list[str]:
    """SSH argv for a running node: by tailnet when the controller reaches it, else management."""
    node = topology.node(name)
    alive = lab_state.running(paths, topology.names())
    if node.name not in alive:
        raise SshError(f"{node.name} não está no ar")
    port = lab_state.read_state(paths).get("nodes", {}).get(node.name, {}).get("port")
    if not isinstance(port, int):
        raise SshError(f"{node.name} sem porta de gerência no lab.json")
    tailnet = None if mgmt else lab_controller.via_tailnet(topology, paths, node.name).get(node.name)
    return ssh_argv(paths, port, topology.user, command, tailnet)


def run(topology: Topology, paths: Paths, name: str, script: str, mgmt: bool = False,
        check: bool = True, timeout: float = 600) -> subprocess.CompletedProcess:
    """Run `script` with bash on the node (stdin), as the lab user; `sudo` inside when needed."""
    argv = node_argv(topology, paths, name, ["bash", "-s"], mgmt)
    result = subprocess.run(argv, input=script, capture_output=True, text=True, timeout=timeout)
    if check and result.returncode != 0:
        raise SshError(f"{name}: comando remoto falhou (saída {result.returncode}): "
                       f"{(result.stderr or result.stdout).strip()[-500:]}")
    return result
