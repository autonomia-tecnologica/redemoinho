"""Freio de arquitetura do Redemoinho (dívida declarada no `ARCH.md`).

Reprova o que o `arch-format.md` exige: as seções mínimas do `ARCH.md` na ordem,
toda pasta de código citada na seção Camadas e nenhum import de módulo entre
camadas na direção proibida. Também cobra a ficha `ARCH.md` de cada camada, para
o detalhe que saiu da raiz não sumir (). Só `unittest` e stdlib: sem
dependência nova.

Desde o , também é o freio de tamanho de arquivo: arquivo-fonte
(`.py`, `.sh`, `.bash`, `.js`, `.mjs`) com mais de 600 linhas reprova, e a saída
é quebrar em módulos, não acrescentar exceção. Os 7 arquivos que já passavam do
limite antes do freio ficam em `SIZE_EXCEPTIONS` com o teto congelado de hoje;
cada exceção só pode encolher, e entrada obsoleta (arquivo sumiu ou já cabe em
600) reprova para sair no mesmo commit. Desde o , arquivo sob pasta
oculta de código (`.local`, `.config`) entra na conta; só pasta gerada, cache ou
ambiente local fica fora.

Leitura e escrita de arquivo continuam permitidas; o freio olha o import de
módulo, não o caminho. A exceção do `tools/secrets` (ler e escrever
`dotfiles/secrets.enc.yaml`) é acesso por caminho, então não precisa de
allowlist de import.

Desde o , também é o freio de root de máquina no público: caminho de
`/etc`, cloud-init, sudoers ou unit de sistema em `hosts/` reprova, e só a
instância (`instance/`, fora do git do público) pode carregá-lo. O que já
existia no público fica em `MACHINE_ROOT_EXCEPTIONS`; cada fatia esvazia a
lista e entrada obsoleta reprova, no mesmo padrão da allowlist de tamanho.
"""

from __future__ import annotations

import ast
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCH = ROOT / "ARCH.md"

# Títulos exatos, nesta ordem (`~/.local/share/ai-workspace/harness/arch-format.md`).
REQUIRED_SECTIONS = (
    "## Camadas",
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

# Pastas de código de topo que precisam aparecer na seção Camadas.
CODE_DIRS = ("apps", "brand", "deps", "dotfiles", "hosts", "services", "tools")

# Fichas de camada: a raiz aponta e o detalhe mora na pasta ().
LAYER_DOCS = ("apps", "brand", "dotfiles", "hosts", "services", "tools", "workshop")

# Núcleo que toda ficha de camada declara, além das seções próprias.
LAYER_DOC_SECTIONS = (
    "## Responsabilidade",
    "## Proibido",
    "## Donos de efeito",
    "## Caminhos-chave",
)

# Import de módulo proibido por camada, na direção declarada no `ARCH.md`.
FORBIDDEN_IMPORTS = {
    "brand": {"apps", "dotfiles", "hosts", "services", "tools"},
    "apps": {"dotfiles", "tools"},
    "dotfiles": {"apps"},
    "services": {"hosts"},
    "tools": {"apps", "brand", "dotfiles", "services"},
}

# Pasta gerada, ambiente local, cache ou instância privada: não é código-fonte da camada.
# `instance/` é outro repo (gitignored), montado dentro do checkout só para uso local.
# Pasta oculta de código (`.local`, `.config`) NÃO entra aqui: o freio de tamanho conta
# o arquivo ().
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
    "instance",
    "media",
    "games",
}

# Freio de tamanho (): limite por arquivo-fonte, acima disso quebra em módulo.
SIZE_LIMIT = 600
SOURCE_SUFFIXES = {".py", ".sh", ".bash", ".js", ".mjs"}

# Teto congelado dos 7 arquivos que já passavam do limite antes do freio ().
# Só encolhe: entrada que já cabe em SIZE_LIMIT ou cujo arquivo sumiu reprova.
SIZE_EXCEPTIONS = {
    "tools/redemoinho-cli/src/installer.py": 1598,
    "tools/redemoinho-cli/tests/test_installer.py": 1154,
    "services/vm-vpn/tests/test_vm_vpn_lib.py": 916,
    "tools/redemoinho-cli/security/gate.py": 760,
    "services/vm-vpn/vm_vpn_lib.py": 706,
    "brand/make_icon_theme.py": 696,
    "hosts/desktop/scripts/tests/test_render.py": 623,
}

# Root de máquina no público (): instalação com root, usuário de sistema,
# unit, `/etc` e comando privilegiado nascem e ficam na instância (`instance/`),
# nunca no repo público. A lista congela o que já existia no público; só encolhe,
# e entrada obsoleta reprova para sair no mesmo commit (padrão de SIZE_EXCEPTIONS).
MACHINE_ROOT_EXCEPTIONS = {
    "hosts/vps/cloud-init/bootstrap.sh",
    "hosts/vps/cloud-init/config-restart.sh",
    "hosts/vps/cloud-init/units/infra-sync.service",
    "hosts/vps/cloud-init/units/infra-sync.timer",
    "hosts/vps/cloud-init/units/watch-nas.service",
    "hosts/vps/cloud-init/units/watch-nas.timer",
    "hosts/vps/cloud-init/user-data.yaml",
    "hosts/vps/host/sudoers.d/watch-nas",
    "hosts/desktop/etc/default/grub",
    "hosts/desktop/etc/nftables.conf",
    "hosts/desktop/etc/polkit-1/rules.d/49-vm-vpn.rules",
    "hosts/desktop/etc/sunshine/apps.json",
    "hosts/desktop/etc/sunshine/sunshine.conf",
    "hosts/desktop/systemd/alerts-daemon.service",
    "hosts/desktop/systemd/backup-mount.service",
    "hosts/desktop/systemd/caddy-sync.service",
    "hosts/desktop/systemd/caddy-sync.timer",
    "hosts/desktop/systemd/caddy.service",
    "hosts/desktop/systemd/gamer-session.service",
    "hosts/desktop/systemd/opencode.service",
    "hosts/desktop/systemd/spotdl-meta.service",
    "hosts/desktop/systemd/sunshine.service",
    "hosts/desktop/systemd/torrents-mount.service",
    "hosts/desktop/systemd/torrent-client-tunnel.service",
    "hosts/nas/etc/crypttab",
    "hosts/nas/etc/docker/daemon.json",
    "hosts/nas/etc/nftables.conf",
    "hosts/nas/etc/resolv.conf.head",
    "hosts/nas/etc/ssh/sshd_config.d/10-sem-senha.conf",
    "hosts/nas/etc/sudoers.d/nas",
    "hosts/nas/etc/systemd/system/nas-dns-ll.service",
    "hosts/nas/etc/systemd/system/nftables.service.d/nas.conf",
    "hosts/nas/systemd/watch-vps.service",
    "hosts/nas/systemd/watch-vps.timer",
}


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
    """Pastas de código de topo que não aparecem na seção Camadas."""
    body = section_body(text, "## Camadas")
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
    """Imports de módulo na direção proibida entre camadas."""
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
    não tem ponto cego por causa do ponto no nome ().
    """
    files: list[Path] = []
    for path in sorted(base.rglob("*")):
        if not path.is_file() or path.suffix not in SOURCE_SUFFIXES:
            continue
        relative = path.relative_to(base)
        if any(part in IGNORED_PARTS for part in relative.parts):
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


def repo_files(base: Path) -> list[Path]:
    """Todo arquivo do repo, sem pasta gerada, cache ou ambiente local."""
    files: list[Path] = []
    for path in sorted(base.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(base)
        if any(part in IGNORED_PARTS for part in relative.parts):
            continue
        files.append(path)
    return files


def machine_root_reason(relative: str) -> str:
    """Motivo pelo qual o caminho é root de máquina, ou string vazia.

    Root de máquina é `/etc` de host, cloud-init, `sudoers.d` e unit de
    sistema (as user units de `systemd/user/` não entram).
    """
    parts = relative.split("/")
    if len(parts) >= 3 and parts[0] == "hosts" and parts[2] == "etc":
        return "arquivo de /etc de máquina"
    if len(parts) >= 3 and parts[0] == "hosts" and parts[2] == "cloud-init":
        return "arquivo de cloud-init de máquina"
    if "sudoers.d" in parts:
        return "regra de sudoers"
    if parts[0] == "hosts" and "systemd" in parts:
        index = parts.index("systemd")
        if index + 1 < len(parts) and parts[index + 1] != "user":
            return "unit de sistema"
    return ""


def machine_root_problems(
    base: Path,
    exceptions: set[str] | None = None,
) -> list[str]:
    """Root de máquina novo no público ou exceção congelada obsoleta."""
    if exceptions is None:
        exceptions = MACHINE_ROOT_EXCEPTIONS
    problems: list[str] = []
    present: set[str] = set()
    for path in repo_files(base):
        relative = path.relative_to(base).as_posix()
        reason = machine_root_reason(relative)
        if not reason:
            continue
        present.add(relative)
        if relative not in exceptions:
            problems.append(
                f"{relative}: {reason}; root de máquina nasce e fica na instância"
            )
    for relative in sorted(exceptions):
        if relative not in present:
            problems.append(
                f"{relative}: exceção sem root de máquina no público; "
                "remova a entrada obsoleta"
            )
    return problems


class ArchitectureDocument(unittest.TestCase):
    """O `ARCH.md` existe, tem as seções mínimas e cobre as pastas de código."""

    def setUp(self):
        if not ARCH.is_file():
            self.fail(f"ARCH.md ausente em {ROOT}")
        self.text = ARCH.read_text(encoding="utf-8")

    def test_required_sections_in_order(self):
        problems = section_problems(self.text)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_code_dirs_listed_in_layers(self):
        missing = unlisted_code_dirs(self.text)
        self.assertEqual(
            missing,
            [],
            "pasta de código fora da seção Camadas: " + ", ".join(missing),
        )


class LayerDocs(unittest.TestCase):
    """Cada camada de código tem a ficha própria com o detalhe que saiu da raiz."""

    def test_layer_docs_exist_with_core_sections(self):
        for layer in LAYER_DOCS:
            path = ROOT / "docs" / layer / "ARCH.md"
            with self.subTest(layer=layer):
                self.assertTrue(path.is_file(), f"docs/{layer}/ARCH.md ausente")
                text = path.read_text(encoding="utf-8")
                for title in LAYER_DOC_SECTIONS:
                    self.assertIn(title, text, f"docs/{layer}/ARCH.md sem `{title}`")


class LayerImports(unittest.TestCase):
    """Nenhum módulo de camada importa outra na direção proibida."""

    def test_no_forbidden_cross_layer_imports(self):
        problems = import_problems(ROOT)
        self.assertEqual(problems, [], "\n".join(problems))


class FileSize(unittest.TestCase):
    """Nenhum arquivo-fonte passa do limite sem exceção congelada ()."""

    def test_no_source_file_over_limit(self):
        problems = size_problems(ROOT)
        self.assertEqual(problems, [], "\n".join(problems))


class MachineRoot(unittest.TestCase):
    """Nenhum root de máquina novo no público; a instância é a origem ()."""

    def test_no_machine_root_in_public(self):
        problems = machine_root_problems(ROOT)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_allowlist_matches_public(self):
        # Sem sobra: toda entrada congelada ainda é root de máquina no público.
        # Sem falta: todo root de máquina existente está na allowlist.
        present = {
            path.relative_to(ROOT).as_posix()
            for path in repo_files(ROOT)
            if machine_root_reason(path.relative_to(ROOT).as_posix())
        }
        self.assertEqual(present, set(MACHINE_ROOT_EXCEPTIONS))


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
        text = "## Camadas\n\n`apps/` e `deps/arch.txt`\n"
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

    def test_new_large_file_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "big.py").write_text("x = 1\n" * (SIZE_LIMIT + 1), encoding="utf-8")
            problems = size_problems(base, {})
            self.assertTrue(problems)
            self.assertIn("big.py", problems[0])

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

    def test_new_machine_root_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for relative in (
                "hosts/new/etc/ssh/sshd_config",
                "hosts/new/etc/sudoers.d/new",
                "hosts/new/cloud-init/user-data.yaml",
                "hosts/new/systemd/new.service",
                "hosts/new/host/sudoers.d/new",
            ):
                path = base / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("", encoding="utf-8")
            problems = machine_root_problems(base, set())
            self.assertEqual(len(problems), 5, "\n".join(problems))
            self.assertTrue(all("root de máquina" in problem for problem in problems))

    def test_user_unit_and_plain_file_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for relative in (
                "hosts/new/systemd/user/service.service",
                "hosts/new/systemd/user/service.service.d/new.conf",
                "hosts/new/README.md",
                "services/new/etc/app.conf",
            ):
                path = base / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("", encoding="utf-8")
            self.assertEqual(machine_root_problems(base, set()), [])

    def test_obsolete_machine_root_exception_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            problems = machine_root_problems(base, {"hosts/gone/etc/old.conf"})
            self.assertTrue(
                any("obsoleta" in problem for problem in problems), problems
            )

    def test_machine_root_exception_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            path = base / "hosts/new/etc/old.conf"
            path.parent.mkdir(parents=True)
            path.write_text("", encoding="utf-8")
            self.assertEqual(
                machine_root_problems(base, {"hosts/new/etc/old.conf"}), []
            )


if __name__ == "__main__":
    unittest.main()
