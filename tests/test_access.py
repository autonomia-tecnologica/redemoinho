"""O modelo de acesso (access/) e o que precisa ser verdade sobre ele."""
import json
import re
import sys
import unittest
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from access.model import Grant, allows, load, tailnet_grants  # noqa: E402

POLICY = ROOT / "ansible/files/border-server/host/headscale/policy.hujson"
MODEL = load()
MACHINES = MODEL["machines"]
ACTIONS = sorted({a for rule in MODEL["rules"] for a in rule["actions"]})


def policy():
    text = re.sub(r"^\s*//.*$", "", POLICY.read_text(encoding="utf-8"), flags=re.M)
    return json.loads(re.sub(r",(\s*[}\]])", r"\1", text))


def can(person, machine, action, target="nas", **kw):
    return allows(MODEL, person, machine, action, target, **kw)


class Access(unittest.TestCase):
    def test_one_authority_and_it_is_a_trusted_device(self):
        holders = [m for m in MACHINES.values() if m.get("authority")]
        self.assertEqual(["trusted_device"], [m["role"] for m in holders])

    def test_only_authority_signs(self):
        for person, machine in product(MODEL["people"], MACHINES):
            for action in ("sign", "grant"):
                self.assertEqual((person, machine) == ("admin", "desktop"), can(person, machine, action))

    def test_admin_operations_need_a_trusted_device(self):
        for machine, data in MACHINES.items():
            for action in ("ssh", "sudo", "admin_web"):
                self.assertEqual(data["role"] == "trusted_device", can("admin", machine, action))

    def test_tv_only_reaches_apps(self):
        for person, action in product(MODEL["people"], ACTIONS):
            self.assertEqual(person != "agent" and action == "apps", can(person, "tv", action))

    def test_guest_only_reaches_apps(self):
        for machine, action in product(MACHINES, ACTIONS):
            if action != "apps":
                self.assertFalse(can("guest", machine, action))

    def test_unknown_is_denied(self):
        self.assertFalse(can("nobody", "desktop", "apps"))
        self.assertFalse(can("admin", "laptop", "apps"))
        self.assertFalse(can("admin", "desktop", "reboot"))
        self.assertFalse(can("admin", "desktop", "ssh", target="mars"))

    def test_agent_has_nothing_without_a_grant(self):
        for machine, action in product(MACHINES, ACTIONS):
            self.assertFalse(can("agent", machine, action, now=0))

    def test_agent_grant_is_exact_and_expires(self):
        grants = (Grant("ssh", "nas", "desktop", expires=100),)
        self.assertTrue(can("agent", "desktop", "ssh", grants=grants, now=99))
        self.assertFalse(can("agent", "desktop", "ssh", grants=grants, now=100))
        self.assertFalse(can("agent", "desktop", "ssh", grants=grants))
        self.assertFalse(can("agent", "desktop", "sudo", grants=grants, now=1))
        self.assertFalse(can("agent", "desktop", "ssh", target="vps", grants=grants, now=1))
        self.assertFalse(can("agent", "console", "ssh", grants=grants, now=1))

    def test_agent_grant_needs_authority_and_never_signs(self):
        self.assertFalse(can("agent", "desktop", "ssh", grants=(Grant("ssh", "nas", "phone", 9),), now=1))
        for action in MODEL["never_granted"]:
            self.assertFalse(can("agent", "desktop", action, grants=(Grant(action, "nas", "desktop", 9),), now=1))

    def test_tailnet_policy_is_the_projection_of_the_model(self):
        def key(grants):
            return sorted((tuple(g["src"]), tuple(sorted(g["dst"])), tuple(sorted(g["ip"]))) for g in grants)

        self.assertEqual(key(tailnet_grants(MODEL)), key(policy()["grants"]))

    def test_untrusted_devices_never_start_a_flow(self):
        untrusted = {r["tag"] for r in MODEL["roles"].values() if not r["trusted"] and "tag" in r}
        for grant in policy()["grants"]:
            self.assertFalse(untrusted & set(grant["src"]), grant)


if __name__ == "__main__":
    unittest.main()
