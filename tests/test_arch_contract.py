"""Freios de colocação e segurança novos, e o meta-teste do mapa de freios.

O `ARCH.md` declara `regra -> freio -> teste -> estado` na seção `## Freios`.
Este arquivo roda os freios novos (taxonomia de pasta, markdown fora de
`docs/`, local dos testes, caminho fixo, segredo versionado, valor da casa, tag
de imagem e link relativo) e
confere o mapa: freio sem teste, teste sem regra e linha `texto` sem motivo
reprovam. Só `unittest` e stdlib.
"""

from __future__ import annotations

import inspect
import re
import sys
import tempfile
import unittest
from pathlib import Path

import arch_rules
import house_values
import suite_location
import test_architecture
import test_instance_variables
from suite_location import TESTS_ALLOWLIST  # noqa: F401  (o mapa de freios lê a allowlist daqui)

ROOT = test_architecture.ROOT
ARCH = ROOT / "docs" / "architecture.md"

TABLE_HEADER = ("regra", "freio", "teste", "estado")
SEPARATOR = re.compile(r":?-+:?")
FILE_TO_MODULE = {
    "tests/test_architecture.py": test_architecture,
    "tests/test_arch_contract.py": sys.modules[__name__],
    "tests/test_instance_variables.py": test_instance_variables,
}


def _strip_ticks(cell: str) -> str:
    return cell.replace("`", "").strip()


def parse_rows(text: str) -> tuple[list[tuple[str, str, str, str]], list[str]]:
    """Linhas da tabela de `## Freios` e os problemas de forma."""
    body = test_architecture.section_body(text, "## Freios")
    if not body.strip():
        return [], ["seção `## Freios` ausente ou vazia"]
    rows: list[tuple[str, str, str, str]] = []
    problems: list[str] = []
    for raw in body.splitlines():
        line = raw.strip()
        if not line.startswith("|"):
            continue
        cells = [_strip_ticks(cell) for cell in line.strip("|").split("|")]
        if tuple(cells) == TABLE_HEADER:
            continue
        if cells and all(SEPARATOR.fullmatch(cell) for cell in cells if cell):
            continue
        if len(cells) != 4:
            problems.append(f"linha do mapa com {len(cells)} colunas: {line}")
            continue
        rows.append((cells[0], cells[1], cells[2], cells[3]))
    if not rows:
        problems.append("mapa de freios vazio")
    return rows, problems


def _resolve(reference: str):
    """Símbolo de teste apontado por `tests/arquivo.py::Classe`."""
    path, _, symbol = reference.partition("::")
    module = FILE_TO_MODULE.get(path)
    if module is None or not (ROOT / path).is_file() or not symbol:
        return None
    target = getattr(module, symbol, None)
    if target is None:
        return None
    return target, symbol


def _module_attr(name: str):
    for module in (test_architecture, sys.modules[__name__], arch_rules):
        if hasattr(module, name):
            return getattr(module, name)
    return None


def row_problems(rows: list[tuple[str, str, str, str]]) -> list[str]:
    """Estado, referência de teste e motivo declarado de cada linha."""
    problems: list[str] = []
    seen: set[str] = set()
    for regra, freio, teste, estado in rows:
        if regra in seen:
            problems.append(f"regra duplicada no mapa: {regra}")
        seen.add(regra)
        if estado == "ok":
            pass
        elif estado.startswith("allowlist:"):
            name = estado.partition(":")[2].strip()
            const = _module_attr(name)
            if const is None:
                problems.append(f"{regra}: allowlist `{name}` não existe no código")
            elif not isinstance(const, (dict, set, frozenset)):
                problems.append(f"{regra}: `{name}` não é allowlist (dict/set)")
        elif estado.startswith("texto:"):
            reason = estado.partition(":")[2].strip()
            if len(reason) < 8:
                problems.append(f"{regra}: linha texto sem motivo declarado")
            if (freio, teste) != ("-", "-"):
                problems.append(f"{regra}: linha texto deve usar `-` em freio e teste")
            continue
        else:
            problems.append(f"{regra}: estado inválido `{estado}`")
        resolved = _resolve(freio)
        if resolved is None:
            problems.append(f"{regra}: freio `{freio}` não aponta teste existente")
            continue
        symbol, _ = resolved
        if teste == "-":
            problems.append(f"{regra}: freio sem teste declarado")
        elif not hasattr(symbol, teste):
            problems.append(f"{regra}: `{freio}` sem o teste `{teste}`")
    return problems


def cited_classes(rows: list[tuple[str, str, str, str]]) -> set[str]:
    cited: set[str] = set()
    for _, freio, _, _ in rows:
        resolved = _resolve(freio)
        if resolved is not None:
            cited.add(resolved[1])
    return cited


def uncited_problems(modules, cited: set[str]) -> list[str]:
    """Classe de freio que existe e não aparece em nenhuma linha do mapa."""
    problems: list[str] = []
    for module in modules:
        for name, value in vars(module).items():
            if not inspect.isclass(value) or not issubclass(value, unittest.TestCase):
                continue
            if value.__module__ != module.__name__:
                continue
            if name in arch_rules.META_CLASSES or name in cited:
                continue
            problems.append(f"teste sem regra no mapa: {module.__name__}::{name}")
    return problems


def contract_problems(text: str, modules) -> list[str]:
    rows, problems = parse_rows(text)
    problems = list(problems) + row_problems(rows)
    problems += uncited_problems(modules, cited_classes(rows))
    return problems


def _paths() -> list[str]:
    return arch_rules.tracked_paths(ROOT)


class LayoutTaxonomy(unittest.TestCase):
    """Toda pasta de topo tem tipo no mapa e o doc do tipo."""

    def test_top_level_dirs_classified(self):
        text = ARCH.read_text(encoding="utf-8")
        problems = arch_rules.taxonomy_problems(ROOT, _paths(), text)
        self.assertEqual(problems, [], "\n".join(problems))


class MarkdownPlacement(unittest.TestCase):
    """Markdown versionado mora em docs/ ou em allowlist declarada."""

    def test_no_unlisted_markdown(self):
        paths = _paths()
        problems = arch_rules.markdown_outside_docs_problems(paths)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(
            arch_rules.markdown_outside_docs(paths),
            set(arch_rules.MARKDOWN_ALLOWLIST),
            "allowlist de markdown só encolhe",
        )


class LayerShape(unittest.TestCase):
    """Raiz de pasta só tem pastas de assunto."""

    def test_layer_roots_are_folders_only(self):
        paths = _paths()
        problems = arch_rules.layer_shape_problems(paths)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(
            arch_rules.layer_root_entries(paths),
            set(arch_rules.LAYER_ROOT_ALLOWLIST),
            "allowlist de raiz de pasta só encolhe",
        )


class TestsLocation(unittest.TestCase):
    """Toda suíte mora em `tests/` na raiz, espelhando a pasta testada."""

    def test_no_tests_dir_outside_root(self):
        problems = suite_location.tests_location_problems(ROOT)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(
            suite_location.misplaced_tests_dirs(ROOT),
            set(TESTS_ALLOWLIST),
            "allowlist de local de teste só encolhe",
        )


class FixedPaths(unittest.TestCase):
    """Caminho de usuário e /srv fora de ansible/files não ficam fixos no código."""

    def test_no_fixed_user_path(self):
        paths = _paths()
        problems = arch_rules.fixed_path_problems(ROOT, paths)
        self.assertEqual(problems, [], "\n".join(problems))
        present = {
            relative
            for relative in paths
            if arch_rules.is_production_source(relative)
            and arch_rules.fixed_path_hits(ROOT, relative)
        }
        self.assertEqual(
            present,
            set(arch_rules.FIXED_PATH_ALLOWLIST),
            "allowlist de caminho fixo só encolhe",
        )


class VersionedSecrets(unittest.TestCase):
    """Segredo em claro não entra versionado fora da instância."""

    def test_no_versioned_secret(self):
        paths = _paths()
        problems = arch_rules.secret_file_problems(paths)
        self.assertEqual(problems, [], "\n".join(problems))
        present = {relative for relative in paths if arch_rules.is_secret_name(relative)}
        self.assertEqual(
            present,
            set(arch_rules.SECRET_ALLOWLIST),
            "allowlist de segredo só encolhe",
        )


class HouseValues(unittest.TestCase):
    """Valor da casa (`instance/redemoinho.yaml`) não aparece escrito em arquivo público."""

    def test_no_house_value_in_public(self):
        values = house_values.load_house_values(ROOT / house_values.VALUES_FILE)
        if not values:
            self.skipTest("sem instance/redemoinho.yaml: nada a comparar (CI ou clone novo)")
        problems = house_values.house_value_problems(ROOT, _paths(), values)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_structured_values_do_not_become_house_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            conf = base / house_values.VALUES_FILE
            conf.parent.mkdir(parents=True)
            conf.write_text(
                "values:\n"
                "  DOMAIN: example.test\n"
                "  VPS_SUITE_APPS:\n"
                "    - name: demo\n"
                "      groups: [admins]\n"
                "  VPS_ADMIN_USERS: [alice]\n",
                encoding="utf-8",
            )
            public = base / "public.md"
            public.write_text("groups: [admins]\nname: demo\n", encoding="utf-8")
            values = house_values.load_house_values(conf)
            self.assertEqual(values, {"DOMAIN": "example.test"})
            self.assertEqual(house_values.house_value_problems(base, ["public.md"], values), [])


class WriteOwnership(unittest.TestCase):
    """Código escreve no próprio domínio, não na pasta vizinha."""

    def test_no_cross_layer_write(self):
        paths = _paths()
        problems = arch_rules.write_problems(ROOT, paths)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(
            arch_rules.write_offenders(ROOT, paths),
            set(arch_rules.WRITE_ALLOWLIST),
            "allowlist de escrita só encolhe",
        )


class ImageTags(unittest.TestCase):
    """Imagem de compose e Dockerfile usa tag exata."""

    def test_images_pinned(self):
        problems = arch_rules.image_tag_problems(ROOT, _paths())
        self.assertEqual(problems, [], "\n".join(problems))


class MarkdownLinks(unittest.TestCase):
    """Link relativo em markdown versionado resolve."""

    def test_relative_links_resolve(self):
        problems = arch_rules.link_problems(ROOT, _paths())
        self.assertEqual(problems, [], "\n".join(problems))


class ContractMap(unittest.TestCase):
    """O mapa `## Freios` cobre todo freio e todo freio tem teste que existe."""

    def test_map_matches_brakes(self):
        text = ARCH.read_text(encoding="utf-8")
        modules = (test_architecture, sys.modules[__name__])
        problems = contract_problems(text, modules)
        self.assertEqual(problems, [], "\n".join(problems))


class BrakeSelfTests(unittest.TestCase):
    """O freio reprova o defeito de propósito: vermelho antes de verde."""

    def test_unclassified_dir_fails(self):
        problems = arch_rules.taxonomy_problems(ROOT, ["novo/arquivo.py"], "## Pastas\n")
        self.assertTrue(any("sem tipo" in problem for problem in problems))

    def test_missing_layer_doc_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "apps").mkdir()
            problems = arch_rules.taxonomy_problems(
                base, ["apps/x.py"], "## Pastas\n\n| Apps | `apps/` |\n"
            )
            self.assertTrue(any("falta o doc" in problem for problem in problems))

    def test_markdown_outside_docs_fails(self):
        problems = arch_rules.markdown_outside_docs_problems(
            ["novo.md"], {"old.md": "motivo"}
        )
        self.assertTrue(any("novo.md" in problem for problem in problems))
        self.assertTrue(any("old.md" in problem for problem in problems))

    def test_markdown_without_reason_fails(self):
        problems = arch_rules.markdown_outside_docs_problems(["novo.md"], {"novo.md": " "})
        self.assertTrue(any("sem motivo" in problem for problem in problems))

    def test_loose_layer_file_fails(self):
        problems = arch_rules.layer_shape_problems(
            ["apps/solto.py", "apps/redemoinho/build.py", "tools/x/tests/t.py"], {}
        )
        self.assertEqual(len(problems), 1, "\n".join(problems))
        self.assertIn("apps/solto.py", problems[0])

    def test_layer_tests_dir_fails(self):
        problems = arch_rules.layer_shape_problems(["apps/tests/test_a.py"], {})
        self.assertTrue(any("apps/tests" in problem for problem in problems))

    def test_obsolete_layer_allowlist_fails(self):
        problems = arch_rules.layer_shape_problems(
            ["apps/redemoinho/build.py"], {"apps/velho.py": "motivo"}
        )
        self.assertTrue(any("apps/velho.py" in problem for problem in problems))

    def test_layer_allowlist_without_reason_fails(self):
        problems = arch_rules.layer_shape_problems(["apps/a.py"], {"apps/a.py": " "})
        self.assertTrue(any("sem motivo" in problem for problem in problems))

    def test_tests_dir_outside_root_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "brand" / "tests").mkdir(parents=True)
            (base / "tests").mkdir()
            problems = suite_location.tests_location_problems(base, {})
            self.assertEqual(len(problems), 1, "\n".join(problems))
            self.assertIn("brand/tests", problems[0])
            self.assertIn("tests/brand/", problems[0])

    def test_tests_in_root_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "tests" / "ansible").mkdir(parents=True)
            self.assertEqual(suite_location.tests_location_problems(base, {}), [])

    def test_allowlisted_tests_dir_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "apps" / "redemoinho" / "tests").mkdir(parents=True)
            allowlist = {"apps/redemoinho/tests": "item 485, fatia 2"}
            self.assertEqual(suite_location.tests_location_problems(base, allowlist), [])

    def test_obsolete_tests_allowlist_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            problems = suite_location.tests_location_problems(
                base, {"apps/redemoinho/tests": "item 485, fatia 2"}
            )
            self.assertTrue(any("sem pasta" in problem for problem in problems))

    def test_tests_allowlist_without_reason_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "apps" / "tests").mkdir(parents=True)
            problems = suite_location.tests_location_problems(base, {"apps/tests": " "})
            self.assertTrue(any("sem motivo" in problem for problem in problems))

    def test_ignored_tests_dirs_stay_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for folder in ("extras/media", "instance/repos", ".venv/lib"):
                (base / folder / "tests").mkdir(parents=True)
            self.assertEqual(suite_location.misplaced_tests_dirs(base), set())

    def test_fixed_path_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "tool.py").write_text('HOME = "/home/ana/x"\n', encoding="utf-8")
            (base / "tool.sh").write_text("ln -s /srv/app ~/.local/app\n", encoding="utf-8")
            problems = arch_rules.fixed_path_problems(base, ["tool.py", "tool.sh"], {})
            self.assertEqual(len(problems), 2, "\n".join(problems))

    def test_python_tilde_literal_detected(self):
        self.assertTrue(arch_rules.python_fixed_hits('p = "~/.config/x"\n'))
        self.assertEqual(
            arch_rules.python_fixed_hits('"""doc ~/.config/x"""\n'), []
        )

    def test_cross_layer_write_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "apps").mkdir()
            (base / "apps" / "build.py").write_text(
                'from pathlib import Path\nPath("brand/out.json").write_text("x")\n',
                encoding="utf-8",
            )
            problems = arch_rules.write_problems(base, ["apps/build.py"], {})
            self.assertEqual(len(problems), 1, "\n".join(problems))
            self.assertIn("brand/out.json", problems[0])

    def test_same_layer_write_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "apps").mkdir()
            (base / "apps" / "build.py").write_text(
                'from pathlib import Path\nPath("apps/out.json").write_text("x")\n',
                encoding="utf-8",
            )
            self.assertEqual(arch_rules.write_problems(base, ["apps/build.py"], {}), [])

    def test_shell_cross_layer_write_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "apps").mkdir()
            (base / "apps" / "build.sh").write_text(
                "cp app.txt services/app.txt\n", encoding="utf-8"
            )
            problems = arch_rules.write_problems(base, ["apps/build.sh"], {})
            self.assertEqual(len(problems), 1, "\n".join(problems))

    def test_secret_detected(self):
        problems = arch_rules.secret_file_problems([".env", "ok.py"], {})
        self.assertTrue(any(".env" in problem for problem in problems))

    def test_house_value_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            values_file = base / "redemoinho.yaml"
            values_file.write_text(
                "exports: {}\nvalues:\n  NAS_IP: 198.51.100.7  # ip\n"
                "  SHORT: nas\n  DOMAIN: \"casa.example.org\"\n",
                encoding="utf-8",
            )
            values = house_values.load_house_values(values_file)
            self.assertEqual(
                values,
                {"NAS_IP": "198.51.100.7", "SHORT": "nas", "DOMAIN": "casa.example.org"},
            )
            (base / "a.sh").write_text("ssh nas@198.51.100.7\n", encoding="utf-8")
            (base / "b.md").write_text("o nas fica em casa\n", encoding="utf-8")
            problems = house_values.house_value_problems(base, ["a.sh", "b.md"], values)
            self.assertEqual(len(problems), 1, "\n".join(problems))
            self.assertIn("a.sh:1", problems[0])
            self.assertIn("NAS_IP", problems[0])
            self.assertNotIn("198.51.100.7", problems[0])

    def test_moving_image_tag_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "compose.yaml").write_text(
                "services:\n  app:\n    image: nginx:latest\n", encoding="utf-8"
            )
            (base / "Dockerfile").write_text("FROM python:3\n", encoding="utf-8")
            problems = arch_rules.image_tag_problems(base, ["compose.yaml", "Dockerfile"])
            self.assertEqual(len(problems), 2, "\n".join(problems))

    def test_exact_image_tag_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "compose.yaml").write_text(
                "services:\n  app:\n    image: caddy:2.11.9-alpine\n", encoding="utf-8"
            )
            self.assertEqual(arch_rules.image_tag_problems(base, ["compose.yaml"]), [])

    def test_broken_link_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "a.md").write_text("[b](b.md) [c](c.md)\n", encoding="utf-8")
            (base / "b.md").write_text("# b\n", encoding="utf-8")
            problems = arch_rules.link_problems(base, ["a.md"])
            self.assertEqual(len(problems), 1, "\n".join(problems))
            self.assertIn("c.md", problems[0])


class MapSelfTests(unittest.TestCase):
    """O meta-teste reprova mapa incompleto, freio fantasma e texto sem motivo."""

    def test_missing_row_fails(self):
        modules = (sys.modules[__name__],)
        text = (
            "## Freios\n\n| regra | freio | teste | estado |\n"
            "|---|---|---|---|\n"
            "| só uma | tests/test_arch_contract.py::LayoutTaxonomy "
            "| test_top_level_dirs_classified | ok |\n"
        )
        problems = contract_problems(text, modules)
        self.assertTrue(any("teste sem regra" in problem for problem in problems))

    def test_desktop_brake_fails(self):
        text = (
            "## Freios\n\n| regra | freio | teste | estado |\n"
            "|---|---|---|---|\n"
            "| fantasma | tests/test_arch_contract.py::NaoExiste | - | ok |\n"
        )
        rows, problems = parse_rows(text)
        self.assertEqual(problems, [])
        self.assertTrue(any("não aponta" in p for p in row_problems(rows)))

    def test_text_without_reason_fails(self):
        text = (
            "## Freios\n\n| regra | freio | teste | estado |\n"
            "|---|---|---|---|\n"
            "| decisão | - | - | texto: |\n"
        )
        rows, _ = parse_rows(text)
        self.assertTrue(any("sem motivo" in p for p in row_problems(rows)))

    def test_missing_section_fails(self):
        rows, problems = parse_rows("# ARCH\n\n## Pastas\n")
        self.assertEqual(rows, [])
        self.assertTrue(any("## Freios" in problem for problem in problems))


if __name__ == "__main__":
    unittest.main()
