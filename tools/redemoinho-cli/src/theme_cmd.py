"""`redemoinho theme`: generate the Redemoinho/Luna theme from `brand/tokens.json` and adopt it.

Single source: `brand/tokens.json`. The command runs `brand/theme/make_theme.py` (writing `brand/dist/`), copies
the generated files into `~/.config` (keeping a backup of any regular file it replaces), merges the Herdr,
VLC and KDE fragments and reloads Sway, Waybar, Dunst and Herdr. Firefox is opt-in (`--firefox`): it only
installs a `user.js` with the native theme and wallpaper preferences. The OpenCode and Claude Code themes
are drop-in files; `cli.json` and `settings.json` stay with the person.

Environment: REDEMOINHO_ROOT (default: the checkout this CLI runs from), HERDR_CONFIG_PATH.
"""
import configparser
import re
import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

from i18n import t

PROGRAM = "redemoinho theme"
CLI_ROOT = Path(__file__).resolve().parent.parent


def home():
    return Path(os.environ.get("HOME") or Path.home())


def xdg_config():
    return Path(os.environ.get("XDG_CONFIG_HOME") or home() / ".config")


def default_root():
    return Path(os.environ.get("REDEMOINHO_ROOT") or CLI_ROOT.parent.parent)


class Theme:
    def __init__(self, root, dry_run=False, reload=True, firefox=False):
        self.root = Path(root)
        self.brand = self.root / "brand"
        self.dist = self.brand / "dist"
        self.dry_run = dry_run
        self.reload = reload
        self.firefox = firefox

    # --- helpers ----------------------------------------------------------------------------
    def say(self, key, **kw):
        print(t(key, **kw))

    def warn(self, key, **kw):
        print(t(key, **kw), file=sys.stderr)

    def run(self, *argv):
        if self.dry_run:
            self.say("theme.run", command=" ".join(shlex.quote(a) for a in argv))
            return 0
        return subprocess.run(list(argv), stdout=subprocess.DEVNULL).returncode

    def install_file(self, src, dst):
        """Copy `src` to `dst`; a regular file that differs is backed up first. False when `src` is missing."""
        src, dst = Path(src), Path(dst)
        if not src.is_file():
            self.warn("theme.missing", path=str(src))
            if self.dry_run:
                self.say("theme.copy_deferred", src=str(src), dst=str(dst))
                return True
            return False
        if self.dry_run:
            self.say("theme.copy", src=str(src), dst=str(dst))
            return True
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists() and not dst.is_symlink() and dst.read_bytes() != src.read_bytes():
            backup = dst.with_name(f"{dst.name}.bak.{time.strftime('%Y%m%d_%H%M%S')}")
            shutil.copy2(dst, backup)
            self.say("theme.backup", path=str(backup))
        shutil.copyfile(src, dst)
        return True

    def merge(self, script, fragment, target, label):
        """Run one of the brand merge scripts (`herdr/install_herdr.py`, `desktop/install_vlc.py`)."""
        argv = [sys.executable, str(self.brand / script), "--fragment", str(fragment),
                "--target", str(target)]
        if self.dry_run:
            argv.append("--dry-run")
        if label:
            self.say(label, fragment=str(fragment), target=str(target))
        subprocess.run(argv, check=False)

    # --- steps ------------------------------------------------------------------------------
    def generate(self):
        self.say("theme.generating", dist=str(self.dist))
        make_theme = [sys.executable, str(self.brand / "theme" / "make_theme.py")]
        if self.dry_run:
            self.run(*make_theme)
        else:
            subprocess.run(make_theme, stdout=subprocess.DEVNULL, check=True)
        if shutil.which("rsvg-convert"):
            make_icons = [sys.executable, str(self.brand / "apps" / "make_icons.py")]
            if self.dry_run:
                self.run(*make_icons)
            else:
                subprocess.run(make_icons, stdout=subprocess.DEVNULL, check=True)
        else:
            self.warn("theme.no_rsvg")

    def adopt(self):
        cfg, dist = home() / ".config", self.dist
        self.say("theme.adopting")
        pairs = (
            (dist / "sway/redemoinho-colors.conf", cfg / "sway/redemoinho-colors.conf"),
            (dist / "waybar/style.css", cfg / "waybar/style.css"),
            (dist / "waybar/redemoinho.png", cfg / "waybar/redemoinho.png"),
            (dist / "rofi/redemoinho.rasi", cfg / "rofi/redemoinho.rasi"),
            # nwg-menu 0.1.9 reads its CSS from ~/.config/nwg-panel, not ~/.config/nwg-menu.
            (dist / "nwg-menu/menu-start.css", cfg / "nwg-panel/menu-start.css"),
            (dist / "ghostty/redemoinho", cfg / "ghostty/themes/redemoinho"),
            (dist / "gtk-3.0/gtk.css", cfg / "gtk-3.0/gtk.css"),
            (dist / "gtk-3.0/settings.ini", cfg / "gtk-3.0/settings.ini"),
            (dist / "gtk-4.0/gtk.css", cfg / "gtk-4.0/gtk.css"),
            (dist / "gtk-4.0/settings.ini", cfg / "gtk-4.0/settings.ini"),
            # Qt without Plasma: the full QPalette goes to qt6ct (QT_QPA_PLATFORMTHEME=qt6ct).
            (dist / "qt6ct/redemoinho.conf", cfg / "qt6ct/colors/redemoinho.conf"),
            (dist / "qt6ct/qt6ct.conf", cfg / "qt6ct/qt6ct.conf"),
            (dist / "yazi/theme.toml", cfg / "yazi/theme.toml"),
            (dist / "dunst/dunstrc", cfg / "dunst/dunstrc"),
        )
        for src, dst in pairs:
            self.install_file(src, dst)
        self.restart_portal()
        # OpenCode and Claude Code: drop-in themes; the file name is the theme slug.
        self.install_file(dist / "opencode/redemoinho.json", cfg / "opencode/themes/redemoinho.json")
        self.install_file(dist / "claude/redemoinho.json", home() / ".claude/themes/redemoinho.json")
        self.herdr()
        self.kde()
        self.vlc()

    def restart_portal(self):
        # The GTK3 portal reads gtk.css at start and never reloads it.
        if self.dry_run:
            self.say("theme.portal_dry")
            return
        if not shutil.which("systemctl"):
            return
        active = subprocess.run(["systemctl", "--user", "is-active", "--quiet",
                                 "xdg-desktop-portal-gtk"], capture_output=True).returncode == 0
        if not active:
            return
        done = subprocess.run(["systemctl", "--user", "restart", "xdg-desktop-portal-gtk"],
                              capture_output=True).returncode == 0
        self.say("theme.portal_ok") if done else self.warn("theme.portal_fail")

    def herdr(self):
        fragment = self.dist / "herdr/redemoinho.toml"
        if not fragment.is_file():
            self.warn("theme.no_herdr_fragment", path=str(fragment))
            return
        target = os.environ.get("HERDR_CONFIG_PATH") or home() / ".config/herdr/config.toml"
        self.merge("herdr/install_herdr.py", fragment, target, None)

    def kde(self):
        self.install_file(self.dist / "kde/Redemoinho.colors",
                          home() / ".local/share/color-schemes/Redemoinho.colors")
        if self.dry_run:
            self.say("theme.kde_dry")
            return
        tool = shutil.which("kwriteconfig6") or shutil.which("kwriteconfig5")
        if not tool:
            self.say("theme.kde_manual")
            return
        ok = all(subprocess.run([tool, "--file", "kdeglobals", "--group", group, "--key", "ColorScheme",
                                 "Redemoinho"]).returncode == 0 for group in ("General", "UiSettings"))
        self.say("theme.kde_ok") if ok else self.warn("theme.kde_fail")

    def vlc(self):
        fragment = self.dist / "vlc/redemoinho.conf"
        if not fragment.is_file():
            self.warn("theme.no_vlc_fragment", path=str(fragment))
            return
        self.merge("desktop/install_vlc.py", fragment, xdg_config() / "vlc/vlcrc", "theme.vlc_merge")

    def firefox_profile(self):
        """Path of the default Firefox profile, or None (modern XDG location first, then ~/.mozilla)."""
        for candidate in (xdg_config() / "mozilla/firefox/profiles.ini",
                          home() / ".mozilla/firefox/profiles.ini"):
            if not candidate.is_file():
                continue
            ini = configparser.RawConfigParser()
            ini.read(candidate)
            name = None
            for section in ini.sections():
                if section.lower().startswith("install"):
                    name = ini.get(section, "Default", fallback=None)
                    if name:
                        break
            if not name:
                for section in ini.sections():
                    if (section.lower().startswith("profile")
                            and ini.get(section, "Default", fallback="").strip() == "1"):
                        name = ini.get(section, "Path", fallback=None)
                        break
            if not name:
                for section in ini.sections():
                    if section.lower().startswith("profile"):
                        name = ini.get(section, "Path", fallback=None)
                        if name:
                            break
            if name:
                path = Path(name)
                return path if path.is_absolute() else candidate.parent / path
        return None

    def adopt_firefox(self):
        profile = self.firefox_profile()
        if profile is None:
            self.warn("theme.no_firefox_profile")
            return
        # Theme and wallpaper are native now: an old generated userChrome/userContent is retired with a backup.
        for stale in (profile / "chrome/userChrome.css", profile / "chrome/userContent.css"):
            # The marker moved with the generator (`brand/make_theme.py` before the brand/ reorganisation).
            if stale.is_file() and any(
                marker in stale.read_text(encoding="utf-8", errors="replace")
                for marker in ("brand/theme/make_theme.py", "brand/make_theme.py")
            ):
                if self.dry_run:
                    self.say("theme.retire", path=str(stale))
                else:
                    backup = stale.with_name(f"{stale.name}.bak.{time.strftime('%Y%m%d_%H%M%S')}")
                    stale.rename(backup)
                    self.say("theme.backup", path=str(backup))
        self.install_file(self.dist / "firefox/user.js", profile / "user.js")
        # New-tab wallpaper: the desktop image, stored under the name user.js points to.
        match = re.search(r'customWallpaper\.uuid", "([^"]+)"', (self.dist / "firefox/user.js").read_text(encoding="utf-8")) \
            if (self.dist / "firefox/user.js").is_file() else None
        if match:
            self.install_file(self.dist / "wallpapers/redemoinho-3840x2160.png",
                              profile / "wallpaper/library" / match.group(1))
        self.say("theme.firefox_ok", path=str(profile / "user.js"))

    def reload_desktop(self):
        if self.dry_run:
            if self.reload:
                self.say("theme.dunst_dry")
            self.say("theme.herdr_dry") if shutil.which("herdr") else None
            return
        if self.reload:
            if shutil.which("swaymsg") and os.environ.get("SWAYSOCK"):
                if subprocess.run(["swaymsg", "reload"], capture_output=True).returncode == 0:
                    self.say("theme.sway_reloaded")
            if subprocess.run(["pgrep", "-x", "waybar"], capture_output=True).returncode == 0:
                if subprocess.run(["pkill", "-USR2", "-x", "waybar"], capture_output=True).returncode == 0:
                    self.say("theme.waybar_reloaded")
            if (shutil.which("dunstctl")
                    and subprocess.run(["pgrep", "-x", "dunst"], capture_output=True).returncode == 0
                    and subprocess.run(["dunstctl", "reload"], capture_output=True).returncode == 0):
                self.say("theme.dunst_reloaded")
        if shutil.which("herdr"):
            if self.reload:
                result = subprocess.run(["herdr", "server", "reload-config"], capture_output=True, text=True)
                if result.returncode == 0:
                    self.say("theme.herdr_reloaded", output=(result.stdout.strip() or t("theme.herdr_default")))
                else:
                    self.warn("theme.herdr_no_server")
        else:
            self.say("theme.herdr_ready")

    def apply(self):
        if not (self.brand / "theme" / "make_theme.py").is_file():
            print(t("theme.error", program=PROGRAM,
                    error=t("theme.no_make_theme", path=str(self.brand / "theme" / "make_theme.py"))),
                  file=sys.stderr)
            return 1
        self.generate()
        self.adopt()
        if self.firefox:
            self.adopt_firefox()
        self.reload_desktop()
        self.say("theme.done")
        return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    options = {"dry_run": False, "reload": True, "firefox": False}
    for arg in argv:
        if arg in ("-h", "--help"):
            print(t("theme.help", program=PROGRAM))
            return 0
        if arg == "--dry-run":
            options["dry_run"] = True
        elif arg == "--no-reload":
            options["reload"] = False
        elif arg == "--firefox":
            options["firefox"] = True
        else:
            print(t("theme.error", program=PROGRAM, error=t("theme.unknown_option", option=arg)),
                  file=sys.stderr)
            return 2
    try:
        return Theme(default_root(), **options).apply()
    except subprocess.CalledProcessError as error:
        print(t("theme.error", program=PROGRAM, error=str(error)), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
