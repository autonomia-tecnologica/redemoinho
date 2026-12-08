"""The names, held where a rename can quietly come apart.

 renames the product, and it decides two things no other test would
notice:

1. **o arquivo que o artefato É**: `atchi` no Linux e no macOS, `atchi.exe` no
   Windows. A regra mora em `atchi/core/paths.py`, e o spec a escreve por si
   (um spec roda antes de o pacote ser importável). Um build que nomeasse outro
   arquivo seria um comando que nunca acha o binário. Os dois são presos um ao
   outro aqui.
2. **the retired spelling answers nowhere**: not an alias, not a second
   spelling, not preserved anywhere. The ONE reader that stays is
   `paths.instance_dir()`, which keeps finding `.bill/` on somebody's disk so an
   unmigrated instance can be recognised at all, and the gate says exactly that:
   the old spelling may appear preceded by a dot and by nothing else.

O scan é o código que viaja e os arquivos que o constroem: o pacote, o spec e os
metadados. Os documentos têm o próprio freio (`test_docs`), e as frases que uma
pessoa lê também (`test_i18n`).
"""

from __future__ import annotations

import unittest
from pathlib import Path

from atchi.core import paths

ROOT = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "atchi"

# The retired brand, built from parts on purpose: this module has to NAME it to
# forbid it, and a literal here would be the one file the gate could not scan
# without finding itself.
RETIRED = "B" + "ILL"

# O que o freio lê: o pacote como viaja (a suíte não é o produto), o spec e os
# metadados que nomeiam o pacote, os pontos de entrada e os payloads.
PACKAGES = ("atchi",)
EXTRA = ("atchi.spec", "pyproject.toml")

# O que não é o produto: as suítes (o freio delas lê elas mesmas) e as pastas
# DERIVADAS: `dist/` é o que o build escreve, e nada disso entra no repositório.
SKIP = {"tests", "__pycache__", "dist"}


def sources() -> list[Path]:
    """Every file the product ships, or builds itself with."""
    found = [ROOT / name for name in EXTRA]
    for package in PACKAGES:
        found += [
            path for path in (ROOT / package).rglob("*")
            if path.is_file()
            and not SKIP.intersection(path.parts)
            and path.suffix in (".py", ".json")
        ]
    return sorted(found)


def bare(line: str) -> str | None:
    """The retired name used as a name, or `None`.

    A dot in front clears it: `.bill` is the retired instance FOLDER, which is
    the one reader that stays and is not the retired name. And an ordinary word
    that merely carries the letters (`billion`) is cleared too, by the letter
    that follows it; the product's code has none, and this is what keeps the gate
    honest if one day it has.
    """
    lowered = line.lower()
    needle = RETIRED.lower()
    at = lowered.find(needle)
    while at != -1:
        before = line[at - 1] if at else ""
        after = line[at + len(needle):at + len(needle) + 1]
        if before != "." and not (line[at:at + len(needle)].islower() and after.islower()):
            return line.strip()[:160]
        at = lowered.find(needle, at + 1)
    return None


class TheFileEachArtifactIs(unittest.TestCase):
    """§3, items 28 and 29: the pair is a rule of the FILE, and the runtime
    depends on it, and the app's name is one the machine did not already have."""


    def test_the_extension_is_the_platforms(self):
        # `.exe` on Windows, and NO extension on Linux and macOS, where the
        # file's name is the command and the two are the same word. `.app` was
        # refused: on the Mac it is a BUNDLE, a folder, and the product promises
        # ONE file (§3).
        import sys

        if sys.platform == "win32":
            for name in (paths.artifact_file(),):
                with self.subTest(file=name):
                    self.assertTrue(name.endswith(paths.WINDOWS))
        else:
            for name in (paths.artifact_file(),):
                with self.subTest(file=name):
                    self.assertNotIn(".", name)

    def test_the_command_is_not_a_name_a_unix_machine_already_answers(self):
        # 's whole reason, read off the declaration: `at` is the job
        # scheduler, one package away in this very distribution, and the
        # command is therefore NOT `at`. The gate stays a property of the SOURCE
        # and never asks the machine's PATH: what answers there is the running
        # machine's business, and the install is the door that reads it.
        self.assertEqual(paths.UNIX, "")
        self.assertNotEqual(paths.artifact_file(), "at")
        self.assertNotEqual(paths.ARTIFACT, "at")

    def test_each_spec_names_the_file_of_its_artifact(self):
        # Both spellings, and not only the host's: a spec is what a release on
        # another platform runs, and that branch never executes here.
        for name, artifact in (("atchi.spec", paths.ARTIFACT),):
            text = (ROOT / name).read_text(encoding="utf-8")
            with self.subTest(spec=name):
                self.assertIn(f'"{artifact}{paths.WINDOWS}"', text)
                self.assertIn(f'"{artifact}{paths.UNIX}"', text)
                self.assertIn("name=NAME", text)



class TheRetiredNameDoesNotAnswer(unittest.TestCase):
    """Item 29: no alias, no second spelling, and nothing preserved."""

    def test_the_old_spelling_is_never_named(self):
        for path in sources():
            text = path.read_text(encoding="utf-8")
            for number, line in enumerate(text.splitlines(), start=1):
                found = bare(line)
                with self.subTest(source=path.relative_to(ROOT), line=number):
                    self.assertIsNone(
                        found,
                        f"{path.relative_to(ROOT)}:{number} names the retired "
                        f"spelling «{found}». `atchi` is the command and `Atchi` is "
                        f"the brand; the only reader that stays is "
                        f"`paths.instance_dir()`, which finds `.bill/`, preceded by "
                        f"a dot and by nothing else",
                    )


if __name__ == "__main__":
    unittest.main()
