"""Check English spelling in file and directory names."""

from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Proper names and technical terms missing from the general English dictionary.
PROJECT_WORDS = {
    "acl", "adguard", "ae", "agents", "ansible", "api", "apk", "app", "apps", "arch",
    "autonomia", "bilmond",
    "atchi", "auth", "authelia", "autologin", "beszel", "bitwarden", "bw", "cad",
    "caddy", "caddyfile", "cli", "claude", "cliphist", "cmd", "com", "conftest",
    "cups", "cupsd", "crypttab", "deps", "docker", "dockerfile", "docs", "dotfiles", "dunst",
    "gamer", "ghostty", "gitleaksignore", "githooks", "gitignore", "gltf", "gltfloader", "godot",
    "greetd", "gtk", "headless", "headscale", "ide", "iommu", "jev",
    "jsonl", "kuma", "languagetool", "lan", "makefile", "manifesto", "mitre", "mtls", "nas",
    "nft", "nftables", "nlu", "nwg", "ntfy", "pem", "pii", "pkg",
    "pt", "br", "en", "us", "pyinstaller", "pyproject", "pytest", "quickget", "radicale",
    "readme", "redemoinho", "regreet", "rofi", "rofidmenu", "ruff", "smb", "spotdl", "sso",
    "quicksand", "wordmark", "woff2",
    "stignore", "svg", "syncthing", "systemd", "tui", "uptime", "vaultwarden", "vcs", "vimeo",
    "vps", "waybar", "waydroid", "wayland", "wireguard", "wl", "wofi", "xclip", "xsel", "yazi",
    "android", "editorconfig", "firefox", "github", "ltex", "nvim", "shellcheckrc", "sway",
    "threatmodel", "zprofile",
}
FIXED_ROOT_MARKDOWN = {
    "AGENTS.md", "ARCH.md", "CLAUDE.md", "MANIFESTO.md", "README.md", "SECURITY.md",
}


def tracked_paths() -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "-z", "-co", "--exclude-standard"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    paths = [ROOT / raw.decode("utf-8") for raw in result.stdout.split(b"\0") if raw]
    return sorted(path for path in paths if path.is_file())


def words(name: str) -> list[str]:
    name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", name)
    return [word.lower() for word in re.findall(r"[A-Za-z]+", name) if len(word) > 1]


class FileNameSpelling(unittest.TestCase):
    def test_uppercase_markdown_names_are_fixed_root_files(self):
        invalid = [
            str(path.relative_to(ROOT))
            for path in tracked_paths()
            if path.suffix.lower() == ".md"
            and any(character.isupper() for character in path.name)
            and not (path.parent == ROOT and path.name in FIXED_ROOT_MARKDOWN)
        ]
        self.assertFalse(
            invalid,
            "Only the fixed root Markdown files may use uppercase names:\n" + "\n".join(invalid),
        )

    def test_path_words_are_correctly_spelled_english(self):
        paths = tracked_paths()
        non_ascii = [path for path in paths if not path.as_posix().isascii()]
        self.assertFalse(
            non_ascii,
            "Versioned paths must use ASCII characters:\n"
            + "\n".join(str(path.relative_to(ROOT)) for path in non_ascii),
        )

        words_by_path: dict[Path, list[str]] = {}
        all_words: set[str] = set()
        for path in paths:
            relative = path.relative_to(ROOT)
            parts = list(relative.parts[:-1]) + [path.stem]
            tokens = [token for part in parts for token in words(part)]
            words_by_path[path] = tokens
            all_words.update(token for token in tokens if token not in PROJECT_WORDS)

        if shutil.which("aspell") is None:
            self.skipTest("aspell ausente (deps/arch/dev.txt): ortografia de nomes pulada")
        result = subprocess.run(
            ["aspell", "list", "--lang=en"],
            input="\n".join(sorted(all_words)) + "\n",
            text=True,
            capture_output=True,
            check=True,
        )
        misspelled = set(result.stdout.split())
        failures = [
            f"{path.relative_to(ROOT)}: {', '.join(sorted(set(tokens) & misspelled))}"
            for path, tokens in words_by_path.items()
            if set(tokens) & misspelled
        ]
        self.assertFalse(
            failures,
            "File and directory names must use correctly spelled English words:\n"
            + "\n".join(failures),
        )


if __name__ == "__main__":
    unittest.main()
