"""Desktop and phone of `redemoinho lab` (slice 5): checkout, Sway headless, Waydroid and the APK; no VM.

The scripts that go to the VM are checked as text (stdin, never argv with values; the Android shell
with stdin closed so it does not eat the rest of the script) and the inventory of the desktop is
checked for the real roles of Sway, dotfiles and theme.
"""
import subprocess
import unittest
from unittest import mock

import lab_android
import lab_desktop
import lab_fakes
import lab_instance
import lab_test_desktop
from test_lab_instance import InstanceBase

REDEMOINHO_LAB = lab_fakes.REPO / "tools" / "desktop" / "redemoinho-cli" / "lab" / "redemoinho-lab"


class DesktopInventory(InstanceBase):
    def test_desktop_runs_the_real_sway_dotfiles_and_theme_roles(self):
        inv = self.paths.instance / lab_instance.DESKTOP_INVENTORY / "host_vars" / "desktop"
        features = self.load(inv / "features.yml")["redemoinho_features"]
        self.assertEqual(features, ["bootstrap", "trusted_device_packages", "trusted_device_dotfiles",
                                    "trusted_device_theme"])
        for role in features:
            self.assertTrue((lab_fakes.REPO / "ansible" / "roles" / role).is_dir(), role)
        desktop = self.load(inv / "vars.yml")
        self.assertEqual(desktop["trusted_device_packages_base_files"],
                         [str(lab_fakes.REPO / "dotfiles" / "pkg" / "arch-base.txt")])
        self.assertEqual(desktop["trusted_device_checkout"], "/home/admin/Repos/redemoinho")
        self.assertTrue(desktop["trusted_device_theme_command"].startswith(desktop["trusted_device_checkout"]))
        self.assertIs(desktop["trusted_device_theme_reload"], False)
        extra = (self.paths.instance / lab_instance.DESKTOP_PKGLIST).read_text(encoding="utf-8")
        self.assertIn("waydroid\n", extra)

    def test_base_packages_read_the_public_list(self):
        names = lab_test_desktop.base_packages()
        self.assertIn("sway", names)
        self.assertIn("grim", names)
        self.assertEqual(len(names), len(set(names)))


class Checkout(InstanceBase):
    def test_excludes_come_from_the_nas_artifact(self):
        excludes = lab_desktop.artifact_excludes()
        for name in (".git", "instance", "backlog", "dist", "__pycache__"):
            self.assertIn(name, excludes)
        argv = lab_desktop.tar_argv(self.tmp / "x.tar")
        self.assertIn("--exclude=instance", argv)
        self.assertEqual(argv[-3:], ["-C", str(lab_fakes.REPO), "."])

    def test_publish_skips_when_the_stamp_matches(self):
        calls = []

        def fake_ssh(topology, paths, script, data=None, timeout=600):
            calls.append((script, data))
            digest = lab_desktop._sha256(self.paths.tmp / "desktop-checkout.tar")
            return subprocess.CompletedProcess([], 0, f"{digest}\nworktree\n".encode(), b"")

        with mock.patch.object(lab_desktop, "_ssh", side_effect=fake_ssh), \
                mock.patch.object(lab_desktop, "tar_argv",
                                  side_effect=lambda out: ["sh", "-c", f"echo x > {out}"]):
            self.assertEqual(lab_desktop.publish_checkout(self.topology, self.paths), [])
        self.assertEqual(len(calls), 1)
        self.assertIn(".redemoinho-artifact", calls[0][0])
        self.assertFalse((self.paths.tmp / "desktop-checkout.tar").exists())

    def test_publish_sends_the_tar_by_stdin(self):
        calls = []

        def fake_ssh(topology, paths, script, data=None, timeout=600):
            calls.append((script, data))
            return subprocess.CompletedProcess([], 0, b"", b"")

        with mock.patch.object(lab_desktop, "_ssh", side_effect=fake_ssh), \
                mock.patch.object(lab_desktop, "tar_argv",
                                  side_effect=lambda out: ["sh", "-c", f"echo x > {out}"]):
            changes = lab_desktop.publish_checkout(self.topology, self.paths)
        self.assertEqual(len(changes), 1)
        script, data = calls[1]
        self.assertEqual(data, b"x\n")
        self.assertIn("tar -x", script)
        self.assertIn("! -name dist", script)  # the theme output survives a republish
        self.assertIn("/home/admin/Repos/redemoinho", script)


class Session(unittest.TestCase):
    def test_sway_is_headless_without_gpu(self):
        script = lab_desktop.session_script()
        for word in ("WLR_BACKENDS=headless", "WLR_RENDERER=pixman", "enable-linger",
                     "systemd-run --user --unit=lab-sway"):
            self.assertIn(word, script)
        # a config change restarts Sway (a reload would skip the `exec` lines: bar, wallpaper)
        self.assertIn("systemctl --user stop lab-sway", script)

    def test_screenshot_scripts(self):
        self.assertIn("grim -o HEADLESS-1 -", lab_desktop.screenshot_script("desktop"))
        self.assertIn("screencap -p", lab_desktop.screenshot_script("celular"))

    def test_png_size(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.png"
            path.write_bytes(lab_desktop.PNG_MAGIC + b"\0\0\0\rIHDR" + (1920).to_bytes(4, "big")
                             + (1080).to_bytes(4, "big") + b"\0" * 8)
            self.assertEqual(lab_desktop.png_size(path), (1920, 1080))
            path.write_bytes(b"not a png")
            self.assertEqual(lab_desktop.png_size(path), (0, 0))


class Phone(InstanceBase):
    def test_setup_puts_the_lab_ca_in_the_android_overlay(self):
        script = lab_android.setup_script(self.topology, self.paths)
        name = lab_android.ca_hash(self.paths) + ".0"
        self.assertIn(f"{lab_android.OVERLAY_CACERTS}/{name}", script)
        self.assertIn("BEGIN CERTIFICATE", script)
        self.assertNotIn("PRIVATE KEY", script)
        self.assertIn("grep -qw binder /proc/filesystems", script)
        self.assertIn("waydroid init -s VANILLA", script)
        self.assertIn("getprop sys.boot_completed 2>/dev/null </dev/null", script)
        # headless, the container must not freeze (it hangs every `waydroid shell`)
        self.assertIn("persist.waydroid.suspend false", script)
        self.assertIn("svc power stayon true", script)

    def test_android_shell_closes_stdin(self):
        self.assertTrue(lab_android.shell("pm path x").endswith("</dev/null"))

    def test_apk_config_has_no_ca_and_signs_in_the_lab(self):
        config = lab_android.build_config(self.topology, self.paths)
        self.assertEqual(config["api_url"], "https://api.lab.test")
        self.assertNotIn("ca", config)
        self.assertTrue(config["keystore_dir"].startswith(str(self.paths.root)))
        self.assertTrue(config["output"].startswith(str(self.paths.root)))
        self.assertNotIn(".config", config["keystore_dir"])

    def test_build_is_skipped_when_sources_did_not_change(self):
        config = lab_android.build_config(self.topology, self.paths)
        folder = lab_android.apk_dir(self.paths)
        folder.mkdir(parents=True, exist_ok=True)
        lab_android.apk_path(self.paths).write_bytes(b"apk")
        (folder / "redemoinho-lab.sha256").write_text(lab_android.sources_digest(config) + "\n")
        with mock.patch.object(lab_android.subprocess, "run") as run:
            self.assertEqual(lab_android.build_apk(self.topology, self.paths), [])
        run.assert_not_called()


class Cli(unittest.TestCase):
    def test_parser_knows_the_slice_5_commands(self):
        import importlib.machinery
        import importlib.util

        loader = importlib.machinery.SourceFileLoader("redemoinho_lab_cli", str(REDEMOINHO_LAB))
        spec = importlib.util.spec_from_loader("redemoinho_lab_cli", loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
        args = module.parser().parse_args(["test", "celular"])
        self.assertEqual(args.scenario, "celular")
        args = module.parser().parse_args(["screenshot", "desktop"])
        self.assertEqual(args.target, "desktop")


if __name__ == "__main__":
    unittest.main()
