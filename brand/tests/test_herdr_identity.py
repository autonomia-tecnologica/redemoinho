"""Contrato visual do Herdr: fragmento só com tokens da marca e instalação determinística.

Rodar: python3 -m unittest brand.tests.test_herdr_identity
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BRAND = ROOT / "brand"
sys.path.insert(0, str(BRAND))

import install_herdr  # noqa: E402
import make_theme as mt  # noqa: E402

TOKENS = json.loads((BRAND / "tokens.json").read_text(encoding="utf-8"))
FRAGMENT = mt.herdr_theme(TOKENS)
SCRIPT = BRAND / "install_herdr.py"
README = BRAND / "herdr" / "README.md"
UI = BRAND / "herdr" / "ui.toml"
MANIFEST = json.loads((BRAND / "manifest.json").read_text(encoding="utf-8"))
HEX = re.compile(r"#[0-9a-fA-F]{6}")

# Chaves de [ui] conhecidas do Herdr 0.9.5 (`herdr --default-config`). A lista é
# a prova determinística; onde o binário existe, o teste também roda
# `herdr config check` para pegar uma remoção de chave.
HERDR_UI_KEYS = frozenset({
    "ui.sidebar_width",
    "ui.sidebar_min_width",
    "ui.sidebar_max_width",
    "ui.sidebar_start_collapsed",
    "ui.sidebar_collapsed_mode",
    "ui.mobile_width_threshold",
    "ui.mouse_capture",
    "ui.copy_on_select",
    "ui.host_cursor",
    "ui.right_click_passthrough_modifier",
    "ui.redraw_on_focus_gained",
    "ui.mouse_scroll_lines",
    "ui.confirm_close",
    "ui.prompt_new_tab_name",
    "ui.prompt_new_workspace_name",
    "ui.pane_borders",
    "ui.pane_outer_borders",
    "ui.pane_scrollbars",
    "ui.pane_gaps",
    "ui.show_agent_labels_on_pane_borders",
    "ui.hide_tab_bar_when_single_tab",
    "ui.tab_bar_position",
    "ui.tab_bar_right",
    "ui.tab_bar_right_separator",
    "ui.window_title",
    "ui.agent_panel_sort",
    "ui.status_indicators",
    "ui.accent",
    "ui.sidebar.agents.row_gap",
    "ui.sidebar.agents.rows",
    "ui.sidebar.spaces.row_gap",
    "ui.sidebar.spaces.rows",
    "ui.toast.delivery",
    "ui.toast.delay_seconds",
    "ui.toast.herdr.position",
    "ui.toast.clipboard.enabled",
    "ui.toast.clipboard.position",
    "ui.sound.enabled",
    "ui.sound.path",
    "ui.sound.done_path",
    "ui.sound.request_path",
})

# Mapas abertos por agente: o nome do agente é a folha.
HERDR_UI_KEY_PREFIXES = (
    "ui.sidebar.agents.rows_by_agent.",
    "ui.sound.agents.",
)

# Campos que o Herdr já desenha na linha de espaço. Tokens com `$` vêm do
# workspace via `workspace report-metadata`; `$task`/`$desc` dependem do .
HERDR_SPACE_BUILTINS = frozenset({
    "state_icon",
    "state_text",
    "workspace",
    "branch",
    "git_status",
})
WORKSPACE_SPACE_TOKENS = frozenset({"next", "tasks", "task", "desc"})


def leaf_paths(node: dict, prefix: str = "ui"):
    """Todo caminho escalar do TOML, como `ui.sidebar.agents.row_gap`."""
    for key, value in node.items():
        path = f"{prefix}.{key}"
        if isinstance(value, dict):
            yield from leaf_paths(value, path)
        else:
            yield path


def known_ui_key(path: str) -> bool:
    return path in HERDR_UI_KEYS or path.startswith(HERDR_UI_KEY_PREFIXES)

CURRENT = """# config local do Herdr
theme.accent = "#111111"

[keys]
prefix = "C-a"
bind = ["g", "t"]

[ui]
font = "mono"

[theme]
name = "old"

[theme.custom]
accent = "#000000"

[theme.other]
x = 1

[general]
shell = "bash"
"""


def brand_colors(value) -> set[str]:
    """Toda cor hexadecimal presente em tokens.json, em minúsculas."""
    found: set[str] = set()

    def walk(item):
        if isinstance(item, dict):
            for child in item.values():
                walk(child)
        elif isinstance(item, list):
            for child in item:
                walk(child)
        elif isinstance(item, str) and HEX.fullmatch(item):
            found.add(item.lower())

    walk(value)
    return found


class FragmentIdentityTests(unittest.TestCase):
    def setUp(self):
        self.data = tomllib.loads(FRAGMENT)

    def test_every_color_is_a_brand_token(self):
        allowed = brand_colors(TOKENS)
        colors = {color.lower() for color in HEX.findall(FRAGMENT)}
        self.assertTrue(colors)
        for color in sorted(colors):
            with self.subTest(color=color):
                self.assertIn(color, allowed, f"{color} não existe em tokens.json")

    def test_every_role_is_present_in_each_mode(self):
        custom = self.data["theme"]["custom"]
        self.assertEqual(set(custom["dark"]), set(mt.HERDR_ROLES))
        self.assertEqual(set(custom["light"]), set(mt.HERDR_ROLES))
        self.assertEqual(set(custom) - {"dark", "light"}, set(mt.HERDR_ROLES))

    def test_dark_is_the_default_and_light_is_optional(self):
        theme = self.data["theme"]
        self.assertEqual(theme["name"], "catppuccin")
        default = {role: theme["custom"][role] for role in mt.HERDR_ROLES}
        self.assertEqual(default, theme["custom"]["dark"])
        dark = TOKENS["theme"]["dark"]
        light = TOKENS["theme"]["light"]
        self.assertEqual(theme["custom"]["accent"], dark["accent"])
        self.assertEqual(theme["custom"]["light"]["accent"], light["accent"])
        self.assertNotEqual(theme["custom"]["accent"], theme["custom"]["light"]["accent"])

    def test_sidebar_roles_come_from_the_theme_tokens(self):
        for mode in ("dark", "light"):
            roles = self.data["theme"]["custom"][mode]
            theme = TOKENS["theme"][mode]
            expected = {
                "panel_bg": theme["surface"],
                "sidebar_bg": theme["bg"],
                "active_row_bg": theme["active"],
                "selection_bg": theme["primary"],
                "surface0": theme["surface"],
                "surface1": theme["track"],
                "surface_dim": theme["hover"],
                "overlay0": theme["line"],
                "overlay1": theme["muted"],
                "text": theme["text"],
                "subtext0": theme["muted"],
            }
            for role, color in expected.items():
                with self.subTest(mode=mode, role=role):
                    self.assertEqual(roles[role], color)

    def test_state_roles_come_from_the_theme_tokens(self):
        for mode in ("dark", "light"):
            roles = self.data["theme"]["custom"][mode]
            theme = TOKENS["theme"][mode]
            with self.subTest(mode=mode):
                self.assertEqual(roles["green"], theme["ok"])
                self.assertEqual(roles["yellow"], theme["warn"])
                self.assertEqual(roles["red"], theme["bad"])

    def test_generation_is_repeatable_and_has_no_machine_path(self):
        self.assertEqual(mt.herdr_theme(TOKENS), FRAGMENT)
        self.assertEqual(mt.herdr_theme(json.loads(json.dumps(TOKENS))), FRAGMENT)
        self.assertIn(mt.HEADER, FRAGMENT)
        for marker in ("/home/", "~/", "{{", "TODO", "None"):
            with self.subTest(marker=marker):
                self.assertNotIn(marker, FRAGMENT)
        self.assertNotIn("[ui]", FRAGMENT)
        self.assertNotIn("[keys]", FRAGMENT)


class MainScreenProfileTests(unittest.TestCase):
    """`ui.toml`: perfil de tela mínimo, declarativo, sem cor e sem merge."""

    def setUp(self):
        self.text = UI.read_text(encoding="utf-8")
        self.data = tomllib.loads(self.text)

    def test_is_valid_toml_and_only_defines_ui(self):
        self.assertEqual(set(self.data), {"ui"})

    def test_only_uses_known_herdr_keys(self):
        for path in sorted(leaf_paths(self.data["ui"])):
            with self.subTest(key=path):
                self.assertTrue(
                    known_ui_key(path),
                    f"{path} não é chave conhecida de [ui] no Herdr",
                )

    def test_profile_is_minimal_and_silent(self):
        ui = self.data["ui"]
        self.assertIs(ui["sidebar_start_collapsed"], False)
        self.assertEqual(ui["sidebar_collapsed_mode"], "compact")
        self.assertIs(ui["pane_scrollbars"], False)
        self.assertIs(ui["hide_tab_bar_when_single_tab"], True)
        self.assertEqual(ui["status_indicators"], "symbols")
        self.assertIs(ui["sidebar"]["agents"]["row_gap"], 0)
        self.assertIs(ui["sidebar"]["spaces"]["row_gap"], 0)
        self.assertEqual(
            ui["sidebar"]["spaces"]["rows"],
            [
                ["state_icon", "workspace"],
                ["branch", "git_status"],
                ["$next", "$tasks"],
            ],
        )
        self.assertIs(ui["sound"]["enabled"], False)

    def test_space_rows_use_known_herdr_fields_and_workspace_tokens(self):
        rows = self.data["ui"]["sidebar"]["spaces"]["rows"]
        self.assertTrue(rows)
        for row in rows:
            with self.subTest(row=row):
                self.assertTrue(row)
                for token in row:
                    if token.startswith("$"):
                        self.assertIn(
                            token[1:],
                            WORKSPACE_SPACE_TOKENS,
                            f"{token} não é token publicado pelo workspace",
                        )
                    else:
                        self.assertIn(
                            token,
                            HERDR_SPACE_BUILTINS,
                            f"{token} não é campo conhecido da linha de space",
                        )

    def test_profile_has_no_color_or_theme(self):
        self.assertIsNone(HEX.search(self.text))
        self.assertNotIn("accent", self.data["ui"])

    def test_profile_is_static_and_has_no_machine_path(self):
        self.assertEqual(UI.read_text(encoding="utf-8"), self.text)
        for marker in ("/home/", "~/", "{{", "TODO", "None"):
            with self.subTest(marker=marker):
                self.assertNotIn(marker, self.text)

    @unittest.skipUnless(shutil.which("herdr"), "herdr não está instalado")
    def test_herdr_config_check_accepts_theme_and_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            config = root / "herdr" / "config.toml"
            config.parent.mkdir()
            config.write_text(FRAGMENT + "\n" + self.text, encoding="utf-8")
            env = dict(os.environ)
            env["XDG_CONFIG_HOME"] = str(root)
            env["HOME"] = str(root)
            result = subprocess.run(
                ["herdr", "config", "check"],
                capture_output=True,
                text=True,
                check=False,
                env=env,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class InstallDeterminismTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        self.fragment = self.dir / "redemoinho.toml"
        self.fragment.write_text(FRAGMENT, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, target: pathlib.Path, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--fragment", str(self.fragment),
             "--target", str(target), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def install(self, target: pathlib.Path) -> str:
        result = self.run_cli(target)
        self.assertEqual(result.returncode, 0, result.stderr)
        return target.read_text(encoding="utf-8")

    def test_same_starting_config_gives_the_same_bytes(self):
        outputs = []
        for name in ("a", "b"):
            target = self.dir / name / "config.toml"
            target.parent.mkdir()
            target.write_text(CURRENT, encoding="utf-8")
            outputs.append(self.install(target).encode("utf-8"))
        self.assertEqual(len(set(outputs)), 1)
        self.assertEqual(outputs[0].decode("utf-8"), install_herdr.merge(FRAGMENT, CURRENT))

    def test_second_install_is_a_noop(self):
        target = self.dir / "config.toml"
        target.write_text(CURRENT, encoding="utf-8")
        first = self.install(target)
        second = self.run_cli(target)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn("já está atualizado", second.stdout)
        self.assertEqual(target.read_text(encoding="utf-8"), first)
        self.assertEqual(install_herdr.merge(FRAGMENT, first), first)

    def test_apply_preserves_herdr_sections_and_replaces_only_the_theme(self):
        target = self.dir / "config.toml"
        target.write_text(CURRENT, encoding="utf-8")
        merged = self.install(target)
        for chunk in ("# config local do Herdr", "[keys]", 'prefix = "C-a"',
                      'bind = ["g", "t"]', "[ui]", 'font = "mono"', "[general]",
                      'shell = "bash"'):
            with self.subTest(chunk=chunk):
                self.assertIn(chunk, merged)
        self.assertNotIn('name = "old"', merged)
        self.assertNotIn("#000000", merged)
        self.assertNotIn("#111111", merged)
        self.assertNotIn("[theme.other]", merged)
        self.assertIn(install_herdr.START, merged)
        self.assertIn(install_herdr.END, merged)
        block = merged.split(install_herdr.START + "\n", 1)[1].split(
            "\n" + install_herdr.END, 1)[0]
        self.assertEqual(block, FRAGMENT.strip("\n"))

    def test_check_contract_does_not_create_or_rewrite(self):
        target = self.dir / "config.toml"
        missing = self.run_cli(target, "--check")
        self.assertEqual(missing.returncode, 1)
        self.assertIn("falta", missing.stderr)
        self.assertFalse(target.exists())

        target.write_text(CURRENT, encoding="utf-8")
        stale = self.run_cli(target, "--check")
        self.assertEqual(stale.returncode, 1)
        self.assertIn("difere", stale.stderr)
        self.assertEqual(target.read_text(encoding="utf-8"), CURRENT)

        self.install(target)
        self.assertEqual(self.run_cli(target, "--check").returncode, 0)

        target.write_text(target.read_text(encoding="utf-8") + "# alterado\n",
                          encoding="utf-8")
        changed = target.read_text(encoding="utf-8")
        diff = self.run_cli(target, "--check")
        self.assertEqual(diff.returncode, 1)
        self.assertIn("difere", diff.stderr)
        self.assertEqual(target.read_text(encoding="utf-8"), changed)

    def test_dry_run_matches_apply_and_writes_nothing(self):
        target = self.dir / "config.toml"
        dry = self.run_cli(target, "--dry-run")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertFalse(target.exists())
        self.assertEqual(dry.stdout, install_herdr.merge(FRAGMENT, ""))
        self.assertEqual(self.install(target), dry.stdout)


class DocumentationTests(unittest.TestCase):
    def setUp(self):
        self.text = README.read_text(encoding="utf-8")

    def test_readme_documents_the_contract_and_commands(self):
        for chunk in (
            "brand/dist/herdr/redemoinho.toml",
            "install_herdr.py",
            "--dry-run",
            "--check",
            "herdr server reload-config",
            "auto_switch",
            "idempotente",
        ):
            with self.subTest(chunk=chunk):
                self.assertIn(chunk, self.text)

    def test_readme_documents_spaces_tasks_and_the_center_right_convention(self):
        for chunk in (
            "[ui.sidebar.spaces]",
            "`state_icon`",
            "`workspace`",
            "`branch`",
            "`git_status`",
            "`$next`",
            "`$tasks`",
            "`$task`",
            "`$desc`",
            "subagentes",
            "centro",
            "à direita",
            "mescle só essas chaves",
            "herdr config check",
            "herdr server reload-config",
            "não escreve `[ui]`",
        ):
            with self.subTest(chunk=chunk):
                self.assertIn(chunk, self.text)

    def test_readme_names_every_herdr_role(self):
        for role in mt.HERDR_ROLES:
            with self.subTest(role=role):
                self.assertIn(f"`{role}`", self.text)

    def test_readme_documents_the_philosophy_and_the_profile(self):
        for chunk in (
            "## Filosofia → decisão visual",
            "## Perfil de tela principal (opt-in)",
            "ui.toml",
            "Segurança",
            "Autonomia",
            "Identidade visual",
            "Automação",
            "herdr config check",
            "não sobrescreve",
        ):
            with self.subTest(chunk=chunk):
                self.assertIn(chunk, self.text)

    def test_readme_separates_herdr_from_redemoinho(self):
        for heading in (
            "## O que o Herdr consome",
            "## Como aplicar",
            "## O que é do Herdr e o que é do Redemoinho",
            "## Determinismo e limites",
        ):
            with self.subTest(heading=heading):
                self.assertIn(heading, self.text)
        self.assertIn("../tokens.json", self.text)
        self.assertIn("../redemoinho.svg", self.text)
        self.assertIn("dotfiles/home/.config/waybar/herdr.svg", self.text)

    def test_manifest_includes_the_contract(self):
        included = {entry["path"] for entry in MANIFEST["includes"]}
        self.assertIn("brand/herdr", included)
        self.assertIn("brand/install_herdr.py", included)


if __name__ == "__main__":
    unittest.main()
