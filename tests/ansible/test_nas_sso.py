"""SSO e pagina apps no NAS (arch-328, sec-208): o role `local_server` roda de verdade, local, com docker falso e uma
'VPS' local no inventario (pastas em tmp, sem root). Confere a migracao unica do banco do Authelia (com os
segredos que o banco precisa), os segredos gerados no NAS, o digest do Headscale lido da VPS (so o digest),
a falha fechada sem a VPS e o apps.json com os icones das extensoes. Pula sem ansible e git."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

import yaml

from test_ansible import HAVE_ANSIBLE
from test_nas import HAVE_GIT, Lab, changed

HS_DIGEST = "$pbkdf2-sha512$310000$c2FsdHNhbHRzYWx0$aGFzaGhhc2hoYXNo"


def verifies(digest: str, secret: str) -> bool:
    """O digest e pbkdf2-sha512 do segredo, no formato do Authelia (base64 adaptado)."""
    _, scheme, rounds, salt, value = digest.strip().split("$")
    decode = lambda text: base64.b64decode(text.replace(".", "+") + "=" * (-len(text) % 4))  # noqa: E731
    return scheme == "pbkdf2-sha512" and hashlib.pbkdf2_hmac(
        "sha512", secret.encode(), decode(salt), int(rounds)) == decode(value)


@unittest.skipUnless(HAVE_ANSIBLE and HAVE_GIT, "precisa de ansible-playbook e git")
class Sso(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.lab = Lab(Path(self._tmp.name))
        tmp = self.lab.tmp
        self.apps = tmp / "apps-root"
        self.home = tmp / "home"
        self.vps_secrets = tmp / "vps-secrets"
        self.vps_data = tmp / "vps-authelia"
        self.lab.publish("core", "services/local-server/authelia/compose.yaml", "services: {authelia: {image: x:1}}\n")
        self.lab.publish("instance", "redemoinho.yaml", yaml.safe_dump({"values": {
            "DOMAIN": "example.test", "APPS_ROOT": str(self.apps), "TAILNET_IP_NAS": "192.0.2.5",
            "BORDER_SERVER_ADMIN_USERS": ["fulano"], "BORDER_SERVER_GUEST_USERS": ["joao"]}}))
        manifest = yaml.safe_load(self.lab.manifest.read_text())
        manifest["stacks"] = [{"name": "authelia", "repo": "core", "file": "services/local-server/authelia/compose.yaml",
                               "project": "authelia"}]
        self.lab.manifest.write_text(yaml.safe_dump(manifest))
        inventory = yaml.safe_load((tmp / "inventory.yml").read_text())
        inventory["all"]["hosts"]["vps"] = {"ansible_connection": "local"}
        (tmp / "inventory.yml").write_text(yaml.safe_dump(inventory))
        uid, gid = os.getuid(), os.getgid()
        self.args = ("-e", json.dumps({
            "local_server_sso_uid": uid, "local_server_sso_gid": gid, "local_server_apps_uid": uid, "local_server_sso_users_key": "",
            "local_server_border_server_become": False, "local_server_border_server_secrets_root": str(self.vps_secrets),
            "local_server_sso_border_server_data": str(self.vps_data), "local_server_sso_border_server_snapshot": str(tmp / "vps-snapshot.sqlite3"),
            "local_server_data_dirs": {"authelia": [{"path": "authelia", "uid": uid, "gid": gid},
                                           {"path": "authelia-redis", "uid": uid, "gid": gid}],
                              "apps": [{"path": "apps", "uid": uid, "gid": gid},
                                       {"path": "apps/icons", "uid": uid, "gid": gid}]}}))
        (self.vps_secrets / "headscale").mkdir(parents=True)
        (self.vps_secrets / "headscale" / "headscale_oidc_client_secret_digest").write_text(HS_DIGEST + "\n")

    def run_play(self, *extra: str):
        return self.lab.run(*self.args, *extra)

    def ok(self, *extra: str):
        result = self.run_play(*extra)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def old_sso_on_the_vps(self) -> dict:
        """O SSO antigo: banco com uma pessoa (o `sub` OIDC dela), notificacoes e os segredos do banco."""
        self.vps_data.mkdir()
        db = sqlite3.connect(self.vps_data / "db.sqlite3")
        db.execute("create table user_opaque_identifier (username text, identifier text)")
        db.execute("insert into user_opaque_identifier values ('fulano', 'sub-do-fulano')")
        db.commit()
        db.close()
        (self.vps_data / "notifications.txt").write_text("aviso antigo\n")
        keys = self.vps_secrets / "authelia"
        keys.mkdir()
        values = {"authelia_storage_key": "a" * 64, "authelia_oidc_hmac_secret": "b" * 64,
                  "authelia_oidc_jwk.pem": "-----BEGIN PRIVATE KEY-----\nteste\n-----END PRIVATE KEY-----\n"}
        for name, value in values.items():
            (keys / name).write_text(value)
        return values

    def test_migration_brings_the_db_and_its_keys_once_and_keeps_the_vps_copy(self):
        values = self.old_sso_on_the_vps()
        result = self.ok()
        output = result.stdout + result.stderr
        data, secrets = self.apps / "authelia", self.home / ".config" / "authelia" / "secrets"
        db = sqlite3.connect(data / "db.sqlite3")
        self.assertEqual(db.execute("select identifier from user_opaque_identifier").fetchall(), [("sub-do-fulano",)])
        self.assertEqual(db.execute("pragma integrity_check").fetchone()[0], "ok")
        db.close()
        self.assertEqual((data / "db.sqlite3").stat().st_mode & 0o777, 0o600)
        self.assertEqual((data / "notifications.txt").read_text(), "aviso antigo\n")
        # A chave de storage cifra o banco: tem de ser a mesma; o hmac e a JWK mantem os tokens do OIDC.
        for name, value in values.items():
            self.assertEqual((secrets / name).read_text(), value, name)
        self.assertNotIn(values["authelia_storage_key"], output, "segredo nunca no log")
        self.assertNotIn("sub-do-fulano", output, "o banco nunca no log")
        self.assertEqual(secrets.stat().st_mode & 0o777, 0o700)
        for path in secrets.iterdir():
            expected = 0o444 if path.name == "redis_requirepass.conf" else 0o400
            self.assertEqual(path.stat().st_mode & 0o777, expected, path.name)
        # Gerados no NAS (sessao, reset, senha do Redis) e o snippet do Redis derivado da senha.
        for name in ("authelia_session_secret", "authelia_reset_jwt_secret", "authelia_redis_password"):
            self.assertRegex((secrets / name).read_text(), r"^[0-9a-f]{64}$", name)
        password = (secrets / "authelia_redis_password").read_text()
        self.assertEqual((secrets / "redis_requirepass.conf").read_text(), f"requirepass {password}\n")
        self.assertNotIn(password, output, "segredo nunca no log")
        # Do Headscale, so o digest vem da VPS; o do Vaultwarden e derivado do segredo que nasceu no NAS.
        self.assertEqual((secrets / "headscale_oidc_client_secret_digest").read_text(), HS_DIGEST + "\n")
        vault = (self.home / ".config" / "oidc-clients" / "vaultwarden").read_text()
        self.assertTrue(verifies((secrets / "vaultwarden_oidc_client_secret_digest").read_text(), vault))
        self.assertFalse((secrets / "headscale_oidc_client_secret").exists(), "o segredo do Headscale fica na VPS")
        config = (self.home / ".config" / "authelia" / "configuration.yml").read_text()
        self.assertIn("client_id: vaultwarden", config)
        # A VPS fica como estava (a limpeza e `border_server_sso_purge`) e o snapshot temporario saiu.
        self.assertTrue((self.vps_data / "db.sqlite3").is_file())
        self.assertFalse((self.lab.tmp / "vps-snapshot.sqlite3").exists())
        self.assertRegex((self.lab.tmp / "docker.log").read_text(), r"-p authelia .*\brestart\b")

        # Segunda rodada: nada muda nem reinicia; o banco do NAS nunca e sobrescrito pelo da VPS.
        db = sqlite3.connect(self.vps_data / "db.sqlite3")
        db.execute("insert into user_opaque_identifier values ('outro', 'sub-novo')")
        db.commit()
        db.close()
        (self.lab.tmp / "docker.log").write_text("")
        second = self.ok()
        self.assertEqual(changed(second), 0, second.stdout)
        self.assertNotIn(" restart", (self.lab.tmp / "docker.log").read_text())
        db = sqlite3.connect(data / "db.sqlite3")
        self.assertEqual(db.execute("select count(*) from user_opaque_identifier").fetchone()[0], 1)
        db.close()

    def test_without_the_vps_the_first_run_fails_closed_and_later_runs_keep_the_digest(self):
        # VPS inacessivel e o NAS sem banco: nunca sobe um banco vazio (trocaria o `sub` de todo mundo).
        inventory = yaml.safe_load((self.lab.tmp / "inventory.yml").read_text())
        inventory["all"]["hosts"]["vps"] = {"ansible_connection": "ssh", "ansible_port": 1,
                                            "ansible_ssh_common_args": "-o ConnectTimeout=2 -o BatchMode=yes"}
        (self.lab.tmp / "inventory.yml").write_text(yaml.safe_dump(inventory))
        result = self.run_play("-e", "local_server_border_server_address=127.0.0.1")
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertIn("a VPS nao respondeu", output)
        self.assertIn("nao ficaram de pe", output)
        self.assertFalse((self.apps / "authelia" / "db.sqlite3").exists())

        # Casa ja migrada (banco e digest no NAS): sem a VPS, segue com o digest que tem e avisa.
        secrets = self.home / ".config" / "authelia" / "secrets"
        (self.apps / "authelia" / "db.sqlite3").write_bytes(b"")
        (secrets / "headscale_oidc_client_secret_digest").write_text(HS_DIGEST + "\n")
        result = self.run_play("-e", "local_server_border_server_address=127.0.0.1")
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn("a VPS nao entregou o digest do Headscale", output)

    def test_fresh_house_and_a_digest_in_the_wrong_shape(self):
        # Sem banco na VPS: instalacao limpa (nada a migrar). Digest fora do formato: nao entra, e sem ele
        # o Authelia nao sobe.
        (self.vps_secrets / "headscale" / "headscale_oidc_client_secret_digest").write_text("x\ny: injetado\n")
        result = self.run_play()
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertIn("border_server_derived", output)
        self.assertNotIn("injetado", output)
        secrets = self.home / ".config" / "authelia" / "secrets"
        self.assertFalse((secrets / "headscale_oidc_client_secret_digest").exists())
        self.assertRegex((secrets / "authelia_storage_key").read_text(), r"^[0-9a-f]{64}$")
        self.assertIn("BEGIN PRIVATE KEY", (secrets / "authelia_oidc_jwk.pem").read_text())
        (self.vps_secrets / "headscale" / "headscale_oidc_client_secret_digest").write_text(HS_DIGEST + "\n")
        self.ok()
        self.assertFalse((self.apps / "authelia" / "db.sqlite3").exists(), "o Authelia cria o banco novo ao subir")

    def test_apps_page_gets_the_rendered_apps_json_and_only_slug_icons(self):
        manifest = yaml.safe_load(self.lab.manifest.read_text())
        manifest["stacks"] = [{"name": "apps", "repo": "core", "file": "services/web/compose.yaml", "project": "apps"}]
        self.lab.manifest.write_text(yaml.safe_dump(manifest))
        icons = self.lab.tmp / "icons"
        icons.mkdir()
        (icons / "midia.svg").write_text("<svg/>")
        (icons / "Ruim.svg").write_text("<svg/>")
        extra = ("-e", json.dumps({"local_server_apps_extra_icons": [str(icons)], "local_server_apps_render_args": ["--enabled", "lute"]}))
        self.ok(*extra)
        data = json.loads((self.apps / "apps" / "apps.json").read_text())
        self.assertEqual(set(data), {"generated_on", "apps"})
        self.assertEqual([a["name"] for a in data["apps"]], ["lute"])
        self.assertEqual(sorted(p.name for p in (self.apps / "apps" / "icons").iterdir()), ["midia.svg"])
        self.assertEqual(changed(self.ok(*extra)), 0, "o apps.json so muda quando o catalogo muda")
