"""NAS por Ansible: o role `local_server` roda de verdade, local, contra um manifesto temporario e arvores git
reais (sem NAS, sem rede, sem root: tudo em tmp, escopo `user`, systemd desligado, docker falso).
O host recebe o artefato da arvore de trabalho do desktop, nunca um clone. Pula sem ansible e git."""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from test_ansible import ANSIBLE, HAVE_ANSIBLE, ROLES, _command

PLAYBOOK = ANSIBLE / "playbooks" / "nas.yml"
HAVE_GIT = shutil.which("git") is not None
FAKE_DOCKER = """#!/bin/sh
echo "$@" >> "$FAKE_DOCKER_LOG"
case "$*" in
  *" config --services"*) echo web ;;
  *" ps --services"*) [ -f "$FAKE_DOCKER_UP" ] && [ -z "$FAKE_DOCKER_STUCK" ] && echo web ;;
  *" config --format json"*) echo '{"services": {}}' ;;
  *"-p bad "*" up -d"*) echo "boom: pull access denied" >&2; exit 1 ;;
  *" logs "*) printf "\\033[2Kcaddy  | {\\"msg\\":\\"loading initial config: loading new config: listen tcp 192.0.2.5:443: bind: cannot assign requested address\\"}\\n" ;;
  *" up -d"*) [ -n "$FAKE_DOCKER_STUCK" ] && { echo "container web-1 is restarting" >&2; exit 1; }
    [ -f "$FAKE_DOCKER_UP" ] || { touch "$FAKE_DOCKER_UP"; echo "Container web Started" >&2; } ;;
esac
exit 0
"""


def git(cwd: Path, *args: str) -> str:
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.test",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.test")
    return subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", *args],
                          cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


class Lab:
    """Um checkout git por repo (a fonte no desktop) e o caminho do artefato no 'host'."""

    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.out = tmp / "out"
        self.out.mkdir()
        self.work = {}
        self.host = {}
        (tmp / "host").mkdir()
        for name in ("core", "instance"):
            work = tmp / f"work-{name}"
            work.mkdir()
            git(work, "init", "-q", "-b", "main")
            self.work[name], self.host[name] = work, tmp / "host" / name
        self.publish("core", "a.service", "[Unit]\nDescription=v1\n")
        self.publish("core", "conf/x.conf", "x=1\n")
        self.publish("core", "bin/run.sh", "#!/bin/sh\necho v1\n")
        self.publish("core", "services/web/compose.yaml", "services: {web: {image: x:1}}\n")
        self.publish("instance", "redemoinho.yaml", "values:\n  WEB_DOMAIN: app.example.test\n")
        self.manifest = tmp / "deploy.yaml"
        self.write_manifest()
        docker = tmp / "docker"
        docker.write_text(FAKE_DOCKER)
        docker.chmod(docker.stat().st_mode | stat.S_IXUSR)
        self.docker = docker
        (tmp / "inventory.yml").write_text(yaml.safe_dump({"all": {"hosts": {"nas": {
            "ansible_connection": "local", "redemoinho_instance_marker": "teste",
            "local_server_manifest_file": str(self.manifest), "local_server_systemd": False,
            "local_server_docker_cmd": str(docker), "local_server_home": str(tmp / "home"),
            "local_server_values_file": str(self.work["instance"] / "redemoinho.yaml"),
            "local_server_etc_root": str(tmp / "etc"), "local_server_values_become": False}}}}))

    def publish(self, repo: str, path: str, text: str) -> None:
        target = self.work[repo] / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
        git(self.work[repo], "add", "-A")
        git(self.work[repo], "commit", "-q", "-m", f"muda {path}")

    def write_manifest(self) -> None:
        repos = [{"name": n, "local": str(self.work[n]), "path": str(self.host[n])}
                 for n in ("core", "instance")]
        manifest = {
            "version": 1,
            "repos": repos,
            "units": [
                {"name": "a.service", "repo": "core", "source": "a.service", "scope": "user",
                 "dest": str(self.out / "systemd" / "a.service"), "link": True},
                {"name": "b.service", "repo": "core", "source": "a.service", "scope": "user",
                 "dest": str(self.out / "systemd" / "b.service"), "mode": "0644"},
            ],
            "dropins": [{"name": "d", "repo": "core", "source": "conf/x.conf", "scope": "user",
                         "dest": str(self.out / "dropin.d" / "x.conf"), "mode": "0644"}],
            "files": [{"name": "run", "repo": "core", "source": "bin/run.sh", "scope": "user",
                       "dest": str(self.out / "lib" / "run.sh"), "mode": "0755"}],
            "symlinks": [{"name": "run-link", "repo": "core", "source": "bin/run.sh", "scope": "user",
                          "dest": str(self.out / "bin" / "run")}],
            "stacks": [{"name": "web", "repo": "core", "file": "services/web/compose.yaml", "project": "web"}],
        }
        self.manifest.write_text(yaml.safe_dump(manifest))

    def run(self, *extra: str, env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        home = self.tmp / "home"
        home.mkdir(exist_ok=True)
        env = dict(os.environ, HOME=str(home), ANSIBLE_HOME=str(self.tmp / "ah"),
                   ANSIBLE_LOCAL_TEMP=str(self.tmp / "ah" / "tmp"), ANSIBLE_CONFIG=str(ANSIBLE / "ansible.cfg"), ANSIBLE_REMOTE_TEMP=str(self.tmp / "ah" / "remote"),
                   ANSIBLE_ROLES_PATH=str(ROLES), ANSIBLE_NOCOLOR="1",
                   FAKE_DOCKER_LOG=str(self.tmp / "docker.log"), FAKE_DOCKER_UP=str(self.tmp / "docker.up"), **(env_extra or {}))
        return subprocess.run([*_command(), "-i", str(self.tmp / "inventory.yml"), str(PLAYBOOK),
                               "--skip-tags", "system,sudoers,packages", *extra],
                              cwd=self.tmp, env=env, capture_output=True, text=True, check=False, timeout=240)


def changed(result: subprocess.CompletedProcess[str]) -> int:
    match = re.search(r"changed=(\d+)", result.stdout)
    assert match, result.stdout + result.stderr
    return int(match.group(1))


@unittest.skipUnless(HAVE_ANSIBLE and HAVE_GIT, "precisa de ansible-playbook e git")
class NasRole(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.lab = Lab(Path(self._tmp.name))

    def ok(self, *extra: str) -> subprocess.CompletedProcess[str]:
        result = self.lab.run(*extra)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def test_install_repeat_and_update_from_the_worktree(self):
        # Um cenario so: cada execucao do playbook custa caro, entao as conferencias a compartilham.
        out, host = self.lab.out, self.lab.host

        # Primeira execucao: instala cada secao e o host recebe o artefato, sem git.
        self.ok()
        self.assertEqual(os.readlink(out / "systemd" / "a.service"), str(host["core"] / "a.service"))
        self.assertEqual((out / "systemd" / "b.service").read_text(), "[Unit]\nDescription=v1\n")
        self.assertEqual((out / "dropin.d" / "x.conf").read_text(), "x=1\n")
        self.assertEqual((out / "lib" / "run.sh").stat().st_mode & 0o777, 0o755)
        self.assertEqual(os.readlink(out / "bin" / "run"), str(host["core"] / "bin" / "run.sh"))
        stamp = (host["core"] / ".redemoinho-artifact").read_text().splitlines()
        self.assertEqual(len(stamp), 2)
        self.assertRegex(stamp[0], r"^[0-9a-f]{64}$")
        self.assertEqual(stamp[1], "worktree")
        for name in ("core", "instance"):
            self.assertFalse((host[name] / ".git").exists(), name)

        # Repetir sem mudanca nao altera nada.
        second = self.ok()
        self.assertEqual(changed(second), 0, second.stdout)

        # Commit novo chega ao host e o que sobrou la e descartado.
        (host["core"] / "local.txt").write_text("sobra\n")
        self.lab.publish("core", "conf/x.conf", "x=2\n")
        self.ok()
        self.assertEqual((out / "dropin.d" / "x.conf").read_text(), "x=2\n")
        self.assertFalse((host["core"] / "local.txt").exists())

        # Mudanca sem commit tambem e publicada.
        (self.lab.work["core"] / "bin" / "run.sh").write_text("mexido\n")
        self.ok()
        self.assertEqual((out / "lib" / "run.sh").read_text(), "mexido\n")
        self.assertEqual(changed(self.ok()), 0)

    def test_stack_env_is_overwritten_from_the_repo_and_the_old_one_is_kept_aside(self):
        config = self.lab.tmp / "home" / ".config" / "web"
        config.mkdir(parents=True)
        (config / ".env").write_text("WEB_DOMAIN=local\nSECRET=x\n")
        self.ok()
        env = config / "site.env"
        self.assertEqual(env.read_text(), "WEB_DOMAIN=app.example.test\n")
        self.assertEqual(env.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("SECRET", (config / ".env").read_text())
        self.assertEqual((config / ".env").stat().st_mode & 0o777, 0o600)
        kept = [p.read_text() for p in config.glob(".env.*~")]
        self.assertEqual(kept, ["WEB_DOMAIN=local\nSECRET=x\n"])
        log = (self.lab.tmp / "docker.log").read_text()
        self.assertIn(f"--env-file {env} --env-file {config / '.env'}", log)

    def test_caddy_tls_swap_point_writes_only_in_static_mode(self):
        """Ponto de troca do TLS: `dns01` (producao) deixa o caddy.env igual; so o lab escreve CADDY_TLS=static.

        A tarefa grava como root (dono root:root), entao o teste renderiza o `content` da tarefa com
        o Jinja do Ansible (trim_blocks) em vez de rodar o play."""
        import jinja2

        tasks = yaml.safe_load((ROLES / "local_server" / "tasks" / "values_files.yml").read_text())
        task = [t for t in tasks if t["name"] == "Valores do Caddy do NAS (caddy.env)"][0]
        template = jinja2.Environment(trim_blocks=True).from_string(task["ansible.builtin.copy"]["content"])
        values = {"DOMAIN": "example.test", "TAILNET_IP_PC": "192.0.2.8",
                  "TAILNET_IP_NAS": "192.0.2.5", "BORDER_SERVER_TAILNET_IP": "192.0.2.6",
                  "DNS_PROVIDER": "exemplo"}
        default = yaml.safe_load((ROLES / "local_server" / "defaults" / "main.yml").read_text())["local_server_caddy_tls"]
        self.assertEqual(default, "dns01")
        prod = template.render(local_server_values=values, local_server_caddy_tls=default)
        self.assertNotIn("CADDY_TLS", prod)
        self.assertTrue(prod.endswith("BORDER_SERVER_TAILNET_IP=192.0.2.6\nDNS_PROVIDER=exemplo\n"), prod)
        lab = template.render(local_server_values=values, local_server_caddy_tls="static")
        self.assertEqual(lab, prod + "CADDY_TLS=static\n")
        guard = [t for t in tasks if t["name"] == "Modo de TLS do Caddy do NAS"][0]
        known, brake = guard["ansible.builtin.assert"]["that"]
        self.assertIn("['dns01', 'static']", known)
        # Freio: `static` so com dominio `.test` (reservado, nunca e o de producao).
        allowed = jinja2.Environment().compile_expression(brake)
        self.assertTrue(allowed(local_server_caddy_tls="static", local_server_values={"DOMAIN": "lab.test"}))
        self.assertTrue(allowed(local_server_caddy_tls="dns01", local_server_values={"DOMAIN": "example.com"}))
        for domain in ("example.com", "test.example.com", "lab.test.example.com", ""):
            self.assertFalse(allowed(local_server_caddy_tls="static", local_server_values={"DOMAIN": domain}), domain)
        self.assertFalse(allowed(local_server_caddy_tls="static", local_server_values={}))

    def add_bad_stack_first(self) -> None:
        manifest = yaml.safe_load(self.lab.manifest.read_text())
        manifest["stacks"].insert(0, {"name": "bad", "repo": "core", "file": "services/web/compose.yaml",
                                       "project": "bad"})
        self.lab.manifest.write_text(yaml.safe_dump(manifest))

    def test_a_failing_stack_does_not_stop_the_others_and_the_deploy_fails_naming_it(self):
        self.add_bad_stack_first()
        result = self.lab.run()
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertIn("nao ficaram de pe", output)
        self.assertIn("bad", output)
        log = (self.lab.tmp / "docker.log").read_text()
        self.assertIn("-p web", log)
        self.assertTrue((self.lab.tmp / "docker.up").exists(), "a stack web deveria ter subido apos a falha da bad")

    def test_service_that_does_not_stay_up_fails_the_deploy_with_its_name(self):
        result = self.lab.run(env_extra={"FAKE_DOCKER_STUCK": "1"})
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertIn("up -d --wait", output)
        self.assertIn("web-1 is restarting", output)
        self.assertIn("cannot assign requested address", output, "o fim do log (o motivo) tem de vir no erro")
        self.assertNotIn("\x1b[2K", output)

    def test_caddy_dirs_and_log_get_group_write_for_the_container(self):
        manifest = yaml.safe_load(self.lab.manifest.read_text())
        manifest["stacks"].append({"name": "caddy", "repo": "core", "file": "services/web/compose.yaml",
                                   "project": "caddy"})
        self.lab.manifest.write_text(yaml.safe_dump(manifest))
        log = self.lab.tmp / "home" / ".local" / "state" / "caddy" / "access.log"
        log.parent.mkdir(parents=True)
        log.write_text("")
        log.chmod(0o660)
        import getpass
        cert = self.lab.tmp / "home" / ".local" / "share" / "caddy" / "caddy" / "last_clean.json"
        cert.parent.mkdir(parents=True)
        cert.write_text("{}")
        cert.chmod(0o600)
        files = {"local_server_home_trees": {"caddy": [{"path": ".local/share/caddy", "owner": getpass.getuser()}]},
                 "local_server_home_files": {"caddy": [{"path": ".local/state/caddy/access.log",
                                               "owner": getpass.getuser(), "mode": "0640"}]}}
        args = ("-e", f"local_server_caddy_gid={os.getgid()}", "-e", json.dumps(files))
        self.ok(*args)
        docker_log = self.lab.tmp / "docker.log"
        self.assertIn(" restart", docker_log.read_text(), "mudou a permissao: o container que ja estava de pe reinicia")
        docker_log.write_text("")
        self.ok(*args)
        self.assertNotIn(" restart", docker_log.read_text(), "nada mudou: nao reinicia a toa")
        for rel in (".local/share/caddy", ".local/state/caddy"):
            mode = (self.lab.tmp / "home" / rel).stat().st_mode
            self.assertTrue(mode & stat.S_IWGRP and mode & stat.S_ISGID, rel)
        self.assertEqual(cert.stat().st_gid, os.getgid())
        self.assertEqual(cert.stat().st_mode & 0o777, 0o600, "a arvore muda dono e grupo, nao o modo")
        # 0640: e o modo que o Caddy pede ao abrir; mais permissivo o faria falhar no chmod (sem FOWNER).
        self.assertEqual(log.stat().st_mode & 0o777, 0o640)

    def test_all_stacks_up_is_a_clean_deploy(self):
        self.ok()

    def test_check_diff_writes_nothing(self):
        self.ok()
        self.lab.publish("core", "conf/x.conf", "x=3\n")
        before = (self.lab.out / "dropin.d" / "x.conf").read_text()
        stamp_before = (self.lab.host["core"] / ".redemoinho-artifact").read_text()
        result = self.ok("--check", "--diff")
        self.assertIn("publicaria", result.stdout)
        self.assertEqual((self.lab.out / "dropin.d" / "x.conf").read_text(), before)
        self.assertEqual((self.lab.host["core"] / ".redemoinho-artifact").read_text(), stamp_before)

    def test_check_without_artifact_stops_and_writes_nothing(self):
        self.ok("--tags", "repos")
        shutil.rmtree(self.lab.host["core"])
        result = self.ok("--check")
        self.assertIn("artefato ausente", result.stdout)
        self.assertFalse(self.lab.host["core"].exists())
        self.assertEqual(list(self.lab.out.iterdir()), [])

    def test_placeholder_manifest_is_refused(self):
        self.lab.manifest.write_text(self.lab.manifest.read_text() + "# /CAMINHO/DO/DISCO\n")
        result = self.lab.run()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("placeholder", result.stdout + result.stderr)

    def test_missing_manifest_var_is_refused(self):
        inv = self.lab.tmp / "inventory.yml"
        data = yaml.safe_load(inv.read_text())
        data["all"]["hosts"]["nas"]["local_server_manifest_file"] = "CHANGEME"
        inv.write_text(yaml.safe_dump(data))
        result = self.lab.run()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("local_server_manifest_file", result.stdout + result.stderr)

    def test_missing_var_is_refused_even_with_a_tag(self):
        """`--tags` estreita o que aplica, nunca a conferencia: sem isto a falha viria no meio do deploy."""
        for var, extra in (("local_server_manifest_file", ()), ("api_src_dir", ("-e", "api_enabled=true"))):
            with self.subTest(var):
                result = self.lab.run("--tags", "units", *extra, "-e", f"{var}=CHANGEME")
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn(f"a variavel `{var}` falta", result.stdout + result.stderr)

    def test_tags_narrow_the_run(self):
        # O artefato ja existe de um deploy anterior; a tag so estreita o que roda agora.
        self.ok("--tags", "repos")
        self.ok("--tags", "units")
        self.assertTrue((self.lab.out / "systemd" / "a.service").is_symlink())
        self.assertFalse((self.lab.out / "lib").exists())
        self.assertFalse((self.lab.tmp / "docker.log").exists())

    def add_credentials(self) -> tuple[str, ...]:
        manifest = yaml.safe_load(self.lab.manifest.read_text())
        manifest["credentials"] = [
            {"name": "app-admin", "user": "admin", "caddy_file": "app-login-admin.json",
             "caddy_format": "json_body", "stack": "web", "env": "APP_ADMIN_PASSWORD_FILE",
             "owner": str(os.getuid())},
            {"name": "book-admin", "user": "admin", "caddy_file": "book-basic", "caddy_format": "basic"},
            {"name": "book-guest", "user": "guest", "caddy_file": "book-basic-guest", "caddy_format": "basic"},
            {"name": "form-admin", "user": "admin", "caddy_file": "form-login-admin.form",
             "caddy_format": "form_body"},
        ]
        self.lab.manifest.write_text(yaml.safe_dump(manifest))
        return ("-e", f"local_server_caddy_gid={os.getgid()}")

    def test_credentials_are_generated_once_and_feed_the_caddy_and_the_app(self):
        """sec-206 item 3: senha gerada no host uma vez; Caddy le pelo grupo; o app le a copia dele."""
        import base64

        args = self.add_credentials()
        result = self.ok(*args)
        home = self.lab.tmp / "home"
        store = home / ".config" / "redemoinho" / "secrets"
        self.assertEqual(store.stat().st_mode & 0o777, 0o700)
        self.assertFalse((home / ".config" / "app-credentials").exists(), "o diretório antigo não nasce mais")
        passwords = {}
        for name in ("app-admin", "book-admin", "book-guest", "form-admin"):
            svc, _, cred = name.rpartition("-")
            self.assertEqual((store / svc).stat().st_mode & 0o777, 0o700, name)
            path = store / svc / cred
            self.assertEqual(path.stat().st_mode & 0o777, 0o600, name)
            passwords[name] = path.read_text().strip()
            self.assertRegex(passwords[name], r"^[0-9a-f]{32}$", name)
        self.assertEqual(len(set(passwords.values())), 4, "cada credencial tem a sua senha")
        for value in passwords.values():
            self.assertNotIn(value, result.stdout + result.stderr, "senha nunca no log")
        creds = home / ".config" / "caddy" / "site" / "creds"
        self.assertEqual(creds.stat().st_mode & 0o777, 0o750)
        self.assertEqual(creds.stat().st_gid, os.getgid())
        self.assertEqual(creds.parent.stat().st_mode & 0o777, 0o755, "o site do Caddy segue atravessavel")
        body = (creds / "app-login-admin.json").read_text()
        self.assertEqual(json.loads(body), {"Username": "admin", "Pw": passwords["app-admin"]})
        self.assertNotIn(" ", body)
        for name, user, file in (("book-admin", "admin", "book-basic"), ("book-guest", "guest", "book-basic-guest")):
            text = (creds / file).read_text()
            self.assertTrue(text.startswith("Basic "), text)
            self.assertEqual(base64.b64decode(text[len("Basic "):]).decode(), f"{user}:{passwords[name]}")
        # form_body: corpo urlencoded pronto para o request_body do Caddy, sem \n no fim.
        form = (creds / "form-login-admin.form").read_text()
        self.assertEqual(form, f"username=admin&password={passwords['form-admin']}")
        for path in creds.iterdir():
            self.assertEqual(path.stat().st_mode & 0o777, 0o640, path.name)
            self.assertEqual(path.stat().st_gid, os.getgid(), path.name)
        app = home / ".config" / "web" / "app-admin.password"
        self.assertEqual(app.read_text(), passwords["app-admin"])
        self.assertEqual(app.stat().st_mode & 0o777, 0o400)
        self.assertIn(f"APP_ADMIN_PASSWORD_FILE={app}\n", (home / ".config" / "web" / ".env").read_text())
        docker_log = self.lab.tmp / "docker.log"
        self.assertIn(" restart", docker_log.read_text(), "a senha do app chegou: o stack reinicia")
        # Segunda rodada: nada se regera nem reinicia.
        docker_log.write_text("")
        second = self.ok(*args)
        self.assertEqual(changed(second), 0, second.stdout)
        for name, value in passwords.items():
            svc, _, cred = name.rpartition("-")
            self.assertEqual((store / svc / cred).read_text().strip(), value, name)
        self.assertNotIn(" restart", docker_log.read_text())
        # A senha apagada e regerada, e o app reinicia para ler o arquivo novo.
        (store / "app" / "admin").unlink()
        self.ok(*args)
        self.assertNotEqual((store / "app" / "admin").read_text().strip(), passwords["app-admin"])
        self.assertEqual(app.read_text(), (store / "app" / "admin").read_text().strip())
        self.assertIn(" restart", docker_log.read_text())

    def test_oidc_client_secret_is_born_on_the_nas_and_reaches_the_stack_env(self):
        """sec-208: o segredo do cliente OIDC nasce no NAS (so se faltar), o .env do stack o recebe e nada
        vem da VPS; perdido, o deploy seguinte regera e reinicia o stack."""
        manifest = yaml.safe_load(self.lab.manifest.read_text())
        manifest["oidc_clients"] = [{"name": "web", "digest": "web_oidc_client_secret_digest",
                                     "stack": "web", "env": "WEB_OIDC_SECRET"}]
        self.lab.manifest.write_text(yaml.safe_dump(manifest))
        home = self.lab.tmp / "home"
        store, env = home / ".config" / "oidc-clients", home / ".config" / "web" / ".env"
        result = self.ok()
        self.assertEqual(store.stat().st_mode & 0o777, 0o700)
        secret = (store / "web").read_text()
        self.assertRegex(secret, r"^[0-9a-f]{64}$", "hex sem quebra de linha")
        self.assertEqual((store / "web").stat().st_mode & 0o777, 0o600)
        self.assertIn(f"WEB_OIDC_SECRET={secret}\n", env.read_text())
        self.assertNotIn(secret, result.stdout + result.stderr, "segredo nunca no log")
        # O cliente do nucleo (vaultwarden) tambem nasce aqui, mesmo sem o stack neste lab.
        self.assertRegex((store / "vaultwarden").read_text(), r"^[0-9a-f]{64}$")
        docker_log = self.lab.tmp / "docker.log"
        docker_log.write_text("")
        self.assertEqual(changed(self.ok()), 0, "repetir nao muda nada")
        self.assertNotIn(" restart", docker_log.read_text())
        # Perdido: o deploy regera, o .env recebe o novo e o stack reinicia para ler.
        (store / "web").unlink()
        self.ok()
        fresh = (store / "web").read_text()
        self.assertNotEqual(fresh, secret)
        self.assertIn(f"WEB_OIDC_SECRET={fresh}\n", env.read_text())
        self.assertRegex(docker_log.read_text(), r"-p web .*\brestart\b")
        # Formato quebrado (ex.: editado a mao): so o stack falha, com o motivo, e o .env fica.
        (store / "web").write_text("x\ny=injetado\n")
        result = self.lab.run()
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertIn("sem o segredo do cliente OIDC web", output)
        self.assertNotIn("injetado", output)
        self.assertIn(f"WEB_OIDC_SECRET={fresh}\n", env.read_text())

    def test_credentials_check_mode_generates_nothing(self):
        args = self.add_credentials()
        self.ok("--check", "--diff", *args)
        self.assertFalse((self.lab.tmp / "home" / ".config" / "redemoinho" / "secrets" / "app").exists())
        self.assertFalse((self.lab.tmp / "home" / ".config" / "caddy" / "site" / "creds").exists())

    def test_credentials_refuse_a_role_that_is_not_admin_or_guest(self):
        manifest = yaml.safe_load(self.lab.manifest.read_text())
        manifest["credentials"] = [{"name": "x", "user": "root", "caddy_file": "x", "caddy_format": "basic"}]
        self.lab.manifest.write_text(yaml.safe_dump(manifest))
        result = self.lab.run()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("admin|guest", result.stdout + result.stderr)

    def test_obsolete_star_removes_only_matches_after_the_requirement_and_restarts_the_stack(self):
        plugins = self.lab.tmp / "appdata" / "plugins"
        (plugins / "Velho_1.2.3.4").mkdir(parents=True)
        (plugins / "Velho_1.2.3.4" / "x.dll").write_text("x")
        (plugins / "Fica_1.0").mkdir()
        (plugins / "configurations").mkdir()
        (plugins / "configurations" / "Jellyfin.Plugin.Velho.xml").write_text("<x/>")
        requires = self.lab.tmp / "state.py"
        manifest = yaml.safe_load(self.lab.manifest.read_text())
        manifest["obsolete"] = [
            {"name": "p", "path": "{{ local_server_values.APPDATA }}/plugins/Velho_*", "requires": str(requires),
             "restart_stack": "web"},
            {"name": "c", "path": "{{ local_server_values.APPDATA }}/plugins/configurations/*Velho*.xml",
             "requires": str(requires), "restart_stack": "web"},
            {"name": "ausente", "path": str(self.lab.tmp / "nao-existe"), "requires": str(requires)},
        ]
        self.lab.manifest.write_text(yaml.safe_dump(manifest))
        self.lab.publish("instance", "redemoinho.yaml", f"values:\n  APPDATA: {self.lab.tmp / 'appdata'}\n")
        self.ok()
        self.assertTrue((plugins / "Velho_1.2.3.4").exists(), "sem o substituto nada sai")
        requires.write_text("")
        self.ok("--check")
        self.assertTrue((plugins / "Velho_1.2.3.4").exists(), "--check nao apaga")
        docker_log = self.lab.tmp / "docker.log"
        docker_log.write_text("")
        self.ok()
        self.assertFalse((plugins / "Velho_1.2.3.4").exists())
        self.assertFalse((plugins / "configurations" / "Jellyfin.Plugin.Velho.xml").exists())
        self.assertTrue((plugins / "Fica_1.0").exists())
        self.assertIn(" restart", docker_log.read_text(), "o app reinicia para descarregar o plugin")
        docker_log.write_text("")
        self.ok()
        self.assertNotIn(" restart", docker_log.read_text())

    def test_nut_and_firewall_do_nothing_by_default(self):
        listing = self.lab.run("--list-tasks")
        self.assertEqual(listing.returncode, 0, listing.stdout + listing.stderr)
        self.assertNotIn("install.sh", listing.stdout)
        self.assertNotIn("nftables", listing.stdout)
        # Mesmo pedida a tag, sem `local_server_nut_enabled` nada roda (nem exige o cabo ou o ntfy).
        result = self.ok("--tags", "nut")
        nut = [ln for ln in result.stdout.splitlines() if "local_server_nut :" in ln]
        self.assertTrue(nut, "a tag nut inclui o role")
        self.assertEqual(changed(result), 0)
        self.assertFalse((self.lab.tmp / "docker.log").exists())


class Structure(unittest.TestCase):
    def load(self, role: str, *parts: str):
        return yaml.safe_load((ROLES / role).joinpath(*parts).read_text(encoding="utf-8"))

    def test_roles_default_off_with_required_vars(self):
        for role in ("local_server", "local_server_nut"):
            defaults = self.load(role, "defaults", "main.yml")
            self.assertIs(defaults[f"{role}_enabled"], False, role)
            self.assertIsInstance(defaults[f"{role}_required_vars"], list, role)
            self.assertTrue((ROLES / role / "tasks" / "required.yml").is_file(), role)
            main = self.load(role, "tasks", "main.yml")
            self.assertEqual(len(main), 1, f"{role}: bloco unico guardado")
            self.assertIn(f"{role}_enabled", main[0]["when"], role)

    def test_nut_opt_in_is_the_instance_and_hides_secrets(self):
        main = self.load("local_server_nut", "tasks", "main.yml")
        self.assertNotIn("never", main[0]["tags"])
        self.assertIn("local_server_nut_enabled", main[0]["when"])
        text = (ROLES / "local_server_nut" / "tasks" / "main.yml").read_text(encoding="utf-8")
        self.assertIn("no_log: true", text)
        self.assertNotIn("--ntfy-token ", text)

    def test_firewall_section_opt_in_is_the_instance_file(self):
        main = self.load("local_server", "tasks", "main.yml")
        firewall = [t for t in main[0]["block"] if t["name"] == "Firewall"][0]
        self.assertNotIn("never", firewall["tags"])
        text = (ROLES / "local_server" / "tasks" / "firewall.yml").read_text(encoding="utf-8")
        self.assertIn("local_server_firewall_src | length > 0", text)

    def test_playbook_does_not_never_tag_nut(self):
        plays = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))
        nut = [t for t in plays[1]["tasks"] if "NUT do nobreak" in t["name"]][0]
        self.assertNotIn("never", nut["tags"])

    def test_sudoers_validated_and_0440(self):
        tasks = self.load("local_server", "tasks", "sudoers.yml")
        copies = [t["ansible.builtin.copy"] for t in tasks if "ansible.builtin.copy" in t]
        self.assertTrue(copies, "sudoers instala por copy")
        for copy in copies:
            self.assertIn("visudo", copy["validate"])
            self.assertEqual(copy["mode"], "0440")

    def test_dropin_and_sudoers_templates_come_from_the_role(self):
        for template in ("docker-requires-media.conf.j2", "sudoers-nas.j2"):
            path = ROLES / "local_server" / "templates" / template
            self.assertTrue(path.is_file(), template)
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("/mnt/", text, f"{template}: valor da casa so na instancia")

    def test_media_mount_is_a_role_dropin_not_a_manifest_entry(self):
        text = (ROLES / "local_server" / "tasks" / "dropins.yml").read_text(encoding="utf-8")
        self.assertIn("local_server_media_mount", text)
        self.assertIn("docker-requires-media.conf.j2", text)

    def test_env_diff_is_hidden(self):
        tasks = self.load("local_server", "tasks", "stack.yml")
        seed = [t for t in tasks if t["name"].endswith("site.env com os valores da casa")][0]
        self.assertIs(seed["diff"], False)


if __name__ == "__main__":
    unittest.main()
