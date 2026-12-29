"""Public names of the CLI are English (arch-057).

The list is closed on purpose: a new command or subcommand also needs the architect's approval
(har-206), so it is added here in the same change.
"""
import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
CLI = REPO / "tools" / "desktop" / "redemoinho-cli"

APPROVED = {
    "3d",
    "atchi",
    "backlog",
    "backlog add",
    "backlog check",
    "backlog dir",
    "backlog discard",
    "backlog done",
    "backlog handoff",
    "backlog list",
    "backlog parallel",
    "backlog queue",
    "backlog release",
    "backlog set",
    "backlog show",
    "backlog spaces",
    "backlog take",
    "completion",
    "completion bash",
    "completion fish",
    "completion install",
    "completion zsh",
    "crossing",
    "crossing serve",
    "crossing settings",
    "auth",
    "auth login",
    "auth logout",
    "auth status",
    "status",
    "logs",
    "ssh",
    "ssh nas",
    "scp",
    "decisions",
    "decisions check",
    "decisions context",
    "decisions import",
    "decisions open",
    "decisions report",
    "decisions review",
    "decisions summary",
    "decisions topic",
    "deploy",
    "deploy desktop",
    "deploy nas",
    "deploy vps",
    "device",
    "device approve",
    "device deny",
    "device list",
    "doctor",
    "emulation",
    "emulation build",
    "emulation run",
    "get",
    "harness",
    "harness approve",
    "harness config",
    "harness explain",
    "harness install",
    "harness list",
    "harness pending",
    "harness propose",
    "harness reject",
    "harness remove",
    "harness render",
    "harness update",
    "hooks",
    "hooks install",
    "install",
    "lab",
    "lab apply",
    "lab destroy",
    "lab down",
    "lab logs",
    "lab plan",
    "lab ssh",
    "lab status",
    "lab test",
    "lab up",
    "logo",
    "pii-scan",
    "publish",
    "secrets",
    "secrets generate",
    "secrets import",
    "secrets request",
    "reminder",
    "reminder add",
    "set",
    "teach",
    "teach doctor",
    "teach edit",
    "teach final",
    "teach list",
    "teach media",
    "teach new",
    "teach polish",
    "teach pool",
    "teach record",
    "teach scene",
    "teach script",
    "teach start",
    "teach status",
    "teach stop",
    "teach subtitles",
    "theme",
    "triage",
    "unset",
    "vars",
    "vars get",
    "vars list",
    "vars set",
    "vars unset",
    "vm",
    "vm click",
    "vm install",
    "vm key",
    "vm list",
    "vm live",
    "vm mounts",
    "vm move",
    "vm path",
    "vm screenshot",
    "vm shared",
    "vm start",
    "vm status",
    "vm stop",
    "vm type",
    "vm view",
    "waydroid-helper",
    "waydroid-helper install",
    "waydroid-helper launch",
    "waydroid-helper list",
    "waydroid-helper status",
    "waydroid-helper test",
    "web-helper",
}


def manifests():
    core = json.loads((CLI / "commands.json").read_text(encoding="utf-8"))
    yield core
    for folder in core["extensions"]:
        yield json.loads((REPO / folder / "redemoinho-extension.json").read_text(encoding="utf-8"))


def public_names():
    for manifest in manifests():
        for name, entry in manifest["commands"].items():
            yield name
            for sub in entry.get("subcommands", {}):
                yield f"{name} {sub}"


def argument_names(node):
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from argument_names(value)


class EnglishNames(unittest.TestCase):
    def test_commands_and_subcommands_are_approved(self):
        self.assertEqual(sorted(set(public_names()) - APPROVED), [])

    def test_placeholders_and_flags_are_ascii(self):
        for manifest in manifests():
            for name, entry in manifest["commands"].items():
                for key in argument_names(entry.get("args", {})):
                    self.assertTrue(re.fullmatch(r"[\x20-\x7e]+", key), f"{name}: {key}")


if __name__ == "__main__":
    unittest.main()
