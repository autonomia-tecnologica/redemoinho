"""Tests for pii_scan: patterns come from a config file, output never shows the value."""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import pii_scan as ps  # noqa: E402

# valores fictícios: o teste só precisa que nunca apareçam na saída
NAME = "Pessoa Teste"
EMAIL = "pessoa@teste.invalid"
DOMAIN = "dominio-teste.invalid"
HOME = "/home/pessoateste"
IP = "100." + "101.2.3"
VALUES = [NAME, EMAIL, DOMAIN, HOME, IP]

CONFIG = {
    "categories": {
        "ip-tailnet": [{"regex": r"100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.[0-9]+\.[0-9]+"}],
        "dominio": [DOMAIN],
        "nome-email": [NAME, EMAIL],
        "caminho-pessoal": [HOME],
    }
}


def git(repo: Path, *args: str, env: dict | None = None) -> None:
    full_env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t.invalid",
                "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t.invalid", **(env or {})}
    subprocess.run(["git", "-C", str(repo), "-c", "core.hooksPath=/dev/null", *args],
                   check=True, capture_output=True, env=full_env)


def commit(repo: Path, message: str, author: str | None = None) -> None:
    env = {"GIT_AUTHOR_NAME": author, "GIT_AUTHOR_EMAIL": author} if author else None
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", f"{message}\n\nAI Generated", env=env)


class ScanTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        self.cfg = self.tmp / "patterns.json"
        self.cfg.write_text(json.dumps(CONFIG), encoding="utf-8")
        commit(self.repo, "inicial")

    def run_scan(self, *extra: str, config: Path | None = None):
        out, err = io.StringIO(), io.StringIO()
        args = [str(self.repo), "--config", str(config or self.cfg), *extra]
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ps.main(args)
        return code, out.getvalue(), err.getvalue()

    def assert_no_value(self, *texts: str):
        for text in texts:
            for value in VALUES:
                self.assertNotIn(value, text)

    def test_sem_ocorrencia_sai_zero(self):
        (self.repo / "a.txt").write_text("nada aqui\n", encoding="utf-8")
        commit(self.repo, "limpo")
        code, out, err = self.run_scan()
        self.assertEqual(code, 0, err)
        self.assertIn("sem ocorrência", out)
        self.assert_no_value(out, err)

    def test_arvore_relata_arquivo_linha_e_categoria(self):
        (self.repo / "sub").mkdir()
        (self.repo / "sub" / "x.conf").write_text(f"a\nhost {IP}\nb {DOMAIN}\n", encoding="utf-8")
        commit(self.repo, "com dado")
        code, out, err = self.run_scan("--no-history")
        self.assertEqual(code, 1, err)
        self.assertIn("arvore    sub/x.conf:2  [ip-tailnet]", out)
        self.assertIn("arvore    sub/x.conf:3  [dominio]", out)
        self.assert_no_value(out, err)

    def test_historico_pega_valor_ja_removido(self):
        f = self.repo / "seg.txt"
        f.write_text(f"segredo de rede {HOME}\n", encoding="utf-8")
        commit(self.repo, "adiciona")
        f.write_text("limpo\n", encoding="utf-8")
        commit(self.repo, "remove")
        code, out, err = self.run_scan()
        self.assertEqual(code, 1, err)
        self.assertNotIn("arvore", out)
        self.assertRegex(out, r"historico [0-9a-f]{7}:seg\.txt:1  \[caminho-pessoal\]")
        self.assert_no_value(out, err)

    def test_mensagem_e_autor(self):
        (self.repo / "ok.txt").write_text("ok\n", encoding="utf-8")
        commit(self.repo, f"mensagem com {DOMAIN}")
        commit(self.repo, "outro", author=NAME)
        code, out, err = self.run_scan()
        self.assertEqual(code, 1, err)
        self.assertIn("[dominio]", out)
        self.assertIn("autor", out)
        self.assertIn("[nome-email]", out)
        self.assert_no_value(out, err)

    def test_regex_do_ip_casa_so_faixa_da_tailnet(self):
        (self.repo / "ip.txt").write_text("10.0.0.5 e 100.200.1.1\n", encoding="utf-8")
        commit(self.repo, "ips")
        code, out, err = self.run_scan("--no-history")
        self.assertEqual(code, 0, err)
        self.assertIn("sem ocorrência", out)

    def test_no_history_ignora_historico(self):
        f = self.repo / "seg.txt"
        f.write_text(f"{EMAIL}\n", encoding="utf-8")
        commit(self.repo, "adiciona")
        f.unlink()
        commit(self.repo, "remove")
        code, out, _ = self.run_scan("--no-history")
        self.assertEqual(code, 0)
        self.assert_no_value(out)

    def test_config_ausente_sai_dois(self):
        code, out, err = self.run_scan(config=self.tmp / "nao-existe.json")
        self.assertEqual(code, 2)
        self.assertIn("config ausente", err)

    def test_config_com_regex_invalida_sai_dois_sem_ecoar(self):
        bad = self.tmp / "bad.json"
        bad.write_text(json.dumps({"categories": {"x": [{"regex": "(" + DOMAIN}]}}), encoding="utf-8")
        code, out, err = self.run_scan(config=bad)
        self.assertEqual(code, 2)
        self.assertIn("regex inválida", err)
        self.assert_no_value(out, err)

    def test_config_vem_da_variavel_de_ambiente(self):
        (self.repo / "a.txt").write_text(f"{DOMAIN}\n", encoding="utf-8")
        commit(self.repo, "dado")
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {ps.ENV_CONFIG: str(self.cfg)}), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ps.main([str(self.repo), "--no-history"])
        self.assertEqual(code, 1)
        self.assert_no_value(out.getvalue(), err.getvalue())

    def write_allow_config(self, allow: dict) -> Path:
        cfg = self.tmp / "allow.json"
        cfg.write_text(json.dumps({"categories": CONFIG["categories"], "allow": allow}), encoding="utf-8")
        return cfg

    def test_allow_ignora_so_a_excecao_listada(self):
        (self.repo / "a.txt").write_text("dns 100.100.100.100\n", encoding="utf-8")
        commit(self.repo, "dns")
        cfg = self.write_allow_config({"ip-tailnet": ["100.100.100.100"]})
        code, out, err = self.run_scan("--no-history", config=cfg)
        self.assertEqual(code, 0, err)
        self.assertIn("sem ocorrência", out)

    def test_allow_nao_esconde_outro_ip_na_mesma_linha(self):
        (self.repo / "a.txt").write_text(f"dns 100.100.100.100 e {IP}\n", encoding="utf-8")
        commit(self.repo, "dois ips")
        cfg = self.write_allow_config({"ip-tailnet": ["100.100.100.100"]})
        code, out, err = self.run_scan("--no-history", config=cfg)
        self.assertEqual(code, 1, err)
        self.assertIn("arvore    a.txt:1  [ip-tailnet]", out)
        self.assert_no_value(out, err)

    def test_allow_vale_por_categoria_e_no_historico(self):
        (self.repo / "a.txt").write_text("dns 100.100.100.100\n", encoding="utf-8")
        commit(self.repo, "dns")
        cfg = self.write_allow_config({"dominio": ["100.100.100.100"]})
        code, out, err = self.run_scan(config=cfg)
        self.assertEqual(code, 1, err)
        self.assertIn("[ip-tailnet]", out)
        cfg = self.write_allow_config({"ip-tailnet": ["100.100.100.100"]})
        code, out, err = self.run_scan(config=cfg)
        self.assertEqual(code, 0, err)
        self.assertNotIn("historico", out)

    def test_allow_malformado_sai_dois_sem_ecoar(self):
        cfg = self.write_allow_config({"ip-tailnet": [{"regex": "("}]})
        code, out, err = self.run_scan("--no-history", config=cfg)
        self.assertEqual(code, 2)
        self.assertIn("allow ip-tailnet, entrada 0: regex inválida", err)
        cfg = self.write_allow_config(["lista solta"])
        code, out, err = self.run_scan("--no-history", config=cfg)
        self.assertEqual(code, 2)

    def test_nao_e_repo_sai_dois(self):
        plain = self.tmp / "plano"
        plain.mkdir()
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ps.main([str(plain), "--config", str(self.cfg)])
        self.assertEqual(code, 2)
        self.assertIn("não é repo git", err.getvalue())

    # fixtures de sops montadas em runtime: o texto deste arquivo não pode casar com o scan
    def _sops_blob(self) -> str:
        return "token: " + "ENC" + "[AES256_GCM,data:abc,iv:x,tag:y,type:str]\n"

    def test_sops_valor_cifrado_na_arvore_vale_sem_config_de_sops(self):
        (self.repo / "a.yaml").write_text(self._sops_blob(), encoding="utf-8")
        commit(self.repo, "add")
        code, out, _ = self.run_scan("--no-history")
        self.assertEqual(code, 1)
        self.assertIn("a.yaml:1", out)
        self.assertIn("[sops]", out)
        self.assertNotIn("abc", out)

    def test_sops_metadado_recipient_e_chave_age(self):
        recipient = "age" + "1" + "q" * 58
        (self.repo / "m.yaml").write_text("sops:\n  age:\n    - recipient: " + recipient + "\n", encoding="utf-8")
        (self.repo / "k.txt").write_text("AGE-SECRET-KEY-" + "1ABC\n", encoding="utf-8")
        commit(self.repo, "add")
        code, out, _ = self.run_scan("--no-history")
        self.assertEqual(code, 1)
        for where in ("m.yaml:1", "m.yaml:3", "k.txt:1"):
            self.assertIn(where, out)
        self.assertNotIn(recipient, out)

    def test_sops_nome_de_arquivo_na_arvore_e_no_historico(self):
        for name in ("secrets.enc.yaml", ".sops.yaml", "chave.age"):
            (self.repo / name).write_text("x\n", encoding="utf-8")
        commit(self.repo, "add")
        git(self.repo, "rm", "-q", "-f", "secrets.enc.yaml", ".sops.yaml", "chave.age")
        commit(self.repo, "rm")
        code, out, _ = self.run_scan()
        self.assertEqual(code, 1)
        self.assertIn("caminho-hist", out)
        self.assertIn("secrets.enc.yaml", out)
        self.assertNotIn("caminho ", out)  # já removidos da árvore atual

    def test_sops_valor_removido_continua_no_historico(self):
        (self.repo / "a.yaml").write_text(self._sops_blob(), encoding="utf-8")
        commit(self.repo, "add")
        git(self.repo, "rm", "-q", "-f", "a.yaml")
        commit(self.repo, "rm")
        code, out, _ = self.run_scan()
        self.assertEqual(code, 1)
        self.assertIn("historico", out)

    def test_citar_sops_em_prosa_nao_casa(self):
        (self.repo / "doc.md").write_text("Segredos ficam no sops com age; veja o cofre.\nsops: cifra e decifra.\n", encoding="utf-8")
        commit(self.repo, "doc")
        code, out, _ = self.run_scan()
        self.assertEqual(code, 0, out)

    def test_sops_allow_nao_afrouxa_a_categoria_fixa(self):
        cfg = {**CONFIG, "allow": {"sops": [{"regex": "ENC"}]}}
        c = self.tmp / "allow.json"
        c.write_text(json.dumps(cfg), encoding="utf-8")
        (self.repo / "a.yaml").write_text(self._sops_blob(), encoding="utf-8")
        commit(self.repo, "add")
        code, out, _ = self.run_scan("--no-history", config=c)
        self.assertEqual(code, 1, out)


if __name__ == "__main__":
    unittest.main()
