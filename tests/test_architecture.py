"""Freio de arquitetura do Redemoinho (dívida declarada no `ARCH.md`).

Reprova o que o `arch-format.md` exige: as seções mínimas do `ARCH.md` na ordem,
toda pasta de código citada na seção Pastas e nenhum import de módulo entre
pastas na direção proibida. Também cobra a ficha `ARCH.md` de cada pasta, para
o detalhe que saiu da raiz não sumir. Só `unittest` e stdlib: sem
dependência nova.

, também é o freio de tamanho de arquivo: arquivo-fonte
(`.py`, `.sh`, `.bash`, `.js`, `.mjs`, `.java`, `.kt`) com mais de 600 linhas reprova, e a saída
é quebrar em módulos, não acrescentar exceção. Os arquivos que já passavam do
limite antes do freio ficam em `SIZE_EXCEPTIONS` com o teto congelado de hoje;
cada exceção só pode encolher, e entrada obsoleta (arquivo sumiu ou já cabe em
600) reprova para sair no mesmo commit., arquivo sob pasta
oculta de código (`.local`, `.config`) entra na conta; só pasta gerada, cache ou
ambiente local fica fora.

Leitura e escrita de arquivo continuam permitidas; o freio olha o import de
módulo, não o caminho. A exceção do `tools/desktop/redemoinho-cli/secrets` (ler e escrever
`instance/dotfiles/secrets.enc.yaml`) é acesso por caminho, então não precisa de
allowlist de import.
"""

from __future__ import annotations

import ast
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCH = ROOT / "docs" / "architecture.md"

# Títulos exatos, nesta ordem (`~/.local/share/ai-workspace/harness/arch-format.md`).
REQUIRED_SECTIONS = (
    "## Pastas",
    "## Direção de dependência",
    "## Dono único por efeito",
    "## Eventos",
    "## Ciclo de vida do agente",
    "## Adaptadores de agente",
    "## Integração externa",
    "## Config e estado",
    "## Idioma e contratos",
    "## Dívidas conhecidas",
    "## Manutenção",
)

# Pastas de código de topo que precisam aparecer na seção Pastas.
CODE_DIRS = ("apps", "brand", "deps", "dotfiles", "services", "tools")

# Human-readable indexes for the repository's main layers.
LAYER_DOCS = {
    "ansible": "ansible",
    "apps": "apps",
    "brand": "brand",
    "dotfiles": "dotfiles",
    "services": "services",
    "tools": "tools",
    "workshop": "workshop",
}

# Import de módulo proibido por pasta, na direção declarada no `ARCH.md`.
FORBIDDEN_IMPORTS = {
    "brand": {"apps", "dotfiles", "services", "tools"},
    "apps": {"dotfiles", "services", "tools"},
    "dotfiles": {"apps", "services", "tools"},
    "services": {"apps", "brand", "tools"},
    "tools": {"apps", "brand", "dotfiles", "services"},
    "ansible": {"apps", "brand", "dotfiles", "services", "tools"},
}

# Pasta gerada, ambiente local, cache ou instância privada: não é código-fonte da pasta.
# `instance/` é outro repo (gitignored), montado dentro do checkout só para uso local.
# Pasta oculta de código (`.local`, `.config`) NÃO entra aqui: o freio de tamanho conta
# o arquivo.
IGNORED_PARTS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    "build",
    "dist",
    "node_modules",
    "vendor",  # código de terceiros copiado sem alteração e com versão fixa (tools/desktop/redemoinho-cli/3d/viewer/vendor)
    "instance",
    "media",
    "games",
    "extras",
}
# Ignorada só na raiz: sessões da IA para a pessoa (gitignorada, 0700, criada sob demanda;
# docs/architecture.md). Mais fundo, `backlog/` é código (`features/backlog/`).
ROOT_IGNORED_PARTS = {"backlog"}

# Freio de tamanho: limite por arquivo-fonte, acima disso quebra em módulo.
SIZE_LIMIT = 600
SOURCE_SUFFIXES = {".py", ".sh", ".bash", ".js", ".mjs", ".java", ".kt"}

# Teto congelado dos arquivos que já passavam do limite antes do freio.
# Só encolhe: entrada que já cabe em SIZE_LIMIT ou cujo arquivo sumiu reprova.
SIZE_EXCEPTIONS = {
    "tests/tools/desktop/redemoinho-cli/test_installer.py": 1154,
    "apps/brand-generator/desktop/make_icon_theme.py": 696,
    "tools/desktop/redemoinho-cli/deploy/desktop/render.py": 770,
    "tests/tools/desktop/redemoinho-cli/deploy/desktop/test_render.py": 638,
    "apps/panel/android/src/stream/redemoinho/panel/MainActivity.java": 784,
}

# `brand/` guarda só dado (config, imagem e markdown). Código executável mora em
# `apps/brand-generator/`. A allowlist nasce vazia e só encolheria se houvesse
# dívida; hoje não há.
BRAND_CODE_ALLOWLIST: frozenset[str] = frozenset()
BRAND_CODE_SUFFIXES = {".py", ".sh"}

# `ansible/` declara a máquina: playbooks, roles, tasks, templates e a config/estado em
# `ansible/files/`. Código executável de deploy mora em `tools/desktop/redemoinho-cli/deploy/`;
# os payloads de máquina em `files/` (inclusive `bin/` e scripts de apoio) são estado
# declarado, não lógica do controlador. A allowlist nasce vazia e só encolheria.
ANSIBLE_CODE_ALLOWLIST: frozenset[str] = frozenset()
ANSIBLE_CODE_SUFFIXES = {".py", ".sh"}
ANSIBLE_PAYLOAD_DIRS = {"files"}
# `ansible/files/` tem uma pasta por máquina e nada mais (layer-032).
ANSIBLE_FILES_HOSTS = {"desktop", "nas", "vps"}
# Cabeçalho da tabela de `## Dívidas conhecidas`: toda dívida diz motivo e direção (har-147).
DEBT_HEADER = ("dívida", "motivo", "direção da correção")


def section_titles(text: str) -> list[str]:
    """Títulos de nível 2 na ordem em que aparecem."""
    return [line.strip() for line in text.splitlines() if line.startswith("## ")]


def section_body(text: str, title: str) -> str:
    """Corpo de uma seção, até o próximo título de nível 2."""
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == title)
    except StopIteration:
        return ""
    body: list[str] = []
    for line in lines[start + 1:]:
        if line.startswith("## "):
            break
        body.append(line)
    return "\n".join(body)


def section_problems(text: str) -> list[str]:
    """Seções mínimas ausentes ou fora da ordem."""
    titles = section_titles(text)
    problems = [f"seção ausente: {title}" for title in REQUIRED_SECTIONS if title not in titles]
    present = [title for title in titles if title in REQUIRED_SECTIONS]
    if not problems and present != list(REQUIRED_SECTIONS):
        problems.append(
            "seções fora da ordem: " + " -> ".join(present)
        )
    return problems


def unlisted_code_dirs(text: str) -> list[str]:
    """Pastas de código de topo que não aparecem na seção Pastas."""
    body = section_body(text, "## Pastas")
    return [
        name
        for name in CODE_DIRS
        if not re.search(rf"(?<![\w-]){re.escape(name)}/", body)
    ]


def imported_roots(tree: ast.AST) -> list[tuple[str, int]]:
    """(módulo de topo, linha) dos imports absolutos do arquivo."""
    roots: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.extend((alias.name.split(".")[0], node.lineno) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.append((node.module.split(".")[0], node.lineno))
    return roots


def python_files(folder: Path) -> list[Path]:
    """Arquivos .py da pasta, sem pasta gerada, cache ou ambiente local."""
    if not folder.is_dir():
        return []
    files: list[Path] = []
    for path in sorted(folder.rglob("*.py")):
        relative = path.relative_to(folder)
        if any(part in IGNORED_PARTS for part in relative.parts):
            continue
        files.append(path)
    return files


def import_problems(base: Path) -> list[str]:
    """Imports de módulo na direção proibida entre pastas."""
    problems: list[str] = []
    for layer, forbidden in FORBIDDEN_IMPORTS.items():
        for path in python_files(base / layer):
            relative = path.relative_to(base)
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (OSError, SyntaxError) as exc:
                problems.append(f"{relative}: não parseia ({exc})")
                continue
            for root, line in imported_roots(tree):
                if root in forbidden:
                    problems.append(
                        f"{relative}:{line}: importa `{root}` (proibido em `{layer}/`)"
                    )
    return problems


def source_files(base: Path) -> list[Path]:
    """Arquivos-fonte do repo, sem pasta gerada, cache ou ambiente local.

    Pasta oculta de código (`.local`, `.config`) entra na conta: o freio de tamanho
    não tem ponto cego por causa do ponto no nome.
    """
    files: list[Path] = []
    for path in sorted(base.rglob("*")):
        if not path.is_file() or path.suffix not in SOURCE_SUFFIXES:
            continue
        relative = path.relative_to(base)
        if any(part in IGNORED_PARTS for part in relative.parts) or relative.parts[0] in ROOT_IGNORED_PARTS:
            continue
        files.append(path)
    return files


def line_count(path: Path) -> int:
    """Linhas como o `wc -l`: conta quebras de linha no conteúdo bruto."""
    return path.read_bytes().count(b"\n")


def size_problems(
    base: Path,
    exceptions: dict[str, int] | None = None,
) -> list[str]:
    """Arquivo-fonte acima do limite, exceção estourada ou obsoleta."""
    if exceptions is None:
        exceptions = SIZE_EXCEPTIONS
    problems: list[str] = []
    present: set[str] = set()
    for path in source_files(base):
        relative = path.relative_to(base).as_posix()
        present.add(relative)
        lines = line_count(path)
        if relative in exceptions:
            ceiling = exceptions[relative]
            if lines > ceiling:
                problems.append(
                    f"{relative}: {lines} linhas estoura a exceção de {ceiling}; "
                    "quebre em módulos, a exceção só encolhe"
                )
            elif lines <= SIZE_LIMIT:
                problems.append(
                    f"{relative}: {lines} linhas já cabe em {SIZE_LIMIT}; "
                    "remova a exceção obsoleta"
                )
        elif lines > SIZE_LIMIT:
            problems.append(
                f"{relative}: {lines} linhas passa de {SIZE_LIMIT}; "
                "quebre em módulos de uma responsabilidade"
            )
    for relative in sorted(exceptions):
        if relative not in present:
            problems.append(
                f"{relative}: exceção de tamanho sem arquivo; "
                "remova a entrada obsoleta"
            )
    return problems


def brand_code_problems(
    base: Path,
    allowlist: frozenset[str] | None = None,
) -> list[str]:
    """Arquivo executável (`.py`, `.sh` ou `Makefile`) sob `brand/`, fora da allowlist."""
    if allowlist is None:
        allowlist = BRAND_CODE_ALLOWLIST
    brand = base / "brand"
    found: set[str] = set()
    if brand.is_dir():
        for path in sorted(brand.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(base)
            if any(part in IGNORED_PARTS for part in relative.parts):
                continue
            if path.suffix in BRAND_CODE_SUFFIXES or path.name == "Makefile":
                found.add(relative.as_posix())
    problems = [
        f"{relative}: código em brand/; mova para apps/brand-generator/"
        for relative in sorted(found - set(allowlist))
    ]
    problems.extend(
        f"{relative}: allowlist de código em brand/ sem arquivo; remova a entrada"
        for relative in sorted(set(allowlist) - found)
    )
    return problems


def ansible_code_problems(
    base: Path,
    allowlist: frozenset[str] | None = None,
) -> list[str]:
    """Código executável de deploy sob `ansible/` fora da allowlist.

    `ansible/files/` (inclusive `bin/`) e `ansible/roles/*/files/` são payload/estado da
    máquina, declarados e instalados; o freio olha a lógica do controlador.
    """
    if allowlist is None:
        allowlist = ANSIBLE_CODE_ALLOWLIST
    ansible = base / "ansible"
    found: set[str] = set()
    if ansible.is_dir():
        for path in sorted(ansible.rglob("*")):
            if not path.is_file() or path.suffix not in ANSIBLE_CODE_SUFFIXES:
                continue
            relative = path.relative_to(base)
            if any(part in IGNORED_PARTS for part in relative.parts):
                continue
            within = path.relative_to(ansible).parts
            if within and within[0] in ANSIBLE_PAYLOAD_DIRS:
                continue
            if len(within) >= 3 and within[0] == "roles" and within[2] == "files":
                continue
            found.add(relative.as_posix())
    problems = [
        f"{relative}: código em ansible/; mova a lógica de deploy para tools/desktop/redemoinho-cli/deploy/"
        for relative in sorted(found - set(allowlist))
    ]
    problems.extend(
        f"{relative}: allowlist de código em ansible/ sem arquivo; remova a entrada"
        for relative in sorted(set(allowlist) - found)
    )
    return problems


def ansible_files_problems(base: Path) -> list[str]:
    """Entrada de `ansible/files/` que não é pasta de máquina (desktop, nas, vps)."""
    files = base / "ansible" / "files"
    if not files.is_dir():
        return []
    return [
        f"ansible/files/{entry.name}: só pasta de máquina ({', '.join(sorted(ANSIBLE_FILES_HOSTS))})"
        for entry in sorted(files.iterdir())
        if entry.name not in IGNORED_PARTS
        and not (entry.is_dir() and entry.name in ANSIBLE_FILES_HOSTS)
    ]


def debt_problems(text: str) -> list[str]:
    """Linha de `## Dívidas conhecidas` sem motivo ou sem direção da correção."""
    rows = [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in section_body(text, "## Dívidas conhecidas").splitlines()
        if line.strip().startswith("|")
    ]
    if not rows or tuple(rows[0]) != DEBT_HEADER:
        return [f"tabela de dívidas sem o cabeçalho {' | '.join(DEBT_HEADER)}"]
    return [
        f"dívida sem motivo ou direção: {' | '.join(row)}"
        for row in rows[2:]
        if len(row) != len(DEBT_HEADER) or not all(row)
    ]


class ArchitectureDocument(unittest.TestCase):
    """A projeção de arquitetura existe, tem as seções mínimas e cobre as pastas de código."""

    def setUp(self):
        if not ARCH.is_file():
            self.fail(f"docs/architecture.md ausente em {ROOT}")
        self.text = ARCH.read_text(encoding="utf-8")

    def test_required_sections_in_order(self):
        problems = section_problems(self.text)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_code_dirs_listed_in_layers(self):
        missing = unlisted_code_dirs(self.text)
        self.assertEqual(
            missing,
            [],
            "pasta de código fora da seção Pastas: " + ", ".join(missing),
        )

    def test_every_debt_has_reason_and_direction(self):
        problems = debt_problems(self.text)
        self.assertEqual(problems, [], "\n".join(problems))


class LayerDocs(unittest.TestCase):
    """Each repository layer has a human-readable documentation index."""

    def test_layer_documentation_exists(self):
        for layer, document in LAYER_DOCS.items():
            path = ROOT / "docs" / layer / f"{document}.md"
            with self.subTest(layer=layer):
                self.assertTrue(path.is_file(), f"Missing human documentation: {path.relative_to(ROOT)}")


class LayerImports(unittest.TestCase):
    """Nenhum módulo de pasta importa outra na direção proibida."""

    def test_no_forbidden_cross_layer_imports(self):
        problems = import_problems(ROOT)
        self.assertEqual(problems, [], "\n".join(problems))


class BrandIsDataOnly(unittest.TestCase):
    """`brand/` não tem código: só config, imagem e markdown."""

    def test_no_code_under_brand(self):
        problems = brand_code_problems(ROOT)
        self.assertEqual(problems, [], "\n".join(problems))


class AnsibleIsDeclaration(unittest.TestCase):
    """`ansible/` declara a máquina; lógica executável de deploy mora em tools/."""

    def test_no_deploy_code_under_ansible(self):
        problems = ansible_code_problems(ROOT)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_files_only_per_host(self):
        problems = ansible_files_problems(ROOT)
        self.assertEqual(problems, [], "\n".join(problems))


class FileSize(unittest.TestCase):
    """Nenhum arquivo-fonte passa do limite sem exceção congelada."""

    def test_no_source_file_over_limit(self):
        problems = size_problems(ROOT)
        self.assertEqual(problems, [], "\n".join(problems))


class BrakeSelfTests(unittest.TestCase):
    """O freio reprova o defeito de propósito: vermelho antes de verde."""

    def test_missing_section_fails(self):
        text = "\n".join(REQUIRED_SECTIONS[1:])
        self.assertTrue(section_problems(text))

    def test_wrong_section_order_fails(self):
        titles = list(REQUIRED_SECTIONS)
        titles[1], titles[2] = titles[2], titles[1]
        self.assertTrue(section_problems("\n".join(titles)))

    def test_unlisted_code_dir_fails(self):
        text = "## Pastas\n\n`apps/` e `deps/arch/core.txt`\n"
        self.assertIn("brand", unlisted_code_dirs(text))

    def test_cross_layer_import_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "brand").mkdir()
            (base / "brand" / "leak.py").write_text("import tools.cli\n", encoding="utf-8")
            self.assertTrue(import_problems(base))

    def test_allowed_import_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "apps").mkdir()
            (base / "apps" / "ok.py").write_text("import brand\n", encoding="utf-8")
            self.assertEqual(import_problems(base), [])

    def test_code_under_brand_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            brand = base / "brand"
            brand.mkdir()
            for name in ("make_logo.py", "install.sh", "Makefile"):
                (brand / name).write_text("x = 1\n", encoding="utf-8")
            problems = brand_code_problems(base, frozenset())
            self.assertEqual(len(problems), 3, "\n".join(problems))
            self.assertTrue(all("brand/" in problem for problem in problems))

    def test_data_under_brand_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            brand = base / "brand"
            brand.mkdir()
            (brand / "tokens.json").write_text("{}\n", encoding="utf-8")
            (brand / "redemoinho.svg").write_text("<svg/>\n", encoding="utf-8")
            (brand / "readme.md").write_text("ok\n", encoding="utf-8")
            self.assertEqual(brand_code_problems(base, frozenset()), [])

    def test_code_under_ansible_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "ansible" / "scripts" / "vps").mkdir(parents=True)
            (base / "ansible" / "scripts" / "vps" / "render.py").write_text("x = 1\n", encoding="utf-8")
            problems = ansible_code_problems(base, frozenset())
            self.assertEqual(len(problems), 1, "\n".join(problems))
            self.assertIn("ansible/scripts/vps/render.py", problems[0])

    def test_payload_scripts_under_ansible_files_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "ansible" / "files" / "desktop" / "bin").mkdir(parents=True)
            (base / "ansible" / "files" / "desktop" / "bin" / "tool.sh").write_text("x\n", encoding="utf-8")
            (base / "ansible" / "roles" / "panel" / "files").mkdir(parents=True)
            (base / "ansible" / "roles" / "panel" / "files" / "prepare.sh").write_text("x\n", encoding="utf-8")
            self.assertEqual(ansible_code_problems(base, frozenset()), [])

    def test_non_host_folder_under_ansible_files_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for name in ("desktop", "lib"):
                (base / "ansible" / "files" / name).mkdir(parents=True)
            problems = ansible_files_problems(base)
            self.assertEqual(len(problems), 1, "\n".join(problems))
            self.assertIn("ansible/files/lib", problems[0])

    def test_debt_without_direction_fails(self):
        table = "| dívida | motivo | direção da correção |\n|---|---|---|\n| a | b | c |\n| x | y |  |\n"
        problems = debt_problems("## Dívidas conhecidas\n\n" + table)
        self.assertEqual(len(problems), 1, "\n".join(problems))
        self.assertIn("x | y", problems[0])

    def test_new_large_file_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "big.py").write_text("x = 1\n" * (SIZE_LIMIT + 1), encoding="utf-8")
            problems = size_problems(base, {})
            self.assertTrue(problems)
            self.assertIn("big.py", problems[0])

    def test_java_and_kotlin_count_toward_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for name in ("Big.java", "Big.kt"):
                (base / name).write_text("x\n" * (SIZE_LIMIT + 1), encoding="utf-8")
            problems = size_problems(base, {})
            self.assertEqual(len(problems), 2, "\n".join(problems))
            self.assertTrue(any("Big.java" in problem for problem in problems))
            self.assertTrue(any("Big.kt" in problem for problem in problems))

    def test_large_file_under_hidden_code_dir_fails(self):
        # `.local` e `.config` são código: o ponto no nome não esconde o arquivo.
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for folder in (".local/bin", ".config/bin"):
                path = base / folder / "big.py"
                path.parent.mkdir(parents=True)
                path.write_text("x = 1\n" * (SIZE_LIMIT + 1), encoding="utf-8")
            problems = size_problems(base, {})
            self.assertEqual(
                sorted(problems),
                [
                    f".config/bin/big.py: {SIZE_LIMIT + 1} linhas passa de {SIZE_LIMIT}; "
                    "quebre em módulos de uma responsabilidade",
                    f".local/bin/big.py: {SIZE_LIMIT + 1} linhas passa de {SIZE_LIMIT}; "
                    "quebre em módulos de uma responsabilidade",
                ],
            )

    def test_generated_and_cache_dirs_stay_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for folder in (".git", ".venv", ".pytest_cache", ".ruff_cache",
                           "__pycache__", "build", "dist", "node_modules", "instance"):
                path = base / folder / "big.py"
                path.parent.mkdir(parents=True)
                path.write_text("x = 1\n" * (SIZE_LIMIT + 1), encoding="utf-8")
            self.assertEqual(size_problems(base, {}), [])

    def test_grown_exception_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "big.py").write_text("x = 1\n" * (SIZE_LIMIT + 2), encoding="utf-8")
            problems = size_problems(base, {"big.py": SIZE_LIMIT + 1})
            self.assertTrue(problems)
            self.assertIn("big.py", problems[0])

    def test_obsolete_exception_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            problems = size_problems(base, {"gone.py": SIZE_LIMIT + 1})
            self.assertTrue(any("gone.py" in problem for problem in problems))
            (base / "small.py").write_text("x = 1\n" * SIZE_LIMIT, encoding="utf-8")
            problems = size_problems(base, {"small.py": SIZE_LIMIT + 1})
            self.assertTrue(any("small.py" in problem for problem in problems))

    def test_exception_within_ceiling_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "big.py").write_text("x = 1\n" * (SIZE_LIMIT + 1), encoding="utf-8")
            self.assertEqual(size_problems(base, {"big.py": SIZE_LIMIT + 1}), [])


if __name__ == "__main__":
    unittest.main()
