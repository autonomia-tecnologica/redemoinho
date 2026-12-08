"""Testes do `redemoinho emulation` com binários falsos no PATH.

Nenhuma imagem é baixada e nenhum QEMU roda: `curl`, `qemu-img`, `xorriso` e
`qemu-system-x86_64` são scripts falsos que registram as chamadas e criam
arquivos vazios. O `tar` e o `python3` são os reais, porque o payload e o
user-data são justamente o que a suíte confere.
"""

from __future__ import annotations

import hashlib
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[5] / "tools" / "desktop" / "redemoinho-cli" / "emulation"
REPO = TOOL.parents[3]
BUILD = TOOL / "build.sh"
RUN = TOOL / "run.sh"
LIB = TOOL / "lib.py"
GUEST = TOOL / "guest"
IMAGE_BYTES = b"fake-qcow2-image\n"
IMAGE_SHA = hashlib.sha256(IMAGE_BYTES).hexdigest()

FAKE_CURL = """#!/usr/bin/env python3
import os
import pathlib
import sys

state = pathlib.Path(os.environ["FAKE_STATE"])
args = sys.argv[1:]
out = None
url = ""
i = 0
while i < len(args):
    if args[i] == "--output":
        i += 1
        out = args[i]
    elif not args[i].startswith("-"):
        url = args[i]
    i += 1
if not out:
    sys.stderr.write("fake curl: sem --output\\n")
    sys.exit(2)
with (state / "curl.log").open("a", encoding="utf-8") as handle:
    handle.write(url + "\\n")
if url.endswith(".SHA256"):
    digest = os.environ["FAKE_SHA"]
    pathlib.Path(out).write_text(
        f"{digest}  Arch-Linux-x86_64-cloudimg.qcow2\\n", encoding="utf-8"
    )
else:
    pathlib.Path(out).write_bytes(os.environ["FAKE_BYTES"].encode())
"""

FAKE_QEMU_IMG = """#!/usr/bin/env python3
import os
import pathlib
import sys

state = pathlib.Path(os.environ["FAKE_STATE"])
args = sys.argv[1:]
with (state / "qemu-img.log").open("a", encoding="utf-8") as handle:
    handle.write(" ".join(args) + "\\n")
if args[:1] == ["create"]:
    pathlib.Path(args[-2]).write_text("qcow2\\n", encoding="utf-8")
sys.exit(0)
"""

FAKE_XORRISO = """#!/usr/bin/env python3
import os
import pathlib
import sys

state = pathlib.Path(os.environ["FAKE_STATE"])
args = sys.argv[1:]
with (state / "xorriso.log").open("a", encoding="utf-8") as handle:
    handle.write(" ".join(args) + "\\n")
if "-output" in args:
    pathlib.Path(args[args.index("-output") + 1]).write_text("iso\\n", encoding="utf-8")
sys.exit(0)
"""

FAKE_QEMU = """#!/usr/bin/env python3
import os
import pathlib
import sys

state = pathlib.Path(os.environ["FAKE_STATE"])
with (state / "qemu.log").open("a", encoding="utf-8") as handle:
    handle.write(" ".join(sys.argv[1:]) + "\\n")
sys.exit(0)
"""


class DesktopVmTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="desktop-vm-test-")
        self.root = Path(self.tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.xdg = self.root / "xdg"
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.state = self.root / "state"
        self.state.mkdir()
        self.out = self.root / "out"
        self._write_tool("curl", FAKE_CURL)
        self._write_tool("qemu-img", FAKE_QEMU_IMG)
        self._write_tool("xorriso", FAKE_XORRISO)
        self._write_tool("qemu-system-x86_64", FAKE_QEMU)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    # ---------------------------------------------------------------- apoio

    def _write_tool(self, name: str, content: str) -> None:
        path = self.bin / name
        path.write_text(content, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    def _env(self, **extra: str) -> dict[str, str]:
        env = os.environ.copy()
        env.update(
            HOME=str(self.home),
            XDG_DATA_HOME=str(self.xdg),
            TMPDIR=str(self.root),
            FAKE_STATE=str(self.state),
            FAKE_SHA=IMAGE_SHA,
            FAKE_BYTES=IMAGE_BYTES.decode(),
            QEMU=str(self.bin / "qemu-system-x86_64"),
            PATH=str(self.bin) + os.pathsep + env.get("PATH", "/usr/bin:/bin"),
        )
        env.update(extra)
        return env

    def _run(
        self,
        script: Path,
        *args: str,
        env: dict[str, str] | None = None,
        cwd: Path | None = None,
    ) -> subprocess.CompletedProcess[str]:
        command = [sys.executable, str(script), *args] if script.suffix == ".py" else [
            "bash", str(script), *args
        ]
        return subprocess.run(
            command,
            env=env or self._env(),
            cwd=str(cwd or REPO),
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )

    def _build(self, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
        return self._run(BUILD, *args, env=self._env(**env))

    def _log(self, name: str) -> list[str]:
        path = self.state / name
        if not path.exists():
            return []
        return path.read_text(encoding="utf-8").splitlines()

    @property
    def artifact(self) -> Path:
        return self.out / "redemoinho-desktop-vm"

    def _successful_build(self) -> subprocess.CompletedProcess[str]:
        result = self._build("--out", str(self.out))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def _payload_names(self) -> list[str]:
        result = subprocess.run(
            ["tar", "-tzf", str(self.artifact / "seed" / "payload.tar.gz")],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()

    # ---------------------------------------------------------- build/plano

    def test_dry_run_prints_plan_and_writes_nothing(self):
        result = self._build("--dry-run", "--out", str(self.out))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("nada foi escrito", result.stdout)
        self.assertIn(str(self.out / "redemoinho-desktop-vm"), result.stdout)
        self.assertIn("Arch-Linux-x86_64-cloudimg.qcow2", result.stdout)
        self.assertFalse(self.out.exists())
        for name in ("curl.log", "qemu-img.log", "xorriso.log", "qemu.log"):
            self.assertEqual(self._log(name), [], name)

    def test_default_out_uses_xdg_data_home(self):
        result = self._build("--dry-run")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(str(self.xdg / "redemoinho-desktop-vm"), result.stdout)

    def test_default_out_falls_back_to_home_apps(self):
        env = self._env()
        env.pop("XDG_DATA_HOME")
        result = self._run(BUILD, "--dry-run", env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(str(self.home / "Apps" / "redemoinho-desktop-vm"), result.stdout)

    def test_refuses_output_inside_repo(self):
        result = self._build("--dry-run", "--out", str(REPO), "--name", "vm-tmp")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("dentro do repo", result.stderr)

    def test_accepts_image_and_checksum_overrides(self):
        result = self._build(
            "--dry-run",
            "--image-url", "http://example.invalid/base.qcow2",
            "--checksum-url", "http://example.invalid/base.qcow2.SHA256",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("http://example.invalid/base.qcow2", result.stdout)
        self.assertIn("http://example.invalid/base.qcow2.SHA256", result.stdout)

    def test_build_creates_self_contained_artifact(self):
        self._successful_build()
        for name in ("base.qcow2", "disk.qcow2", "seed.iso", "run.sh", "README.md"):
            self.assertTrue((self.artifact / name).is_file(), name)
        self.assertTrue((self.artifact / ".desktop-vm-artifact").is_file())
        for name in ("user-data", "meta-data", "payload.tar.gz"):
            self.assertTrue((self.artifact / "seed" / name).is_file(), name)
        self.assertEqual((self.artifact / "base.qcow2").read_bytes(), IMAGE_BYTES)
        self.assertEqual(len(self._log("curl.log")), 2, self._log("curl.log"))
        self.assertTrue(self._log("qemu-img.log"))
        self.assertTrue(self._log("xorriso.log"))

    def test_user_data_lists_every_package(self):
        self._successful_build()
        text = (self.artifact / "seed" / "user-data").read_text(encoding="utf-8")
        packages = [
            line.strip()
            for line in (REPO / "dotfiles" / "pkg" / "arch-base.txt").read_text(
                encoding="utf-8"
            ).splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        self.assertIn("lock_passwd: true", text)
        self.assertIn("packages:", text)
        for package in packages:
            self.assertIn(f"  - {package}\n", text)
        start = text.index("packages:\n") + len("packages:\n")
        end = text.index("\n\n", start)
        listed = [
            line[4:]
            for line in text[start:end].splitlines()
            if line.startswith("  - ")
        ]
        self.assertEqual(listed, packages)
        self.assertNotIn("password", text.lower())
        self.assertIsNone(re.search(r"\$[0-9y]\$", text))
        # O payload precisa ser extraído antes de chamar o provision que mora nele.
        self.assertLess(
            text.index("tar -xzf /mnt/seed/payload.tar.gz"),
            text.index("bash /home/redemoinho/.desktop-vm/provision.sh"),
        )

    def test_payload_has_desktop_and_no_secret(self):
        self._successful_build()
        names = self._payload_names()
        self.assertIn("./Repos/redemoinho/brand/tokens.json", names)
        self.assertIn("./Repos/redemoinho/apps/brand-generator/theme/make_theme.py", names)
        self.assertIn(
            "./Repos/redemoinho/dotfiles/home/.config/sway/redemoinho-sway.conf", names
        )
        self.assertIn("./.desktop-vm/provision.sh", names)
        self.assertIn("./.desktop-vm/provision-user.sh", names)
        self.assertFalse([name for name in names if "secrets" in name])
        self.assertFalse([name for name in names if ".sops" in name])
        self.assertFalse([name for name in names if "pkglist" in name])
        self.assertFalse([name for name in names if "__pycache__" in name])
        self.assertFalse([name for name in names if "/brand/dist/" in name])

    def test_checksum_mismatch_aborts_and_leaves_no_artifact(self):
        result = self._build("--out", str(self.out), FAKE_SHA="0" * 64)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("checksum", result.stderr.lower())
        self.assertFalse(self.artifact.exists())
        self.assertEqual(list(self.out.iterdir()), [])

    def test_existing_artifact_needs_force(self):
        self._successful_build()
        marker = self.artifact / "marcador"
        marker.write_text("antigo\n", encoding="utf-8")
        result = self._build("--out", str(self.out))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("já existe", result.stderr)
        self.assertIn("--force", result.stderr)
        self.assertTrue(marker.exists())

        result = self._build("--out", str(self.out), "--force")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(self.artifact.is_dir())
        self.assertFalse(marker.exists())

    def test_force_does_not_delete_foreign_directory(self):
        self.out.mkdir()
        target = self.artifact
        target.mkdir()
        valuable = target / "importante.txt"
        valuable.write_text("não apagar\n", encoding="utf-8")
        result = self._build("--out", str(self.out), "--force")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("não foi criado por esta ferramenta", result.stderr)
        self.assertTrue(valuable.exists())

    def test_local_checksum_file(self):
        manifest = self.root / "base.SHA256"
        manifest.write_text(f"{IMAGE_SHA}  base.qcow2\n", encoding="utf-8")
        result = self._build(
            "--out", str(self.out), "--checksum-file", str(manifest)
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(self._log("curl.log")), 1, self._log("curl.log"))

    # ------------------------------------------------------------- run.sh

    def test_run_dry_run_does_not_start_qemu(self):
        self._successful_build()
        artifact = self.artifact
        result = self._run(RUN, "--artifact", str(artifact), "--dry-run")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("qemu-system-x86_64", result.stdout)
        self.assertIn("disk.qcow2", result.stdout)
        self.assertIn("seed.iso", result.stdout)
        self.assertIn("vnc=127.0.0.1:1", result.stdout)
        self.assertEqual(self._log("qemu.log"), [])

    def test_run_headless_uses_fake_qemu(self):
        self._successful_build()
        result = self._run(
            RUN, "--artifact", str(self.artifact), "--display", "none",
            "--accel", "tcg", "--memory", "2048", "--cpus", "1",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = self._log("qemu.log")
        self.assertEqual(len(calls), 1, calls)
        self.assertIn("-display none", calls[0])
        self.assertIn("-accel tcg", calls[0])
        self.assertIn("-m 2048", calls[0])
        self.assertIn("-smp 1", calls[0])

    def test_run_refuses_incomplete_artifact(self):
        self.out.mkdir()
        result = self._run(RUN, "--artifact", str(self.out), "--dry-run")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("disk.qcow2", result.stderr)

    # -------------------------------------------------- scripts e lib.py

    def test_shell_scripts_parse(self):
        scripts = [BUILD, RUN, GUEST / "provision.sh", GUEST / "provision-user.sh"]
        for script in scripts:
            result = subprocess.run(
                ["bash", "-n", str(script)], capture_output=True, text=True, check=False
            )
            self.assertEqual(result.returncode, 0, f"{script}: {result.stderr}")

    def test_no_secret_or_host_path_in_sources(self):
        sources = [
            BUILD,
            RUN,
            LIB,
            GUEST / "provision.sh",
            GUEST / "provision-user.sh",
            GUEST / "user-data.yaml",
        ]
        for source in sources:
            text = source.read_text(encoding="utf-8")
            with self.subTest(source=source.name):
                self.assertNotIn("secrets.enc", text)
                self.assertNotIn(str(Path.home()), text)
                self.assertNotIn(str(REPO), text)

    def test_guest_glue_keeps_home_and_links(self):
        provision = (GUEST / "provision-user.sh").read_text(encoding="utf-8")
        self.assertIn('link-configs.sh" --force', provision)
        self.assertIn("make_wallpaper.py", provision)
        user_data = (GUEST / "user-data.yaml").read_text(encoding="utf-8")
        self.assertIn("env HOME=/home/redemoinho", user_data)

    def test_lib_verify_accepts_both_manifest_formats(self):
        image = self.root / "base.qcow2"
        image.write_bytes(IMAGE_BYTES)
        formats = (
            f"{IMAGE_SHA}  base.qcow2\n",
            f"SHA256 (base.qcow2) = {IMAGE_SHA}\n",
        )
        for index, content in enumerate(formats):
            manifest = self.root / f"manifest-{index}.txt"
            manifest.write_text(content, encoding="utf-8")
            result = self._run(
                LIB, "verify", "--file", str(image), "--manifest", str(manifest)
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        wrong = self.root / "manifest-wrong.txt"
        wrong.write_text("0" * 64 + "  base.qcow2\n", encoding="utf-8")
        result = self._run(LIB, "verify", "--file", str(image), "--manifest", str(wrong))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("não confere", result.stderr)

    def test_help_exits_zero(self):
        for script in (BUILD, RUN):
            result = self._run(script, "--help")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Uso:", result.stdout)


if __name__ == "__main__":
    unittest.main()
