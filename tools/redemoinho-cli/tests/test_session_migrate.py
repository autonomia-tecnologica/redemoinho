"""Migração de `pending/` para `backlog/` (um ciclo, sem perder sessão, log nem respostas)."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from session_fixtures import DEMO, write_spec  # noqa: E402
import session as sessions  # noqa: E402


class MigrateTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "redemoinho"
        self.root.mkdir(mode=0o755)
        old = sessions.BASE
        sessions.BASE = self.root / "backlog"
        self.addCleanup(setattr, sessions, "BASE", old)
        self.new = sessions.BASE
        self.old = self.root / "pending"
        self.old.mkdir(mode=0o700)

    def write(self, folder, name, text="x"):
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.write_text(text, encoding="utf-8")
        path.chmod(0o600)
        return path

    def test_only_the_old_folder_is_renamed_with_every_file(self):
        write_spec(self.old / "pendencia-demo.json", DEMO)
        self.write(self.old, "pendencia.log", "2000-01-01T00:00:00Z info demo-1 eco ok exit=0\n")
        self.write(self.old, "pendencia.decisoes", "demo-1 modo=agora\t2000-01-01T00:00:00Z\n")
        self.write(self.old, "saida-demo-eco.txt", "saida")
        mode = self.root.stat().st_mode & 0o777

        sessions.migrate()

        self.assertFalse(self.old.exists())
        self.assertTrue((self.new / "sessao-demo.json").is_file())
        self.assertIn("demo-1 eco ok", (self.new / "sessoes.log").read_text(encoding="utf-8"))
        self.assertIn("modo=agora", (self.new / "decisoes").read_text(encoding="utf-8"))
        self.assertEqual((self.new / "saida-demo-eco.txt").read_text(encoding="utf-8"), "saida")
        self.assertFalse((self.new / "pendencia.log").exists())
        self.assertFalse((self.new / "pendencia.decisoes").exists())
        self.assertEqual(self.root.stat().st_mode & 0o777, mode, "a raiz do checkout não muda de modo")

    def test_both_folders_append_history_and_move_the_session(self):
        self.new.mkdir(mode=0o700)
        self.write(self.new, "sessoes.log", "nova\n")
        self.write(self.new, "decisoes", "nova\n")
        write_spec(self.old / "pendencia-demo.json", DEMO)
        self.write(self.old, "pendencia.log", "antiga\n")
        self.write(self.old, "pendencia.decisoes", "antiga\n")

        sessions.migrate()

        self.assertEqual((self.new / "sessoes.log").read_text(encoding="utf-8"), "nova\nantiga\n")
        self.assertEqual((self.new / "decisoes").read_text(encoding="utf-8"), "nova\nantiga\n")
        self.assertTrue((self.new / "sessao-demo.json").is_file())
        self.assertFalse(self.old.exists())

    def test_migration_is_idempotent(self):
        write_spec(self.old / "pendencia-demo.json", DEMO)
        self.write(self.old, "pendencia.log", "antiga\n")
        sessions.migrate()
        before = sorted(p.name for p in self.new.iterdir())
        sessions.migrate()
        self.assertEqual(sorted(p.name for p in self.new.iterdir()), before)

    def test_a_collision_keeps_the_old_file_aside(self):
        self.new.mkdir(mode=0o700)
        current = self.new / "sessao-demo.json"
        write_spec(current, DEMO)
        current_text = current.read_text(encoding="utf-8")
        legacy = self.old / "pendencia-demo.json"
        write_spec(legacy, dict(DEMO, title="Antiga"))
        legacy_text = legacy.read_text(encoding="utf-8")

        sessions.migrate()

        self.assertEqual(current.read_text(encoding="utf-8"), current_text)
        self.assertEqual((self.new / "legacy-sessao-demo.json").read_text(encoding="utf-8"),
                         legacy_text)
        self.assertFalse(legacy.exists())

    def test_a_symlinked_old_folder_is_left_untouched(self):
        target = self.root / "fora"
        target.mkdir(mode=0o700)
        write_spec(target / "pendencia-demo.json", DEMO)
        self.old.rmdir()
        os.symlink(target, self.old)

        sessions.migrate()

        self.assertTrue((target / "pendencia-demo.json").is_file())
        self.assertFalse(self.new.exists())

    def test_a_space_gets_the_new_folder_0700_without_touching_the_checkout(self):
        space = self.new / "repos" / "site"
        old_space = self.root / "pending" / "repos" / "site"
        old_space.mkdir(parents=True, mode=0o700)
        write_spec(old_space / "pendencia-demo.json", DEMO)
        mode = self.root.stat().st_mode & 0o777

        sessions.migrate(space)

        self.assertTrue((space / "sessao-demo.json").is_file())
        self.assertEqual(space.parent.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.root.stat().st_mode & 0o777, mode)


if __name__ == "__main__":
    unittest.main()
