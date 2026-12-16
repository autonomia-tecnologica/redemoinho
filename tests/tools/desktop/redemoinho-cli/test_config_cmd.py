"""`redemoinho harness config` and `redemoinho harness update` (redemoinho_cli/features/harness/update.py).

Everything runs under a temporary HOME, AT_WS_CONFIG, WS_STATE and AT_HARNESS_DIR: nothing touches the
real ~/.config, ~/.local/share or ~/.claude. The CLI cases run the script as the launcher does.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
REDEMOINHO = ROOT / "redemoinho"
EXAMPLE = ROOT / "config" / "config.example.yaml"
sys.path.insert(0, str(ROOT))

from redemoinho_cli.features.harness import update as config_cmd  # noqa: E402
from redemoinho_cli.features.harness import policy as policy_files  # noqa: E402
from redemoinho_cli.base import yaml_min  # noqa: E402
from redemoinho_cli.base.i18n import t  # noqa: E402

EXAMPLE_TEXT = EXAMPLE.read_text(encoding="utf-8")
MISSING_KEY = "ask_gate: warn"


def without_line(text, line):
    return "\n".join(item for item in text.splitlines() if item != line) + "\n"


class PlanConfigTests(unittest.TestCase):
    def test_missing_key_is_listed_and_added_once(self):
        user = without_line(EXAMPLE_TEXT, MISSING_KEY)
        new_text, plan = config_cmd.plan_config(user, EXAMPLE_TEXT)
        self.assertEqual([(c["kind"], c["path"]) for c in plan.changes], [("key", ["ask_gate"])])
        self.assertEqual(plan.changes[0]["value"], "warn")
        self.assertIn(MISSING_KEY, new_text.splitlines())
        again, second = config_cmd.plan_config(new_text, EXAMPLE_TEXT)
        self.assertEqual(second.changes, [])
        self.assertEqual(again, new_text)

    def test_existing_values_are_kept(self):
        user = EXAMPLE_TEXT.replace("manage: true", "manage: false")
        new_text, _plan = config_cmd.plan_config(user, EXAMPLE_TEXT)
        new = yaml_min.loads(new_text)
        self.assertIs(new["manage"], False)

    def test_profiles_block_is_personal_and_never_offered(self):
        user = EXAMPLE_TEXT.split("\nprofiles:", 1)[0] + "\n"
        _new_text, plan = config_cmd.plan_config(user, EXAMPLE_TEXT)
        self.assertNotIn("profiles", [path for change in plan.changes for path in change["path"]])

    def test_the_example_against_itself_has_nothing_to_add(self):
        new_text, plan = config_cmd.plan_config(EXAMPLE_TEXT, EXAMPLE_TEXT)
        self.assertEqual((plan.changes, plan.manual), ([], []))
        self.assertEqual(new_text, EXAMPLE_TEXT)

    def test_unreadable_config_raises_without_writing(self):
        with self.assertRaises(ValueError):
            config_cmd.plan_config("ask_gate: [\n", EXAMPLE_TEXT)


class OfferedRegistryTests(unittest.TestCase):
    def test_round_trip_under_the_config_folder(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(
                os.environ, {"AT_WS_CONFIG": str(Path(tmp) / "config.yaml")}):
            self.assertEqual(config_cmd.load_offered(), set())
            config_cmd.save_offered(["a"])
            config_cmd.save_offered(["b", "a"])
            self.assertEqual(config_cmd.load_offered(), {"a", "b"})
            self.assertEqual(config_cmd.state_path(), Path(tmp) / "state" / "config-offered.json")

    def test_unreadable_registry_refuses(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(
                os.environ, {"AT_WS_CONFIG": str(Path(tmp) / "config.yaml")}):
            config_cmd.state_path().parent.mkdir(parents=True)
            config_cmd.state_path().write_text("nao e json", encoding="utf-8")
            with self.assertRaises(ValueError):
                config_cmd.load_offered()


class ProfileStepTests(unittest.TestCase):
    def test_drifted_profile_is_regenerated_and_then_clean(self):
        expected = {"env": {"ANTHROPIC_BASE_URL": "https://example.invalid"}}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"WS_STATE": tmp}), \
                mock.patch.object(config_cmd.store, "manage_enabled", return_value=True), \
                mock.patch.object(config_cmd.profiles, "profile_names", return_value=["claude"]), \
                mock.patch.object(config_cmd.settings, "expected_profile_settings", return_value=expected):
            path = config_cmd.settings.profile_settings_path("claude")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"stale": True}), encoding="utf-8")
            status, pending = config_cmd._profiles_step(apply=False)
            self.assertTrue(pending)
            self.assertEqual(status, 0)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"stale": True})
            config_cmd._profiles_step(apply=True)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), expected)
            self.assertEqual(config_cmd._profiles_step(apply=False), (0, False))


class CliTests(unittest.TestCase):
    """The launcher's path: `redemoinho harness config|update` under a temporary HOME."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.home = base / "home"
        self.home.mkdir()
        self.config = base / "config" / "config.yaml"
        self.config.parent.mkdir()
        self.harness = base / "installed-harness"
        self.source = base / "canonical" / "harness"
        self.source.mkdir(parents=True)
        (self.source / "enforced.yaml").write_text("regras: []\n", encoding="utf-8")
        self.env = dict(os.environ, HOME=str(self.home), AT_WS_CONFIG=str(self.config),
                        WS_STATE=str(base / "state-cache"), AT_HARNESS_DIR=str(self.harness),
                        AT_HARNESS_SOURCE=str(self.source), AT_WS_INSTALL_STATE=str(base / "install-state"))
        self.env.pop("WS_DIR", None)

    def tearDown(self):
        self._tmp.cleanup()

    def run_cli(self, *args, env=None):
        return subprocess.run([sys.executable, str(REDEMOINHO), "harness", *(args or ("config",))],
                              env=env or self.env, capture_output=True, text=True, timeout=120)

    def run_doctor(self):
        return subprocess.run([sys.executable, str(REDEMOINHO), "doctor"], env=self.env, capture_output=True, text=True,
                              timeout=120)

    def test_show_prints_the_path_and_the_effective_text(self):
        self.config.write_text("notifications: false\n", encoding="utf-8")
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(str(self.config), result.stdout)
        self.assertIn("notifications: false", result.stdout)

    def test_unknown_argument_is_a_usage_error(self):
        result = self.run_cli("nope")
        self.assertEqual(result.returncode, 2)
        self.assertIn("redemoinho harness", result.stderr)

    def test_config_update_adds_backs_up_and_is_idempotent(self):
        self.config.write_text(without_line(EXAMPLE_TEXT, MISSING_KEY), encoding="utf-8")
        shown = self.run_cli("update", "--dry-run")
        self.assertIn("ask_gate", shown.stdout)
        self.assertEqual(self.config.read_text(encoding="utf-8"), without_line(EXAMPLE_TEXT, MISSING_KEY))

        applied = self.run_cli("update")
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        self.assertIn(MISSING_KEY, self.config.read_text(encoding="utf-8").splitlines())
        backups = list(self.config.parent.glob("config.yaml.bak-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(encoding="utf-8"), without_line(EXAMPLE_TEXT, MISSING_KEY))
        self.assertTrue((self.config.parent / "state" / "config-offered.json").is_file())

        text_after_first_apply = self.config.read_text(encoding="utf-8")
        again = self.run_cli("update")
        self.assertIn(t("config.update.none"), again.stdout)
        self.assertEqual(self.config.read_text(encoding="utf-8"), text_after_first_apply)
        self.assertEqual(len(list(self.config.parent.glob("config.yaml.bak-*"))), 1)

    def test_apply_done_message_names_new_sessions_without_reload(self):
        self.config.write_text(without_line(EXAMPLE_TEXT, MISSING_KEY), encoding="utf-8")
        applied = self.run_cli("update")
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        self.assertIn(t("config.done"), applied.stdout)
        self.assertIn("sessões novas já leem a versão nova", applied.stdout)
        self.assertNotIn("reload", applied.stdout.lower())
        self.assertNotIn("recarregar", applied.stdout.lower())

    def test_update_installs_the_completion_shims_and_is_idempotent(self):
        zsh = self.home / ".local" / "share" / "zsh" / "site-functions" / "_redemoinho"
        bash = self.home / ".local" / "share" / "bash-completion" / "completions" / "redemoinho"
        shown = self.run_cli("update", "--dry-run")
        self.assertIn(t("config.completion.drift", path=str(zsh)), shown.stdout)
        self.assertIn(t("config.completion.drift", path=str(bash)), shown.stdout)
        self.assertFalse(zsh.exists())
        self.assertFalse(bash.exists())

        applied = self.run_cli("update")
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        self.assertIn("completion zsh --body", zsh.read_text(encoding="utf-8"))
        self.assertIn("completion bash --body", bash.read_text(encoding="utf-8"))
        self.assertIn("commands.json", zsh.read_text(encoding="utf-8"))

        again = self.run_cli("update", "--dry-run")
        self.assertIn(t("config.completion.none"), again.stdout)

    def test_key_removed_by_the_person_stays_removed(self):
        self.config.write_text(without_line(EXAMPLE_TEXT, MISSING_KEY), encoding="utf-8")
        self.run_cli("update")
        without_it = without_line(self.config.read_text(encoding="utf-8"), MISSING_KEY)
        self.config.write_text(without_it, encoding="utf-8")
        result = self.run_cli("update")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.config.read_text(encoding="utf-8"), without_it)

    def test_policy_drift_is_shown_and_fixed_by_update(self):
        policy_files.copy_harness(self.source, self.harness)
        self.assertEqual(self.run_doctor().returncode, 0)
        policy = self.harness / "enforced.yaml"
        os.chmod(policy, 0o644)
        policy.write_text("# editado na mao\n", encoding="utf-8")

        shown = self.run_cli("update", "--dry-run")
        self.assertIn(t("doctor.installed_edited"), shown.stdout)
        self.assertNotEqual(self.run_doctor().returncode, 0)

        applied = self.run_cli("update")
        self.assertIn(t("config.harness.applied", path=str(self.harness)), applied.stdout)
        doctor = self.run_doctor()
        self.assertEqual(doctor.returncode, 0, doctor.stdout + doctor.stderr)
        self.assertEqual(policy.read_bytes(), (self.source / "enforced.yaml").read_bytes())
        security = self.harness.parent / "security"
        for name in ("gate.py", "settings.json", "paths.py"):
            self.assertTrue((security / name).is_file(), f"missing security file: {name}")

    def test_identical_security_files_are_reported_in_day(self):
        policy_files.copy_harness(self.source, self.harness)
        shown = self.run_cli("update", "--dry-run")
        self.assertIn(t("config.security.none"), shown.stdout)
        self.assertNotIn(t("config.security.drift", name="paths.py"), shown.stdout)

    def test_security_file_drift_is_shown_and_fixed_by_apply(self):
        policy_files.copy_harness(self.source, self.harness)
        security = self.harness.parent / "security"
        paths_copy = security / "paths.py"
        paths_copy.write_text("# editado na mao\n", encoding="utf-8")
        (security / "gate.py").unlink()

        shown = self.run_cli("update", "--dry-run")
        self.assertIn(t("config.security.drift", name="paths.py"), shown.stdout)
        self.assertIn(t("config.security.drift", name="gate.py"), shown.stdout)
        self.assertNotIn(t("config.security.none"), shown.stdout)
        self.assertEqual(paths_copy.read_text(encoding="utf-8"), "# editado na mao\n")

        applied = self.run_cli("update")
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        self.assertIn(t("config.security.applied", path=str(security)), applied.stdout)
        self.assertNotIn(t("config.harness.applied", path=str(self.harness)), applied.stdout)
        repo_paths = ROOT / "redemoinho_cli" / "base" / "paths.py"
        self.assertEqual(paths_copy.read_bytes(), repo_paths.read_bytes())
        self.assertTrue((security / "gate.py").is_file())

        again = self.run_cli("update", "--dry-run")
        self.assertIn(t("config.security.none"), again.stdout)

    def test_hooks_drift_is_shown_and_registered_by_apply(self):
        claude = self.home / ".claude" / "settings.json"
        shown = self.run_cli("update", "--dry-run")
        self.assertIn(t("config.hooks.drift"), shown.stdout)
        self.assertFalse(claude.exists())

        applied = self.run_cli("update")
        self.assertIn(t("config.hooks.applied"), applied.stdout)
        self.assertIn("hooks", json.loads(claude.read_text(encoding="utf-8")))

        again = self.run_cli("update", "--dry-run")
        self.assertIn(t("config.hooks.none"), again.stdout)

    def test_update_applies_instance_environment_excludes_and_leaves_settings_local_alone(self):
        checkout = Path(self._tmp.name) / "checkout"
        approved = {"by": "person", "at": "2026-12-16", "via": "approve"}
        repo_rule = {"id": "ffmpeg", "kind": "sandbox_exclude", "pattern": "ffmpeg *",
                     "category": "media", "owner": "teach", "reason": "placa", "decisions": ["sec-098"],
                     "approved": approved}
        instance_rule = {"id": "instance-tool", "kind": "sandbox_exclude", "pattern": "instance-tool *",
                         "category": "lab", "owner": "lab", "reason": "dispositivo da instancia",
                         "decisions": ["sec-098"], "approved": approved}
        for path, rules in ((checkout / "docs/harness/environment.json", [repo_rule]),
                            (checkout / "instance/harness/environment.json", [instance_rule])):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"schema": 1, "rules": rules}), encoding="utf-8")
        home_local = self.home / ".claude" / "settings.local.json"
        repo_local = checkout / ".claude" / "settings.local.json"
        home_local.parent.mkdir(parents=True, exist_ok=True)
        repo_local.parent.mkdir(parents=True, exist_ok=True)
        home_local.write_text("nao mexer\n", encoding="utf-8")
        repo_local.write_text("nao mexer\n", encoding="utf-8")

        env = dict(self.env, REDEMOINHO_ROOT=str(checkout))
        applied = self.run_cli("update", env=env)
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)

        claude = json.loads((self.home / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(claude["sandbox"]["excludedCommands"], ["ffmpeg *", "instance-tool *"])
        generated = json.loads(
            (Path(self.env["WS_STATE"]) / "settings" / "claude.json").read_text(encoding="utf-8"))
        self.assertEqual(generated["sandbox"]["excludedCommands"], ["ffmpeg *", "instance-tool *"])
        self.assertEqual(home_local.read_text(encoding="utf-8"), "nao mexer\n")
        self.assertEqual(repo_local.read_text(encoding="utf-8"), "nao mexer\n")

    def test_update_links_the_cli(self):
        bin_dir = self.home / ".local" / "bin"
        bin_dir.mkdir(parents=True)
        (bin_dir / "redemoinho").symlink_to(self.home / "old-checkout" / "redemoinho")
        (bin_dir / "keep").write_text("mine\n", encoding="utf-8")

        shown = self.run_cli("update", "--dry-run")
        self.assertIn(t("config.bin.link", link=str(bin_dir / "redemoinho"),
                        target=str(ROOT / "redemoinho")), shown.stdout)
        self.assertEqual(Path(os.readlink(bin_dir / "redemoinho")),
                         self.home / "old-checkout" / "redemoinho")

        applied = self.run_cli("update")
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        self.assertEqual(Path(os.readlink(bin_dir / "redemoinho")), ROOT / "redemoinho")
        self.assertEqual((bin_dir / "keep").read_text(encoding="utf-8"), "mine\n")

        again = self.run_cli("update", "--dry-run")
        self.assertIn(t("config.bin.none"), again.stdout)

    def test_update_does_not_replace_a_regular_file_named_redemoinho(self):
        bin_dir = self.home / ".local" / "bin"
        bin_dir.mkdir(parents=True)
        (bin_dir / "redemoinho").write_text("mine\n", encoding="utf-8")
        result = self.run_cli("update")
        self.assertEqual(result.returncode, 1)
        self.assertEqual((bin_dir / "redemoinho").read_text(encoding="utf-8"), "mine\n")


if __name__ == "__main__":
    unittest.main()
