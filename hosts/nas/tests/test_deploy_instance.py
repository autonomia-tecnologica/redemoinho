"""Manifesto real na instância e fontes privadas do deploy do NAS, com fixture fictícia (sem instance/)."""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

HOSTS_NAS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOSTS_NAS))

import deploy  # noqa: E402
from deploy_manifest import load_manifest  # noqa: E402


class InstanceSourceTests(unittest.TestCase):
    def test_real_manifest_lives_in_instance(self) -> None:
        self.assertEqual(
            deploy.REAL_MANIFEST.relative_to(deploy.REPO).as_posix(),
            "instance/hosts/nas/deploy.yaml",
        )

    def test_missing_real_manifest_stops_with_clear_message(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            original = deploy.REAL_MANIFEST
            deploy.REAL_MANIFEST = Path(tmp) / "ausente" / "deploy.yaml"
            try:
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    code = deploy.main(["--check"])
            finally:
                deploy.REAL_MANIFEST = original
        self.assertEqual(code, 2)
        self.assertIn("falta o manifesto real", err.getvalue())
        self.assertIn("deploy.example.yaml", err.getvalue())

    def test_instance_sources_must_exist_in_checkout(self) -> None:
        text = textwrap.dedent(
            """
            version: 1
            repos:
              - name: instance
                local: instance
                path: /srv/instancia
                remote: /bare/instancia.git
                branch: main
                owner: nas
                group: nas
            dropins:
              - name: docker-fixture
                repo: instance
                source: services/media/systemd/docker-fixture.conf
                dest: /etc/systemd/system/docker.service.d/fixture.conf
                scope: system
                owner: root
                group: root
                mode: "0644"
                restart: false
            """
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "deploy.yaml"
            path.write_text(text, encoding="utf-8")
            manifest = load_manifest(path, base=root)
            self.assertEqual(
                deploy.missing_instance_sources(manifest),
                [str(root / "instance" / "services/media/systemd/docker-fixture.conf")],
            )
            source = root / "instance" / "services" / "media" / "systemd"
            source.mkdir(parents=True)
            (source / "docker-fixture.conf").write_text("[Unit]\n", encoding="utf-8")
            self.assertEqual(deploy.missing_instance_sources(manifest), [])


if __name__ == "__main__":
    unittest.main()
