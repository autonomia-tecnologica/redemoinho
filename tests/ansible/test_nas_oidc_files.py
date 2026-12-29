"""Arquivo de config de cliente OIDC (sec-208; `file` em `oidc_clients`, tasks/oidc_files.yml): o role `local_server`
roda de verdade, local, com docker falso. O template do repo vira o arquivo do stack (0600, pasta 0700) antes do
`up -d`, com o segredo nascido no NAS; repetir nao escreve nem reinicia; mudou, reinicia so o servico declarado;
sem segredo valido, falha fechado e o arquivo fica. E o caminho do immich.json do Immich. Pula sem ansible e git."""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

import yaml

from test_ansible import HAVE_ANSIBLE
from test_nas import HAVE_GIT, Lab, changed

TEMPLATE = '{"secret": {{ oidc_secret | to_json }}, "site": {{ local_server_values.WEB_DOMAIN | to_json }}, "v": 1}\n'


@unittest.skipUnless(HAVE_ANSIBLE and HAVE_GIT, "precisa de ansible-playbook e git")
class OidcFile(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.lab = Lab(Path(self._tmp.name))
        self.lab.publish("core", "services/web/app.json.j2", TEMPLATE)
        manifest = yaml.safe_load(self.lab.manifest.read_text())
        manifest["oidc_clients"] = [{"name": "web", "digest": "web_oidc_client_secret_digest", "stack": "web",
                                     "file": {"repo": "core", "template": "services/web/app.json.j2",
                                              "dest": ".config/web/app.json", "restart": ["web"]}}]
        self.lab.manifest.write_text(yaml.safe_dump(manifest))
        home = self.lab.tmp / "home"
        self.store, self.dest = home / ".config" / "oidc-clients", home / ".config" / "web" / "app.json"
        self.docker_log = self.lab.tmp / "docker.log"

    def ok(self):
        result = self.lab.run()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def test_rendered_before_up_idempotent_and_restarts_only_the_service(self):
        result = self.ok()
        output = result.stdout + result.stderr
        secret = (self.store / "web").read_text()
        self.assertEqual(json.loads(self.dest.read_text()), {"secret": secret, "site": "app.example.test", "v": 1})
        self.assertEqual(self.dest.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.dest.parent.stat().st_mode & 0o777, 0o700)
        self.assertNotIn(secret, output, "segredo nunca no log")
        self.assertNotIn(secret, (self.dest.parent / ".env").read_text(), "o segredo vai so para o arquivo")
        # Order inside the stack: the file exists before the `up -d`.
        self.assertLess(output.index("web: arquivo de config do cliente OIDC"), output.index("web: up -d --wait"))
        # Repeat: nothing written, nothing restarted.
        self.docker_log.write_text("")
        self.assertEqual(changed(self.ok()), 0, "repetir nao muda nada")
        self.assertNotIn(" restart", self.docker_log.read_text())
        # Template changed: only the declared service restarts, not the whole stack.
        self.lab.publish("core", "services/web/app.json.j2", TEMPLATE.replace('"v": 1', '"v": 2'))
        self.ok()
        self.assertEqual(json.loads(self.dest.read_text())["v"], 2)
        restarts = [line for line in self.docker_log.read_text().splitlines() if " restart" in line]
        self.assertEqual(len(restarts), 1, restarts)
        self.assertRegex(restarts[0], r"-p web .*\brestart web$")

    def test_lost_secret_is_regenerated_and_reaches_the_file(self):
        self.ok()
        old = (self.store / "web").read_text()
        (self.store / "web").unlink()
        self.docker_log.write_text("")
        self.ok()
        fresh = (self.store / "web").read_text()
        self.assertNotEqual(fresh, old)
        self.assertEqual(json.loads(self.dest.read_text())["secret"], fresh)
        self.assertTrue(re.search(r"\brestart web$", self.docker_log.read_text(), re.M))

    def test_broken_secret_fails_closed_and_keeps_the_file(self):
        self.ok()
        before = self.dest.read_text()
        (self.store / "web").write_text("x\ny=injetado\n")
        result = self.lab.run()
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertIn("sem o segredo do cliente OIDC web", output)
        self.assertNotIn("injetado", output)
        self.assertEqual(self.dest.read_text(), before)

    def test_dest_outside_the_home_is_refused(self):
        manifest = yaml.safe_load(self.lab.manifest.read_text())
        manifest["oidc_clients"][0]["file"]["dest"] = "../escape.json"
        self.lab.manifest.write_text(yaml.safe_dump(manifest))
        result = self.lab.run()
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("`file` precisa", result.stdout + result.stderr)
        self.assertFalse((self.lab.tmp / "escape.json").exists())


if __name__ == "__main__":
    unittest.main()
