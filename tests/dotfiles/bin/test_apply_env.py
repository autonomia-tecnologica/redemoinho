"""Testes da resolução de valores do apply-env (referência `${NOME}` vinda do ambiente).

Não passa pelo sops: `resolve_values` recebe o dicionário de segredos vazio. O teste do manifest
usa o `env/manifest.yaml` público real (sem alvos pessoais) e, se a instância existir, confere que o
alvo do LanguageTool lê a variável, sem o valor. A mescla está em `test_env_manifests.py`.

Rodar da raiz do repo:
    python3 -m unittest discover -s tests/dotfiles/bin -v
"""

from __future__ import annotations

import importlib.util
import os
import pathlib
import tempfile
import unittest
from unittest import mock

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
BIN = ROOT / "dotfiles" / "bin"
MANIFEST = ROOT / "dotfiles" / "env" / "manifest.yaml"

spec = importlib.util.spec_from_file_location("apply_env", BIN / "apply-env.py")
apply_env = importlib.util.module_from_spec(spec)
spec.loader.exec_module(apply_env)

VAR = "REDEMOINHO_TESTE_LT_URL"


class ResolveTests(unittest.TestCase):
    def test_env_reference_reads_the_variable(self):
        with mock.patch.dict(os.environ, {VAR: "https://lt.example.org"}):
            out = apply_env.resolve_values({"url": f"${{{VAR}}}"}, {})
        self.assertEqual(out["url"], ("https://lt.example.org", False))

    def test_missing_variable_stops_and_names_only_the_variable(self):
        env = {k: v for k, v in os.environ.items() if k != VAR}
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaises(apply_env.EngineError) as ctx:
                apply_env.resolve_values({"url": f"${{{VAR}}}"}, {})
        msg = str(ctx.exception)
        self.assertIn(VAR, msg)
        self.assertIn("url", msg)

    def test_empty_variable_counts_as_missing(self):
        with mock.patch.dict(os.environ, {VAR: ""}):
            with self.assertRaises(apply_env.EngineError):
                apply_env.resolve_values({"url": f"${{{VAR}}}"}, {})

    def test_plain_values_and_secret_refs_are_unchanged(self):
        out = apply_env.resolve_values({"a": "x", "b": True, "c": "@k"}, {"k": "segredo"})
        self.assertEqual(out["a"], ("x", False))
        self.assertEqual(out["b"], (True, False))
        self.assertEqual(out["c"], ("segredo", True))

    def test_partial_reference_is_a_plain_string(self):
        out = apply_env.resolve_values({"a": f"prefixo ${{{VAR}}}"}, {})
        self.assertEqual(out["a"], (f"prefixo ${{{VAR}}}", False))


PERSONAL_IDS = {"claude-settings", "claude-settings-prefs", "code-flags", "vscode-settings"}


class ManifestTests(unittest.TestCase):
    def test_manifest_carries_the_personal_targets(self):
        data = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
        names = {t["name"] for t in data["targets"]}
        self.assertTrue(PERSONAL_IDS <= names, "personal targets are public config")

    def test_languagetool_target_reads_the_variable_not_a_literal(self):
        data = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
        target = next(t for t in data["targets"] if t["name"] == "vscode-settings")
        self.assertEqual(target["vars"]["languageToolLinter.external.url"], "${REDEMOINHO_LT_URL}")
        out = apply_env.resolve_values(
            target["vars"], {}, {"REDEMOINHO_LT_URL": "https://lt.example.org"}
        )
        self.assertEqual(out["languageToolLinter.external.url"][0], "https://lt.example.org")

    def test_config_env_is_read_from_redemoinho_conf(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "redemoinho.yaml"
            path.write_text("env:\n  REDEMOINHO_LT_URL: https://lt.example.org\n", encoding="utf-8")
            self.assertEqual(apply_env.load_config(path), {"REDEMOINHO_LT_URL": "https://lt.example.org"})


if __name__ == "__main__":
    unittest.main()
