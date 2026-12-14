"""Testes da mescla dos manifestos do apply-env: público + instância, por id.

Cobre a mescla, a precedência (instância vence), o `--dry-run` com a origem de cada alvo, os erros
de id duplicado/inválido e de YAML ruim, e a instância ausente (só o público). Não passa pelo sops
(`load_secrets` vira um dicionário vazio) e não escreve fora de um diretório temporário: HOME aponta
para ele, então os alvos `~` caem lá, e o teste confere que nada foi criado.

Rodar da raiz do repo:
    python3 -m unittest discover -s tests/dotfiles/bin -v
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import pathlib
import tempfile
import unittest
from unittest import mock

BIN = pathlib.Path(__file__).resolve().parents[3] / "dotfiles" / "bin"

spec = importlib.util.spec_from_file_location("apply_env", BIN / "apply-env.py")
apply_env = importlib.util.module_from_spec(spec)
spec.loader.exec_module(apply_env)

PUBLIC_YAML = """\
secrets_file: secrets.enc.yaml
targets:
  - name: input-method
    type: environmentd
    path: ~/.config/environment.d/input-method.conf
    vars:
      GTK_IM_MODULE: simple
  - name: ssh-agent
    type: environmentd
    path: ~/.config/environment.d/ssh-agent.conf
    vars:
      SSH_AUTH_SOCK: "${XDG_RUNTIME_DIR}/ssh-agent.socket"
"""

INSTANCE_YAML = """\
targets:
  - name: code-flags
    type: flags_file
    path: ~/.config/code-flags.conf
    lines:
      - "--ozone-platform=x11"
  - name: input-method
    type: environmentd
    path: ~/.config/environment.d/input-method.conf
    vars:
      GTK_IM_MODULE: cedilla
"""


class TempCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.env_patch = mock.patch.dict(os.environ, {"HOME": str(self.home), "REDEMOINHO_INSTANCE": ""})
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)

    def write(self, name: str, text: str) -> pathlib.Path:
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        return path

    def run_main(self, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        with mock.patch.object(apply_env, "load_secrets", return_value={}):
            with contextlib.redirect_stdout(out):
                code = apply_env.main(list(argv))
        return code, out.getvalue()


class MergeTests(TempCase):
    def setUp(self):
        super().setUp()
        self.public = apply_env.load_manifest(self.write("public.yaml", PUBLIC_YAML))
        self.instance = apply_env.load_manifest(self.write("instance.yaml", INSTANCE_YAML))

    def test_public_only_when_there_is_no_instance(self):
        pairs = apply_env.merge_targets(self.public, None)
        self.assertEqual([t["name"] for t, _ in pairs], ["input-method", "ssh-agent"])
        self.assertTrue(all(origin == "public" for _, origin in pairs))

    def test_instance_wins_on_a_shared_id_and_keeps_the_public_position(self):
        pairs = apply_env.merge_targets(self.public, self.instance)
        names = [t["name"] for t, _ in pairs]
        self.assertEqual(names, ["input-method", "ssh-agent", "code-flags"])
        by_name = {t["name"]: (t, origin) for t, origin in pairs}
        self.assertEqual(by_name["input-method"][1], "instance")
        self.assertEqual(by_name["input-method"][0]["vars"], {"GTK_IM_MODULE": "cedilla"})
        self.assertEqual(by_name["ssh-agent"][1], "public")
        self.assertEqual(by_name["code-flags"][1], "instance")

    def test_shared_id_replaces_the_whole_target_not_a_deep_merge(self):
        public = {"targets": [{"name": "x", "type": "environmentd", "path": "~/a", "vars": {"A": "1", "B": "2"}}]}
        instance = {"targets": [{"name": "x", "type": "environmentd", "path": "~/a", "vars": {"A": "9"}}]}
        ((target, origin),) = apply_env.merge_targets(public, instance)
        self.assertEqual(origin, "instance")
        self.assertEqual(target["vars"], {"A": "9"})

    def test_empty_instance_file_adds_nothing(self):
        empty = apply_env.load_manifest(self.write("empty.yaml", ""))
        pairs = apply_env.merge_targets(self.public, empty)
        self.assertEqual([t["name"] for t, _ in pairs], ["input-method", "ssh-agent"])


class LoadManifestTests(TempCase):
    def test_duplicate_id_in_one_file_is_an_error_naming_the_id(self):
        path = self.write(
            "dup.yaml",
            "targets:\n  - name: a\n    type: environmentd\n  - name: a\n    type: environmentd\n",
        )
        with self.assertRaises(apply_env.EngineError) as ctx:
            apply_env.load_manifest(path)
        self.assertIn("duplicate target id 'a'", str(ctx.exception))

    def test_missing_or_blank_id_is_an_error(self):
        for body in ("targets:\n  - type: environmentd\n", "targets:\n  - name: '  '\n"):
            with self.subTest(body=body):
                with self.assertRaises(apply_env.EngineError) as ctx:
                    apply_env.load_manifest(self.write("bad-id.yaml", body))
                self.assertIn("no valid 'name'", str(ctx.exception))

    def test_yaml_error_names_the_file_and_line_without_quoting_content(self):
        secret_like = "token: abc123-do-not-print"
        path = self.write("broken.yaml", f"targets:\n  - name: [unclosed\n    {secret_like}\n")
        with self.assertRaises(apply_env.EngineError) as ctx:
            apply_env.load_manifest(path)
        msg = str(ctx.exception)
        self.assertIn("invalid YAML", msg)
        self.assertIn("at line", msg)
        self.assertNotIn("abc123", msg)

    def test_targets_must_be_a_list(self):
        with self.assertRaises(apply_env.EngineError):
            apply_env.load_manifest(self.write("map.yaml", "targets:\n  a: 1\n"))

    def test_empty_file_is_an_empty_manifest(self):
        self.assertEqual(apply_env.load_manifest(self.write("none.yaml", "")), {})


class FindInstanceTests(TempCase):
    def test_absent_default_means_public_only(self):
        self.assertIsNone(apply_env.find_instance(None, {}, self.root / "nope.yaml"))

    def test_present_default_is_used(self):
        default = self.write("default.yaml", INSTANCE_YAML)
        self.assertEqual(apply_env.find_instance(None, {}, default), default.resolve())

    def test_flag_beats_the_environment_variable(self):
        flag = self.write("flag.yaml", INSTANCE_YAML)
        other = self.write("other.yaml", INSTANCE_YAML)
        found = apply_env.find_instance(str(flag), {"REDEMOINHO_INSTANCE": str(other)}, self.root / "x")
        self.assertEqual(found, flag.resolve())

    def test_environment_variable_may_point_to_the_instance_root(self):
        root = self.root / "instance"
        (root / "dotfiles" / "env").mkdir(parents=True)
        (root / "dotfiles" / "env" / "manifest.yaml").write_text(INSTANCE_YAML, encoding="utf-8")
        found = apply_env.find_instance(None, {"REDEMOINHO_INSTANCE": str(root)}, self.root / "x")
        self.assertEqual(found, (root / "dotfiles" / "env" / "manifest.yaml").resolve())

    def test_explicit_path_that_does_not_exist_is_an_error(self):
        with self.assertRaises(apply_env.EngineError):
            apply_env.find_instance(str(self.root / "missing.yaml"), {}, self.root / "x")


class MainTests(TempCase):
    def setUp(self):
        super().setUp()
        self.public = self.write("public.yaml", PUBLIC_YAML)
        self.instance = self.write("instance.yaml", INSTANCE_YAML)

    def test_dry_run_shows_the_origin_of_each_target_and_writes_nothing(self):
        code, out = self.run_main(
            "--manifest", str(self.public), "--instance", str(self.instance), "--dry-run"
        )
        self.assertEqual(code, 0)
        self.assertIn("# input-method  (environmentd; origin: instance)", out)
        self.assertIn("# ssh-agent  (environmentd; origin: public)", out)
        self.assertIn("# code-flags  (flags_file; origin: instance)", out)
        self.assertIn(f"# instance manifest: {self.instance.resolve()}", out)
        self.assertEqual(list(self.home.rglob("*")), [], "dry-run must not create files")

    def test_without_instance_dry_run_is_public_only(self):
        with mock.patch.object(apply_env, "DEFAULT_INSTANCE", self.root / "absent.yaml"):
            code, out = self.run_main("--manifest", str(self.public), "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("instance manifest: none (public only)", out)
        self.assertIn("origin: public", out)
        self.assertNotIn("origin: instance", out)

    def test_target_flag_selects_from_the_merged_list(self):
        code, out = self.run_main(
            "--manifest", str(self.public), "--instance", str(self.instance), "--dry-run", "--target", "code-flags"
        )
        self.assertEqual(code, 0)
        self.assertIn("# code-flags", out)
        self.assertNotIn("# ssh-agent", out)

    def test_unknown_target_is_an_error(self):
        with self.assertRaises(apply_env.EngineError):
            self.run_main("--manifest", str(self.public), "--dry-run", "--target", "nope")

    def test_explicit_missing_instance_stops_the_run(self):
        with self.assertRaises(apply_env.EngineError):
            self.run_main("--manifest", str(self.public), "--instance", str(self.root / "gone.yaml"))

    def test_show_reports_origin_and_masks_nothing_public(self):
        code, out = self.run_main("--manifest", str(self.public), "--instance", str(self.instance), "--show")
        self.assertEqual(code, 0)
        self.assertIn("origin: instance", out)
        self.assertIn("GTK_IM_MODULE=cedilla", out)


if __name__ == "__main__":
    unittest.main()


CLAUDE_YAML = """\
targets:
  - name: claude-prefs
    type: settings_json
    path: ~/.claude/settings.json
    vars:
      tui: fullscreen
      enabledPlugins:
        demo@market: true
"""

SECRET_YAML = """\
targets:
  - name: with-secret
    type: env_file
    file: ~/.config/demo/.env
    vars:
      TOKEN: "@demo_token"
"""


class SecretsOnDemandTests(TempCase):
    def run_counting(self, *argv: str) -> tuple[int, int]:
        calls = []
        out = io.StringIO()
        with mock.patch.object(apply_env, "load_secrets", side_effect=lambda m: calls.append(m) or {"demo_token": "x"}):
            with contextlib.redirect_stdout(out):
                code = apply_env.main(list(argv))
        return code, len(calls)

    def test_plain_targets_do_not_decrypt_the_secrets_file(self):
        public = self.write("public.yaml", PUBLIC_YAML)
        instance = self.write("instance.yaml", CLAUDE_YAML)
        code, calls = self.run_counting("--manifest", str(public), "--instance", str(instance),
                                        "--dry-run", "--target", "claude-prefs")
        self.assertEqual((code, calls), (0, 0))

    def test_a_secret_reference_decrypts_once(self):
        public = self.write("public.yaml", PUBLIC_YAML)
        instance = self.write("instance.yaml", SECRET_YAML)
        code, calls = self.run_counting("--manifest", str(public), "--instance", str(instance),
                                        "--dry-run", "--target", "with-secret")
        self.assertEqual((code, calls), (0, 1))


class ClaudeSettingsRestoreTests(TempCase):
    def settings(self) -> pathlib.Path:
        return self.home / ".claude" / "settings.json"

    def apply(self):
        public = self.write("public.yaml", PUBLIC_YAML)
        instance = self.write("instance.yaml", CLAUDE_YAML)
        return self.run_main("--manifest", str(public), "--instance", str(instance), "--target", "claude-prefs")

    def test_restore_keeps_gate_keys_and_is_idempotent(self):
        import json
        self.settings().parent.mkdir(parents=True)
        gate = {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "gate"}]}]},
                "permissions": {"deny": ["Bash(sudo:*)"]}}
        self.settings().write_text(json.dumps(gate), encoding="utf-8")
        self.assertEqual(self.apply()[0], 0)
        first = self.settings().read_text(encoding="utf-8")
        data = json.loads(first)
        self.assertEqual(data["hooks"], gate["hooks"])
        self.assertEqual(data["permissions"], gate["permissions"])
        self.assertEqual(data["tui"], "fullscreen")
        self.assertEqual(data["enabledPlugins"], {"demo@market": True})
        self.apply()
        self.assertEqual(self.settings().read_text(encoding="utf-8"), first)

    def test_restore_creates_the_file_on_a_clean_home(self):
        import json
        self.assertEqual(self.apply()[0], 0)
        self.assertEqual(json.loads(self.settings().read_text(encoding="utf-8"))["tui"], "fullscreen")


class RealManifestsTests(unittest.TestCase):
    def test_public_claude_theme_target_only_selects_the_theme(self):
        import yaml
        data = yaml.safe_load((BIN.parent / "env" / "manifest.yaml").read_text(encoding="utf-8"))
        target = next(t for t in data["targets"] if t["name"] == "claude-theme")
        self.assertEqual(target["vars"], {"theme": "custom:redemoinho"})

    def test_claude_own_memory_is_off(self):
        import yaml
        data = yaml.safe_load((BIN.parent / "env" / "manifest.yaml").read_text(encoding="utf-8"))
        claude = [t.get("vars", {}) for t in data["targets"] if t.get("path") == "~/.claude/settings.json"]
        self.assertIn(False, [v.get("autoMemoryEnabled") for v in claude])
        self.assertNotIn(True, [v.get("autoMemoryEnabled") for v in claude])

    def test_prefs_target_leaves_gate_keys_alone(self):
        import yaml
        path = BIN.parent.parent / "instance" / "dotfiles" / "env" / "manifest.yaml"
        if not path.is_file():
            self.skipTest("instance manifest absent (public-only checkout)")
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        target = next(t for t in data["targets"] if t["name"] == "claude-settings-prefs")
        self.assertFalse({"hooks", "permissions", "sandbox", "env"} & set(target["vars"]))
