"""Testes do deploy do NAS: manifesto, check, apply e rollback, sem ssh/root."""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import textwrap
import unittest
from dataclasses import dataclass, replace
from pathlib import Path

import yaml

SCRIPTS_NAS = Path(__file__).resolve().parents[1]
HOSTS_NAS = Path(__file__).resolve().parents[3] / "files" / "nas"
sys.path.insert(0, str(SCRIPTS_NAS))

import deploy  # noqa: E402
from deploy_manifest import Manifest, ManifestError, load_manifest  # noqa: E402
from deploy_ops import Deploy  # noqa: E402
from fake_nas import FakeLocal, FakeNas  # noqa: E402

HEAD = {"core": "c" * 12, "media": "d" * 12}
REV = "r" * 12

MANIFEST = """
version: 1
ssh: nas
repos:
  - name: core
    local: core
    path: /srv/core
    remote: /bare/core.git
    branch: main
    owner: nas
    group: nas
  - name: media
    local: media
    path: /srv/media
    remote: /bare/media.git
    branch: main
    owner: nas
    group: nas
units:
  - name: demo.service
    repo: core
    source: units/demo.service
    dest: /etc/systemd/system/demo.service
    scope: system
    owner: root
    group: root
    mode: "0644"
    enable: true
    start: true
    restart: true
  - name: demo.timer
    repo: core
    source: units/demo.timer
    dest: /etc/systemd/system/demo.timer
    scope: system
    owner: root
    group: root
    mode: "0644"
    enable: true
    start: true
    restart: true
  - name: user.timer
    repo: core
    source: units/user.timer
    dest: /home/exemplo/.config/systemd/user/user.timer
    scope: user
    link: true
    enable: true
    start: true
    restart: true
  - name: media.service
    repo: media
    source: units/media.service
    dest: /etc/systemd/system/media.service
    scope: system
    owner: root
    group: root
    mode: "0644"
    enable: true
    start: true
    restart: true
dropins:
  - name: docker-drop
    repo: media
    source: units/drop.conf
    dest: /etc/systemd/system/docker.service.d/drop.conf
    scope: system
    owner: root
    group: root
    mode: "0644"
    restart: false
symlinks:
  - name: backup-mount
    repo: media
    source: bin/backup.sh
    dest: /usr/local/sbin/backup-mount
    scope: system
stacks:
  - name: app
    repo: core
    file: app/compose.yaml
    project: app
  - name: mediaapp
    repo: media
    file: app/compose.yaml
    project: mediaapp
"""

SOURCES = {
    "units/demo.service": b"[Service]\nExecStart=/bin/true\n",
    "units/demo.timer": b"[Timer]\nOnCalendar=daily\n",
    "units/user.timer": b"[Timer]\nOnCalendar=hourly\n",
    "units/media.service": b"[Service]\nExecStart=/bin/true\n",
    "units/drop.conf": b"[Unit]\nRequiresMountsFor=/srv/fixture-media\n",
    "bin/backup.sh": b"#!/bin/sh\ntrue\n",
    "app/compose.yaml": b"services:\n  app:\n    image: busybox\n",
}


@dataclass
class Env:
    root: Path
    manifest: Manifest
    fake: FakeNas
    local: FakeLocal

    def dev(self) -> Deploy:
        return Deploy(self.manifest, remote=self.fake, local=self.local)


def write_local(root: Path, repo: str) -> None:
    for name, data in SOURCES.items():
        path = root / repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def repo_files(env: Env, repo_name: str) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for spec in env.manifest.units + env.manifest.dropins:
        if spec.repo.name == repo_name:
            files[spec.target] = (spec.repo.local / spec.source).read_bytes()
    for link in env.manifest.symlinks:
        if link.repo.name == repo_name:
            files[link.target] = (link.repo.local / link.source).read_bytes()
    for stack in env.manifest.stacks:
        if stack.repo.name == repo_name:
            files[stack.target] = (stack.repo.local / stack.file).read_bytes()
    return files


def make_env(root: Path) -> Env:
    write_local(root, "core")
    write_local(root, "media")
    (root / "deploy.yaml").write_text(textwrap.dedent(MANIFEST), encoding="utf-8")
    manifest = load_manifest(root / "deploy.yaml", base=root)
    local = FakeLocal({str(repo.local): HEAD[repo.name] for repo in manifest.repos})
    for repo in manifest.repos:
        local.revs[str(repo.local)] = {HEAD[repo.name], REV}
        for spec in manifest.units + manifest.dropins + tuple(manifest.symlinks):
            if spec.repo.name == repo.name:
                local.blobs[(REV, spec.source)] = (repo.local / spec.source).read_bytes()
        for stack in manifest.stacks:
            if stack.repo.name == repo.name:
                local.blobs[(REV, stack.file)] = (repo.local / stack.file).read_bytes()
    fake = FakeNas()
    for repo in manifest.repos:
        if repo.remote and repo.remote.startswith("/"):
            fake.dirs.add(repo.remote)
        fake.clone_heads[repo.path] = HEAD[repo.name]
        fake.clone_revs[repo.path] = {HEAD[repo.name], REV}
        fake.clone_files[repo.path] = repo_files(Env(root, manifest, fake, local), repo.name)
        for stack in manifest.stacks:
            if stack.repo.name == repo.name:
                data = yaml.safe_load((stack.repo.local / stack.file).read_text())
                fake.stack_services[stack.project] = {
                    name: False for name in data["services"]
                }
    return Env(root, manifest, fake, local)


def seed_healthy(env: Env) -> None:
    fake = env.fake
    for repo in env.manifest.repos:
        fake.add_repo(
            repo.path,
            HEAD[repo.name],
            repo.remote,
            revs={HEAD[repo.name], REV},
            files=repo_files(env, repo.name),
        )
    for spec in env.manifest.units + env.manifest.dropins:
        if spec.link:
            fake.links[spec.dest] = spec.target
        else:
            fake.put_file(
                spec.dest,
                (spec.repo.local / spec.source).read_bytes(),
                spec.mode,
                spec.owner,
                spec.group,
            )
    for link in env.manifest.symlinks:
        fake.links[link.dest] = link.target
    for spec in env.manifest.units:
        fake.set_unit(
            spec.scope, spec.name, enabled=spec.enable, active=spec.enable and spec.start
        )
    for stack in env.manifest.stacks:
        data = yaml.safe_load((stack.repo.local / stack.file).read_text())
        fake.set_stack(stack.project, {name: True for name in data["services"]})


class ManifestTests(unittest.TestCase):
    def test_real_manifest_declares_nas_layers(self) -> None:
        manifest = load_manifest(HOSTS_NAS / "deploy.example.yaml", base=HOSTS_NAS.parents[2])
        self.assertEqual(manifest.ssh, "nas")
        self.assertEqual([repo.name for repo in manifest.repos], ["core", "media", "extras", "instance"])
        self.assertEqual(manifest.repo("core").path, "/srv/redemoinho")
        self.assertEqual(
            manifest.repo("core").remote,
            "git@github.com:org-exemplo/redemoinho.git",
        )
        self.assertEqual(
            manifest.repo("core").ssh_key, "/home/exemplo/.ssh/redemoinho_deploy"
        )
        self.assertEqual(
            manifest.repo("media").remote,
            "/CAMINHO/DO/DISCO-DE-MIDIA/Apps/git/redemoinho-media.git",
        )
        self.assertEqual(manifest.repo("instance").path, "/srv/redemoinho-instancia")
        self.assertEqual(manifest.repo("extras").path, "/srv/redemoinho-extras")
        self.assertEqual(manifest.repo("core").local, HOSTS_NAS.parents[2])

        for kind in ("service", "timer"):
            worker = next(
                unit for unit in manifest.units if unit.name == f"subtitle-fix-worker.{kind}"
            )
            self.assertEqual(worker.repo.name, "extras")
            self.assertEqual(
                worker.source, f"media/services/media/systemd/subtitle-fix-worker.{kind}"
            )

        gluetun = next(unit for unit in manifest.units if unit.name == "gluetun-watch.service")
        self.assertEqual(gluetun.repo.name, "media")
        self.assertEqual(
            gluetun.source, "services/media/systemd/gluetun-watch.service"
        )
        self.assertEqual(gluetun.dest, "/etc/systemd/system/gluetun-watch.service")

        # O drop-in que espera o disco de mídia é gerado pelo role `nas` a partir de
        # `nas_media_mount`; não é entrada de manifesto (o valor real é da instância).
        self.assertNotIn("docker-requires-media", [drop.name for drop in manifest.dropins])

        backup = next(link for link in manifest.symlinks if link.name == "backup-mount")
        self.assertEqual(backup.repo.name, "media")
        self.assertEqual(backup.dest, "/usr/local/sbin/backup-mount")

        media = next(stack for stack in manifest.stacks if stack.name == "media")
        self.assertEqual(media.repo.name, "media")
        self.assertEqual(media.project, "infra-desktop")
        # O `.env` do host (segredo) e o `site.env` gerado do `redemoinho.conf` entram pelo role; o
        # manifesto nao precisa mais declarar `env_file`.
        self.assertIsNone(media.env_file)

    def test_manifest_rejects_bad_values(self) -> None:
        base = textwrap.dedent(MANIFEST)
        cases = {
            "modo": base.replace('mode: "0644"', 'mode: "9999"', 1),
            "repo": base.replace("repo: media", "repo: inexistente", 1),
            "destino": base.replace(
                "/etc/systemd/system/demo.timer", "/etc/systemd/system/demo.service", 1
            ),
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "deploy.yaml"
            for name, text in cases.items():
                path.write_text(text, encoding="utf-8")
                with self.subTest(name=name):
                    with self.assertRaises(ManifestError):
                        load_manifest(path, base=Path(tmp))

    def test_manifest_requires_mode_for_copied_files(self) -> None:
        text = MANIFEST.replace('    mode: "0644"\n    enable: true', '    enable: true', 1)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "deploy.yaml"
            path.write_text(textwrap.dedent(text), encoding="utf-8")
            with self.assertRaises(ManifestError):
                load_manifest(path, base=Path(tmp))

    def test_manifest_accepts_git_url_with_deploy_key(self) -> None:
        text = MANIFEST.replace(
            "    remote: /bare/core.git\n",
            "    remote: git@github.com:org-exemplo/redemoinho.git\n"
            "    ssh_key: /home/exemplo/.ssh/redemoinho_deploy\n",
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "deploy.yaml"
            path.write_text(textwrap.dedent(text), encoding="utf-8")
            repo = load_manifest(path, base=Path(tmp)).repo("core")
        self.assertEqual(repo.remote, "git@github.com:org-exemplo/redemoinho.git")
        self.assertEqual(repo.ssh_key, "/home/exemplo/.ssh/redemoinho_deploy")

    def test_manifest_rejects_ssh_key_outside_git_url(self) -> None:
        cases = (
            MANIFEST.replace(
                "    remote: /bare/core.git\n",
                "    remote: /bare/core.git\n"
                "    ssh_key: /home/exemplo/.ssh/redemoinho_deploy\n",
            ),
            MANIFEST.replace(
                "    remote: /bare/core.git\n",
                "    remote: git@github.com:org-exemplo/redemoinho.git\n"
                "    ssh_key: redemoinho_deploy\n",
            ),
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "deploy.yaml"
            for text in cases:
                path.write_text(textwrap.dedent(text), encoding="utf-8")
                with self.assertRaises(ManifestError):
                    load_manifest(path, base=Path(tmp))

    def test_code_has_no_hardcoded_nas_path_or_eval(self) -> None:
        for name in (
            "deploy.py",
            "deploy_manifest.py",
            "deploy_ops.py",
            "deploy_report.py",
            "deploy_runners.py",
        ):
            text = (SCRIPTS_NAS / name).read_text(encoding="utf-8")
            with self.subTest(file=name):
                self.assertNotIn("/srv/", text)
                self.assertNotIn("/mnt/", text)
                self.assertNotIn("eval(", text)
                self.assertNotIn("shell=True", text)


class CheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.env = make_env(Path(self.tmp.name))
        seed_healthy(self.env)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_check_healthy_does_not_write(self) -> None:
        report = self.env.dev().check()
        self.assertTrue(report.ok(), report.items)
        self.assertEqual(self.env.fake.writes, [])
        self.assertGreater(report.counts()["ok"], 0)

    def test_check_detects_content_symlink_repo_and_container_drift(self) -> None:
        fake = self.env.fake
        fake.files["/etc/systemd/system/demo.service"] = b"mudou\n"
        del fake.links["/home/exemplo/.config/systemd/user/user.timer"]
        fake.repos["/srv/core"]["dirty"] = " M units/demo.service\n"
        fake.stack_services["app"]["app"] = False
        report = self.env.dev().check()
        self.assertFalse(report.ok())
        self.assertGreaterEqual(report.counts()["drift"], 4)
        self.assertEqual(fake.writes, [])

    def test_check_reports_missing_clone(self) -> None:
        del self.env.fake.repos["/srv/media"]
        report = self.env.dev().check()
        self.assertFalse(report.ok())
        labels = [item.label for item in report.items if item.status == "drift"]
        self.assertIn("/srv/media", labels)


class ApplyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.env = make_env(Path(self.tmp.name))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_apply_clones_installs_starts_and_then_is_idempotent(self) -> None:
        deployer = self.env.dev()
        first = deployer.apply()
        self.assertTrue(first.ok(), first.items)
        writes = self.env.fake.writes
        self.assertTrue(any(argv[:2] == ["git", "clone"] for argv in writes))
        self.assertTrue(any(argv[0] == "install" for argv in writes))
        self.assertTrue(any(argv[0] == "ln" for argv in writes))
        self.assertTrue(any(argv[0] == "systemctl" and "start" in argv for argv in writes))
        self.assertTrue(any(argv[0] == "docker" and "up" in argv for argv in writes))

        before = len(writes)
        second = deployer.apply()
        self.assertTrue(second.ok(), second.items)
        self.assertEqual(self.env.fake.writes[before:], [])

    def test_apply_touches_only_changed_unit(self) -> None:
        seed_healthy(self.env)
        self.env.fake.files["/etc/systemd/system/demo.service"] = b"velho\n"
        before = len(self.env.fake.writes)
        report = self.env.dev().apply()
        self.assertTrue(report.ok(), report.items)
        writes = self.env.fake.writes[before:]
        installs = [argv for argv in writes if argv[0] == "install"]
        restarts = [
            argv for argv in writes if argv[0] == "systemctl" and "restart" in argv
        ]
        self.assertEqual(len(installs), 1)
        self.assertIn("/etc/systemd/system/demo.service", installs[0])
        self.assertEqual([argv[-1] for argv in restarts], ["demo.service"])
        self.assertFalse(any(argv[0] == "docker" and "up" in argv for argv in writes))

    def test_apply_fixes_mode_only_without_rewriting_content(self) -> None:
        seed_healthy(self.env)
        dest = "/etc/systemd/system/demo.service"
        self.env.fake.attrs[dest] = ("0600", "root", "root")
        before = len(self.env.fake.writes)
        report = self.env.dev().apply()
        self.assertTrue(report.ok(), report.items)
        writes = self.env.fake.writes[before:]
        self.assertTrue(
            any(argv[0] == "chmod" and argv[1] == "0644" for argv in writes)
        )
        self.assertFalse(
            any(argv[0] == "install" and dest in argv for argv in writes)
        )

    def test_apply_aborts_when_clone_fails(self) -> None:
        del self.env.fake.clone_heads["/srv/media"]
        report = self.env.dev().apply()
        self.assertFalse(report.ok())
        installed = [
            argv for argv in self.env.fake.writes
            if argv[0] == "install" and "-d" not in argv
        ]
        self.assertEqual(installed, [])

    def test_apply_aborts_on_pending_remote_before_any_write(self) -> None:
        text = MANIFEST.replace("    remote: /bare/media.git\n", "")
        path = self.env.root / "deploy.yaml"
        path.write_text(textwrap.dedent(text), encoding="utf-8")
        manifest = load_manifest(path, base=self.env.root)
        deployer = Deploy(manifest, remote=self.env.fake, local=self.env.local)
        report = deployer.apply()
        self.assertFalse(report.ok())
        self.assertEqual(self.env.fake.writes, [])

    def _url_manifest(self, *, key: str = "/home/exemplo/.ssh/redemoinho_deploy"):
        core = replace(
            self.env.manifest.repo("core"),
            remote="git@github.com:org-exemplo/redemoinho.git",
            ssh_key=key,
        )
        repos = tuple(
            core if repo.name == "core" else repo for repo in self.env.manifest.repos
        )
        return replace(self.env.manifest, repos=repos)

    def test_apply_clones_url_remote_and_pins_deploy_key(self) -> None:
        key = "/home/exemplo/.ssh/redemoinho_deploy"
        self.env.fake.put_file(key, b"", "0600", "nas", "nas")
        self.env.fake.git_remotes.add(
            "git@github.com:org-exemplo/redemoinho.git"
        )
        report = Deploy(
            self._url_manifest(), remote=self.env.fake, local=self.env.local
        ).apply()
        self.assertTrue(report.ok(), report.items)
        repo = self.env.fake.repos["/srv/core"]
        self.assertEqual(
            repo["origin"], "git@github.com:org-exemplo/redemoinho.git"
        )
        self.assertEqual(
            repo["config"]["core.sshCommand"],
            f"ssh -i {key} -o IdentitiesOnly=yes",
        )

    def test_apply_aborts_before_write_when_deploy_key_is_missing(self) -> None:
        manifest = self._url_manifest()
        report = Deploy(manifest, remote=self.env.fake, local=self.env.local).apply()
        self.assertFalse(report.ok())
        self.assertEqual(self.env.fake.writes, [])

    def test_apply_url_remote_without_migration_aborts_before_any_write(self) -> None:
        seed_healthy(self.env)
        self.env.fake.put_file(
            "/home/exemplo/.ssh/redemoinho_deploy", b"", "0600", "nas", "nas"
        )
        report = Deploy(
            self._url_manifest(), remote=self.env.fake, local=self.env.local
        ).apply()
        self.assertFalse(report.ok())
        self.assertEqual(self.env.fake.repos["/srv/core"]["origin"], "/bare/core.git")
        self.assertFalse(
            any("set-url" in argv for argv in self.env.fake.writes)
        )
        self.assertTrue(
            any(
                "migrate-public-remote" in (item.detail or "")
                for item in report.items
            )
        )

    def test_apply_unreachable_url_without_clone_does_not_create_dir(self) -> None:
        self.env.fake.put_file(
            "/home/exemplo/.ssh/redemoinho_deploy", b"", "0600", "nas", "nas"
        )
        report = Deploy(
            self._url_manifest(), remote=self.env.fake, local=self.env.local
        ).apply()
        self.assertFalse(report.ok())
        self.assertEqual(self.env.fake.writes, [])


class RollbackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.env = make_env(Path(self.tmp.name))
        seed_healthy(self.env)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_rollback_checkout_and_reapply(self) -> None:
        report = self.env.dev().rollback(REV)
        self.assertTrue(report.ok(), report.items)
        checkouts = [
            argv for argv in self.env.fake.writes if argv[0] == "git" and "checkout" in argv
        ]
        self.assertEqual(len(checkouts), len(self.env.manifest.repos))
        self.assertEqual(self.env.fake.repos["/srv/core"]["head"], REV)

    def test_rollback_missing_rev_does_not_write(self) -> None:
        report = self.env.dev().rollback("nao-existe")
        self.assertFalse(report.ok())
        self.assertEqual(self.env.fake.writes, [])


class CliTests(unittest.TestCase):
    def test_two_modes_are_rejected_by_argparse(self) -> None:
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            deploy.main(["--check", "--apply"])

    def test_bad_manifest_returns_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "deploy.yaml"
            path.write_text("version: 99\n", encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(deploy.main(["--manifest", str(path)]), 2)


if __name__ == "__main__":
    unittest.main()
