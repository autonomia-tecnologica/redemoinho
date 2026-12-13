"""Tests for redemoinho_cli/features/backlog/items.py.

Every BACKLOG.md is synthetic and written to a temporary directory; no real backlog is read.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"
sys.path.insert(0, str(CLI))

from redemoinho_cli.features.backlog import items as backlog  # noqa: E402


class BacklogTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def parse(self, text):
        path = self.root / "BACKLOG.md"
        path.write_text(text, encoding="utf-8")
        items = backlog.parse(path)
        self.assertIsNotNone(items)
        return items

    @staticmethod
    def by_id(items):
        return {i["id"]: i for i in items}

    # --- parser -------------------------------------------------------------------------------
    def test_paths_parsing(self):
        items = self.parse("""Próximo id: 100

## Refinadas

### 1. One
- Caminhos:  `src/a.py`,, `src/b.py`   src/c.py  ``
- Aceite: ok
""")
        self.assertEqual(items[0]["paths"], ["src/a.py", "src/b.py", "src/c.py"])

    def test_priority_values(self):
        items = self.by_id(self.parse("""Próximo id: 100

## Refinadas

### 1. A
- Prioridade: P0

### 2. B
- Prioridade: p1

### 3. C
- Prioridade: P2

### 4. D

### 5. E
- Prioridade: urgente

### 6. F
- Prioridade: P3
"""))
        self.assertEqual(items[1]["priority"], "P0")
        self.assertEqual(items[2]["priority"], "P1")
        self.assertEqual(items[3]["priority"], "P2")
        self.assertEqual(items[4]["priority"], "P2")       # absent defaults to P2
        self.assertEqual(items[5]["priority"], "P2")       # invalid defaults to P2
        self.assertEqual(items[5]["priority_raw"], "urgente")
        self.assertEqual(items[6]["priority"], "P3")

    def test_priority_line_does_not_steal_other_fields(self):
        items = self.parse("""Próximo id: 100

## Refinadas

### 1. A
- Categoria: Prioridade
- Caminhos: `src/prioridade.py`
- Aceite: manter Prioridade: P0 no texto
- Observação: Prioridade: P1
- Prioridade: P3
""")
        item = items[0]
        self.assertEqual(item["priority"], "P3")
        self.assertEqual(item["category"], "Prioridade")
        self.assertEqual(item["paths"], ["src/prioridade.py"])
        self.assertIn("Prioridade: P0", item["accept"])

    def test_explicit_description_and_category_are_parsed(self):
        items = self.parse("""Próximo id: 100

## Refinadas

### 1. A
- Descrição: uma linha curta
- Categoria: Arquitetura
- Pedido: isto nao vale como descricao
""")
        item = items[0]
        self.assertEqual(item["description"], "uma linha curta")
        self.assertEqual(item["category"], "Arquitetura")
        self.assertFalse(item["missing_description"])
        self.assertFalse(item["missing_category"])

    def test_description_falls_back_in_field_order_and_strips_quotes(self):
        items = self.parse("""Próximo id: 100

## Refinadas

### 1. A
- Aceite: criterio aceito
- Contexto (30/11): contexto antigo
- Escopo: escopo antigo
- Pedido (Fulano, 30/11/2026): "o pedido original"
- Categoria: Arquitetura

### 2. B
- Contexto: so contexto
- Categoria: HARNESS.md

### 3. C
- Aceite: so aceite
- Categoria: Segurança
""")
        by = self.by_id(items)
        self.assertEqual(by[1]["description"], "o pedido original")
        self.assertEqual(by[2]["description"], "so contexto")
        self.assertEqual(by[3]["description"], "so aceite")
        for item in items:
            self.assertFalse(item["missing_description"])

    def test_old_item_without_source_falls_back_to_title_and_is_flagged(self):
        items = self.parse("""Próximo id: 100

## Refinadas

### 1. Item antigo
- Prioridade: P1
""")
        item = items[0]
        self.assertEqual(item["description"], "Item antigo")
        self.assertTrue(item["missing_description"])
        self.assertTrue(item["missing_category"])

    def test_acceptance_regex(self):
        items = self.by_id(self.parse("""Próximo id: 100

## Refinadas

### 1. A
- Aceite (a ajustar): revisar depois

### 2. B
- Conferir: conferir isso
"""))
        self.assertEqual(items[1]["accept"], "revisar depois")
        self.assertEqual(items[2]["accept"], "conferir isso")

    # --- areas --------------------------------------------------------------------------------
    def test_area_with_four_hash_items_is_parsed(self):
        items = self.parse("""Próximo id: 100

## Refinadas

### Tema Linux

#### 1. Item na area
- Descrição: uma linha
- Categoria: Arquitetura
""")
        self.assertEqual([i["id"] for i in items], [1])
        self.assertEqual(items[0]["title"], "Item na area")
        self.assertEqual(items[0]["area"], "Tema Linux")
        self.assertEqual(items[0]["category"], "Arquitetura")

    def test_old_three_hash_item_has_no_area(self):
        items = self.parse("""Próximo id: 100

## Refinadas

### 1. Formato antigo
- Categoria: Arquitetura
""")
        self.assertEqual(items[0]["area"], "")
        self.assertEqual(items[0]["category"], "Arquitetura")

    def test_area_switch_changes_following_items_and_groups_keep_file_order(self):
        items = self.parse("""Próximo id: 100

## Refinadas

### Tema Linux

#### 1. A
- Categoria: Arquitetura

#### 2. B
- Categoria: Arquitetura

### Serviços

#### 3. C
- Categoria: Arquitetura

## A refinar

### Tema Linux

#### 4. D
- Categoria: Arquitetura
""")
        by = self.by_id(items)
        self.assertEqual(by[1]["area"], "Tema Linux")
        self.assertEqual(by[2]["area"], "Tema Linux")
        self.assertEqual(by[3]["area"], "Serviços")
        grouped = backlog.groups(items)
        self.assertEqual([name for name, _ in grouped], ["Tema Linux", "Serviços"])
        self.assertEqual([i["id"] for i in grouped[0][1]], [1, 2, 4])
        self.assertEqual([i["id"] for i in grouped[1][1]], [3])

    def test_area_resets_on_new_section(self):
        items = self.parse("""Próximo id: 100

## Refinadas

### Tema Linux

#### 1. A

## A refinar

#### 2. B
""")
        self.assertEqual(items[1]["area"], "")

    def test_groups_fall_back_to_category_without_area(self):
        items = self.parse("""Próximo id: 100

## Refinadas

### Tema Linux

#### 1. A
- Categoria: X

## A refinar

#### 2. B
- Categoria: X

#### 3. C
""")
        grouped = backlog.groups(items)
        self.assertEqual([name for name, _ in grouped], ["Tema Linux", "X", ""])
        self.assertEqual([i["id"] for i in grouped[1][1]], [2])
        self.assertEqual([i["id"] for i in grouped[2][1]], [3])

    # --- impact -------------------------------------------------------------------------------
    def test_unblocks_direct_and_transitive(self):
        items = self.by_id(self.parse("""Próximo id: 100

## Refinadas

### 1. A

### 2. B
- Depende de: 1

### 3. C
- Depende de: 2

### 4. D
- Depende de: 1
"""))
        self.assertEqual(items[1]["unblocks"], 3)          # 2, 3 and 4
        self.assertEqual(items[2]["unblocks"], 1)          # 3
        self.assertEqual(items[3]["unblocks"], 0)
        self.assertEqual(items[4]["unblocks"], 0)

    # --- ordering -----------------------------------------------------------------------------
    def test_priority_order_respects_dependencies(self):
        items = self.parse("""Próximo id: 100

## Refinadas

### 1. low dependency
- Prioridade: P2

### 2. high child
- Depende de: 1
- Prioridade: P0

### 3. high free
- Prioridade: P0

### 4. medium free
- Prioridade: P1
""")
        ids = [i["id"] for i in backlog.ordered(items)]
        self.assertEqual(ids, [3, 4, 1, 2])
        self.assertLess(ids.index(1), ids.index(2))        # never before its dependency

    def test_priority_order_is_stable_within_level(self):
        items = self.parse("""Próximo id: 100

## Refinadas

### 1. p2 first
- Prioridade: P2

### 2. p3
- Prioridade: P3

### 3. p0 first
- Prioridade: P0

### 4. p2 second
- Prioridade: P2

### 5. p1
- Prioridade: P1

### 6. p0 second
- Prioridade: P0
""")
        ids = [i["id"] for i in backlog.ordered(items)]
        self.assertEqual(ids, [3, 6, 5, 1, 4, 2])          # P0->P3, file order kept within a level

    def test_unblocks_breaks_priority_ties(self):
        items = self.parse("""Próximo id: 100

## Refinadas

### 1. base
- Prioridade: P2

### 2. free
- Prioridade: P2

### 3. child
- Depende de: 1
- Prioridade: P2
""")
        ids = [i["id"] for i in backlog.ordered(items)]
        self.assertLess(ids.index(1), ids.index(2))        # 1 unblocks 3, 2 unblocks nothing

    def test_legacy_validate_section_is_closed(self):
        # old backlogs still carry "A validar": its items are not listed, and a dependency on them is met
        doc = backlog.document(self._write("""Próximo id: 100

## Refinadas

### 1. ready high
- Categoria: X
- Depende de: 2

## A validar

### 2. delivered earlier
- Categoria: X
- Conferir: algo
"""))
        self.assertEqual([i["id"] for i in doc["items"]], [1])
        self.assertFalse(doc["items"][0]["blocked"])
        self.assertEqual(doc["legacy"], [2])
        self.assertEqual(doc["gone"], list(range(3, 100)))

    def test_backlog_without_validate_section_parses(self):
        doc = backlog.document(self._write("""Próximo id: 4

## Refinadas

### 1. A
- Categoria: X

## A refinar

### 3. C
- Categoria: X
"""))
        self.assertEqual([i["id"] for i in doc["items"]], [1, 3])
        self.assertEqual(doc["gone"], [2])                   # absent below "Próximo id": delivered by absence
        self.assertEqual(doc["legacy"], [])

    def test_harness_status_line_sets_status(self):
        doc = backlog.document(self._write("""Próximo id: 10

## Refinadas

### 1. ready one
- Categoria: X
- Status: ready

### 2. decision pending
- Categoria: X
- Status: blocked: decisão X

## A refinar

### 3. ready wins over section
- Categoria: X
- Status: ready
"""))
        by = {i["id"]: i for i in doc["items"]}
        self.assertEqual(by[1]["status"], "ready")
        self.assertEqual(by[2]["status"], "blocked")
        self.assertEqual(by[2]["status_reason"], "decisão X")
        self.assertEqual(by[3]["status"], "ready")
        # A `Status:` line changes the status, never the file section.
        self.assertEqual([by[n]["section"] for n in (1, 2, 3)], ["ready", "ready", "refine"])

    def test_missing_or_invalid_status_falls_back_to_section(self):
        doc = backlog.document(self._write("""Próximo id: 10

## Refinadas

### 1. no status
- Categoria: X

## A refinar

### 2. no status either
- Categoria: X

### 3. typo in status
- Categoria: X
- Status: readi
"""))
        by = {i["id"]: i for i in doc["items"]}
        self.assertEqual(by[1]["status"], "ready")
        self.assertEqual(by[2]["status"], "refine")
        self.assertEqual(by[3]["status"], "refine")
        self.assertEqual(by[3]["status_raw"], "readi")
        self.assertNotIn("status_raw", by[1])

    def test_done_status_closes_item(self):
        doc = backlog.document(self._write("""Próximo id: 4

## Refinadas

### 1. open
- Categoria: X

### 2. transitional
- Categoria: X
- Status: done

### 3. open too
- Categoria: X
"""))
        self.assertEqual([i["id"] for i in doc["items"]], [1, 3])
        self.assertEqual(doc["done"], [2])
        self.assertEqual(doc["gone"], [])                     # done is present in the file: not "gone"

    def test_blocked_status_is_not_parallel_safe(self):
        items = self.parse("""Próximo id: 10

## Refinadas

### 1. A
- Categoria: X
- Caminhos: `src/a.py`
- Status: blocked: decisão Y

### 2. B
- Categoria: X
- Caminhos: `src/b.py`
""")
        self.assertEqual(backlog.parallel_ids(items), [])     # each one has no ready partner

    def test_paused_title_does_not_break(self):
        # the old PAUSADA marker is just title text now: the item keeps its section status
        items = self.parse("""Próximo id: 10

## Refinadas

### 1. old marker (PAUSADA)
- Categoria: X
""")
        self.assertEqual(items[0]["title"], "old marker (PAUSADA)")
        self.assertEqual(items[0]["status"], "ready")

    def _write(self, text):
        path = self.root / "BACKLOG.md"
        path.write_text(text, encoding="utf-8")
        return path

    def test_cycle_last(self):
        items = self.parse("""Próximo id: 100

## Refinadas

### 1. A
- Depende de: 2

### 2. B
- Depende de: 1

### 3. C
""")
        ordered = backlog.ordered(items)
        self.assertEqual([i["id"] for i in ordered], [3, 1, 2])
        self.assertTrue(ordered[1]["cycle"])
        self.assertTrue(ordered[2]["cycle"])

    # --- parallel work ------------------------------------------------------------------------
    def test_disjoint_with_prefix_overlap(self):
        self.assertTrue(backlog.disjoint(["src/a.py"], ["src/b.py"]))
        self.assertFalse(backlog.disjoint(["src/"], ["src/x.py"]))
        self.assertFalse(backlog.disjoint(["src"], ["src/x.py"]))
        self.assertTrue(backlog.disjoint(["src"], ["srcx/y.py"]))
        self.assertTrue(backlog.disjoint([], ["src/x.py"]))

    def test_parallel_ids(self):
        items = self.parse("""Próximo id: 100

## Refinadas

### 1. A
- Caminhos: `src/a.py`

### 2. B
- Caminhos: `src/b.py`

### 3. C
- Caminhos: `src/`

### 4. D

### 5. E
- Caminhos: `src/other.py`
- Depende de: 1
""")
        self.assertEqual(backlog.parallel_ids(items), [1, 2])


if __name__ == "__main__":
    unittest.main()
