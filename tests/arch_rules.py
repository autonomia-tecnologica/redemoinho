"""Freios novos de colocação e segurança do contrato (`## Freios` do `ARCH.md`).

Regras de desenho que reprovam sem depender de julgamento: taxonomia de pasta,
markdown fora de `docs/`, caminho fixo de usuário, segredo versionado, tag de
imagem exata e link relativo quebrado. Só `unittest` e stdlib.

Cada allowlist congela o que já existia antes do freio e só encolhe: entrada
obsoleta reprova para sair no mesmo commit. As funções recebem a lista de
arquivos versionados (`tracked_paths`) para o meta-teste poder exercitá-las
num diretório temporário sem git.
"""

from __future__ import annotations

import ast
import re
import subprocess
from pathlib import Path

from layer_shape import (  # noqa: F401  (reexporta o freio de estrutura)
    LAYER_ALLOWED_DIRS,
    LAYER_FORBIDDEN_DIRS,
    LAYER_ROOT_ALLOWLIST,
    SHAPED_LAYERS,
    layer_root_entries,
    layer_shape_problems,
)
from test_architecture import (
    IGNORED_PARTS,
    ROOT_IGNORED_PARTS,
    section_body,
)

SOURCE_SUFFIXES = {".py", ".sh", ".bash", ".js", ".mjs"}

# Toda pasta de topo versionada precisa de um tipo aqui. `layer` exige documentação
# humana em `docs/<pasta>/<pasta>.md`, `deps` exige `docs/deps.md`, `automation`
# não tem doc própria e `docs` é a raiz da documentação. Pasta fora do mapa
# reprova: classificar é o que impede a raiz de virar depósito. A Oficina não
# tem pasta de topo: o conteúdo dela é só documentação, em `docs/workshop/`.
TAXONOMY: dict[str, tuple[str, str | None]] = {
    "ansible": ("layer", "docs/ansible/ansible.md"),
    "apps": ("layer", "docs/apps/apps.md"),
    "brand": ("layer", "docs/brand/brand.md"),
    "decisions": ("data", "decisions/readme.md"),
    "deps": ("deps", "docs/deps.md"),
    "docs": ("docs", None),
    "dotfiles": ("layer", "docs/dotfiles/dotfiles.md"),
    "hosts": ("layer", "docs/ansible/machines.md"),
    "services": ("layer", "docs/services/services.md"),
    "tests": ("automation", None),
    "tools": ("layer", "docs/tools/tools.md"),
    ".github": ("automation", None),
    ".githooks": ("automation", None),
}

# Markdown só na raiz (MANIFESTO, README, ARCH, SECURITY) e em docs/. Entrada obsoleta reprova.
MARKDOWN_ALLOWLIST = {
    "MANIFESTO.md": "visão do dono, de onde o resto deriva",
    "ARCH.md": "entrada de arquitetura e segurança da raiz",
    "README.md": "índice e entrada do projeto",
    "SECURITY.md": "modelo de ameaça do ambiente",
    "AGENTS.md": "entrypoint dos agentes; só aponta para o MANIFESTO, o ARCH e o README",
    "CLAUDE.md": "entrypoint exigido pelo Claude Code; só aponta para o AGENTS.md",
    "dotfiles/home/.claude/claude.md": "entrypoint do kit de restauração; só aponta para o AGENTS.md",
    "brand/readme.md": "índice da pasta de marca, ao lado do dado que descreve",
    "brand/identity/readme.md": "índice da identidade, ao lado dos SVGs e do dado",
    "brand/identity/autonomia/readme.md": "documento da marca Autonomia ao lado do dado dela",
    "brand/identity/redemoinho/readme.md": "documento da marca Redemoinho ao lado do dado dela",
    "brand/identity/typography/readme.md": "documento da tipografia ao lado do dado dela",
    "services/nas/netmap/proto/readme.md": "protótipo isolado do mapa isométrico; instruções ao lado do código",
    "decisions/readme.md": "contrato do estado de decisões ao lado dos dados que descreve",
    "decisions/calibration.md": "critério de nível das decisões ao lado do estado que calibra",
    "decisions/archive/readme.md": "índice do arquivo morto de decisões",
}

# Caminho fixo de usuário ou de máquina. `/srv/` é caminho da máquina e o
# `ansible/files/` é o dono dele; fora disso a exceção fica declarada aqui.
# `~` literal em Python não expande sozinho, então também entra na conta; em
# shell o `~` expande e não vira caminho fixo. Entrada obsoleta reprova.
FIXED_PATH_ALLOWLIST = {
    "ansible/files/vps/cloud-init/bootstrap.sh": "cria o usuário admin da VPS em /home/admin",
    "tools/desktop/redemoinho-cli/deploy/nas/test-mirror.sh": "compara as user units reais em /home/admin",
    "services/nas/backup/bin/backup-vps-remote.py": "roda na VPS, onde /srv é a raiz do deploy",
    "services/nas/cups/bin/install.sh": "mensagem de erro cita o clone em /srv/redemoinho",
    "ansible/files/desktop/bin/alerts-daemon.py": "o shell gerado expande ~ no ambiente do usuário",
}

# Nome de segredo versionado. Nenhuma exceção: cofre, cifrado ou não, mora na instância.
SECRET_ALLOWLIST: dict[str, str] = {}

# Classes que rodam o próprio freio e o meta-teste, não uma regra do mapa.
META_CLASSES = {"BrakeSelfTests", "ContractMap", "MapSelfTests"}

HOME_USER = re.compile(r"(?<![\w./$-])/home/([a-z_][\w.-]*)")
SRV_PATH = re.compile(r"(?<![\w./$-])/srv/")
EXACT_PATH = re.compile(r"^(?:~/\S*|/home/[a-z_][\w.-]*(?:/\S*)?|/srv/\S*)$")
SECRET_NAME = re.compile(r"(?:^|/)(?:\.env(?:\..+)?|id_(?:rsa|ed25519|ecdsa|dsa)|secrets\.enc\.ya?ml)$")
SECRET_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".keystore", ".jks", ".age", ".agekey", ".luks"}
EXACT_TAG = re.compile(r"^v?\d+\.\d+(?:\.\d+)*(?:[-.][A-Za-z0-9][\w.-]*)?$")

FENCED_CODE = re.compile(r"```.*?```", re.S)
INLINE_CODE = re.compile(r"`[^`\n]*`")
MARKDOWN_LINK = re.compile(r"!?\[[^\]]*\]\(\s*<?([^)>\s]+)>?(?:\s+\"[^\"]*\")?\s*\)")


def is_ignored(relative: str) -> bool:
    parts = Path(relative).parts
    return any(part in IGNORED_PARTS for part in parts) or parts[0] in ROOT_IGNORED_PARTS


def tracked_paths(base: Path) -> list[str]:
    """Arquivos versionados do repo, em caminho relativo POSIX.

    Fora de um repo git (diretório temporário do teste) cai para a leitura do
    diretório, com a mesma lista de pasta gerada e cache.
    """
    try:
        result = subprocess.run(
            ["git", "-C", str(base), "ls-files", "-z"],
            capture_output=True,
            check=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        result = None
    if result is not None and result.stdout:
        return [item for item in result.stdout.split("\0") if item]
    files: list[str] = []
    for path in sorted(base.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(base).as_posix()
        if not is_ignored(relative):
            files.append(relative)
    return files


def top_level_dirs(paths: list[str]) -> set[str]:
    """Pastas de topo que aparecem nos caminhos versionados."""
    return {relative.split("/", 1)[0] for relative in paths if "/" in relative}


def named_in_layers(arch_text: str, name: str) -> bool:
    """A pasta aparece como `nome/` na seção Pastas."""
    body = section_body(arch_text, "## Pastas")
    return bool(re.search(rf"(?<![\w-]){re.escape(name)}/", body))


def taxonomy_problems(
    base: Path,
    paths: list[str],
    arch_text: str,
    taxonomy: dict[str, tuple[str, str | None]] | None = None,
) -> list[str]:
    """Pasta de topo sem classificação, sem linha na Pastas ou sem o doc do tipo."""
    if taxonomy is None:
        taxonomy = TAXONOMY
    problems: list[str] = []
    present = top_level_dirs(paths)
    for name in sorted(present - set(taxonomy)):
        problems.append(f"{name}/: pasta de topo sem tipo no mapa de freios")
    for name, (kind, doc) in taxonomy.items():
        if name not in present:
            continue
        if kind in ("layer", "deps") and not named_in_layers(arch_text, name):
            problems.append(f"{name}/: sem linha na seção Pastas")
        if kind == "automation" and not named_in_layers(arch_text, name):
            problems.append(f"{name}/: automação sem linha na seção Pastas")
        if doc is None:
            continue
        path = base / doc
        if not path.is_file():
            problems.append(f"{name}/: falta o doc do tipo em {doc}")
            continue
    return problems


def markdown_outside_docs(paths: list[str]) -> set[str]:
    """Markdown versionado fora de `docs/`."""
    return {
        relative
        for relative in paths
        if relative.endswith(".md") and not relative.startswith("docs/")
    }


def markdown_outside_docs_problems(
    paths: list[str],
    allowlist: dict[str, str] | None = None,
) -> list[str]:
    """Markdown fora de docs/ sem allowlist, motivo ou com entrada obsoleta."""
    if allowlist is None:
        allowlist = MARKDOWN_ALLOWLIST
    problems: list[str] = []
    present = markdown_outside_docs(paths)
    for relative in sorted(present - set(allowlist)):
        problems.append(f"{relative}: markdown fora de docs/ sem allowlist e motivo")
    for relative, reason in sorted(allowlist.items()):
        if relative not in present:
            problems.append(
                f"{relative}: allowlist de markdown sem arquivo; remova a entrada"
            )
        if not reason.strip():
            problems.append(f"{relative}: allowlist de markdown sem motivo")
    return problems


def is_production_source(relative: str) -> bool:
    """Código de produção; fixture de teste não é caminho de máquina."""
    parts = relative.split("/")
    if "tests" in parts:
        return False
    name = parts[-1]
    return not name.startswith("test_") and Path(name).suffix in SOURCE_SUFFIXES


def _docstring_nodes(tree: ast.AST) -> set[int]:
    """Ids dos nós de docstring de módulo, classe e função."""
    ids: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(
            node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        body = node.body
        if (
            body
            and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)
        ):
            ids.add(id(body[0].value))
    return ids


def python_fixed_hits(text: str) -> list[tuple[int, str]]:
    """(linha, tipo) de caminho fixo em literal Python, fora de docstring."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    docstrings = _docstring_nodes(tree)
    hits: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
            continue
        if id(node) in docstrings or not EXACT_PATH.match(node.value):
            continue
        kind = "srv" if node.value.startswith("/srv/") else "home"
        hits.append((node.lineno, kind))
    return hits


def shell_fixed_hits(text: str) -> list[tuple[int, str]]:
    """(linha, tipo) de caminho fixo de usuário ou /srv em shell, fora de comentário."""
    hits: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("#"):
            continue
        kind = "home" if HOME_USER.search(line) else ""
        if not kind and SRV_PATH.search(line):
            kind = "srv"
        if kind:
            hits.append((number, kind))
    return hits


def fixed_path_hits(base: Path, relative: str) -> list[tuple[int, str]]:
    """Ocorrências de caminho fixo num arquivo de produção."""
    text = (base / relative).read_text(encoding="utf-8", errors="replace")
    if relative.endswith(".py"):
        hits = python_fixed_hits(text)
    elif relative.endswith((".sh", ".bash")):
        hits = shell_fixed_hits(text)
    else:
        hits = []
    if relative.startswith("ansible/files/"):
        hits = [item for item in hits if item[1] != "srv"]
    return hits


def fixed_path_offenders(
    base: Path,
    paths: list[str],
    allowlist: dict[str, str] | None = None,
) -> set[str]:
    """Arquivos de produção que violam o freio e não estão na allowlist."""
    if allowlist is None:
        allowlist = FIXED_PATH_ALLOWLIST
    return {
        relative
        for relative in paths
        if is_production_source(relative)
        and relative not in allowlist
        and fixed_path_hits(base, relative)
    }


def fixed_path_problems(
    base: Path,
    paths: list[str],
    allowlist: dict[str, str] | None = None,
) -> list[str]:
    """Caminho fixo novo ou allowlist obsoleta."""
    if allowlist is None:
        allowlist = FIXED_PATH_ALLOWLIST
    problems: list[str] = []
    present = {
        relative
        for relative in paths
        if is_production_source(relative) and fixed_path_hits(base, relative)
    }
    for relative in sorted(present - set(allowlist)):
        for line, kind in fixed_path_hits(base, relative):
            label = "/srv" if kind == "srv" else "caminho de usuário"
            problems.append(
                f"{relative}:{line}: {label} fixo; resolva pela raiz da pasta"
            )
    for relative, reason in sorted(allowlist.items()):
        if relative not in present:
            problems.append(
                f"{relative}: allowlist de caminho fixo sem violação; remova a entrada"
            )
        if not reason.strip():
            problems.append(f"{relative}: allowlist de caminho fixo sem motivo")
    return problems


# Escrita por dono: o código escreve no próprio domínio. Literal de outra
# pasta em chamada de escrita (`write_text`, `open` em modo escrita, `cp`,
# `install`, redirecionamento) reprova. O `tools/desktop/redemoinho-cli/secrets` passa por caminho
# dinâmico, não por literal. Entrada obsoleta reprova.
WRITE_ALLOWLIST: dict[str, str] = {}
LAYERS = {"apps", "brand", "dotfiles", "hosts", "services", "tools"}
WRITE_METHODS = {"write_text", "write_bytes", "mkdir", "unlink", "touch"}
WRITE_SOURCE_DEST = {"copy", "copy2", "copytree", "move", "rename", "replace"}
WRITE_SINGLE = {"remove", "rmtree"}
SHELL_DEST_LAST = {"cp", "mv", "install", "rsync", "ln"}
SHELL_ALL_DEST = {"mkdir", "rm", "tee", "touch", "truncate"}
REDIRECT = re.compile(r"(?<![<>&])>{1,2}\s*([^;&|\s]+)")


def layer_token(token: str) -> str:
    head = token.split("/", 1)[0]
    return head if head in LAYERS else ""


def _literal_paths(node: ast.AST) -> list[str]:
    return [
        item.value
        for item in ast.walk(node)
        if isinstance(item, ast.Constant)
        and isinstance(item.value, str)
        and layer_token(item.value)
    ]


def _open_writes(node: ast.Call) -> bool:
    mode = None
    if len(node.args) >= 2 and isinstance(node.args[1], ast.Constant):
        mode = node.args[1].value
    for keyword in node.keywords:
        if keyword.arg == "mode" and isinstance(keyword.value, ast.Constant):
            mode = keyword.value.value
    return isinstance(mode, str) and any(flag in mode for flag in "wax+")


def python_write_targets(text: str) -> list[tuple[int, str]]:
    """(linha, destino) de escrita com literal de pasta em Python."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    targets: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else ""
        if not name:
            name = func.id if isinstance(func, ast.Name) else ""
        receiver = func.value if isinstance(func, ast.Attribute) else None
        destinations: list[str] = []
        if name in WRITE_METHODS and receiver is not None:
            destinations = _literal_paths(receiver)
        elif name == "open" and _open_writes(node) and node.args:
            destinations = _literal_paths(node.args[0])
        elif name in WRITE_SOURCE_DEST and len(node.args) >= 2:
            destinations = _literal_paths(node.args[1])
        elif name in WRITE_SINGLE and node.args:
            destinations = _literal_paths(node.args[0])
        targets.extend((node.lineno, destination) for destination in destinations)
    return targets


def shell_write_targets(text: str) -> list[tuple[int, str]]:
    """(linha, destino) de escrita com literal de pasta em shell."""
    import shlex

    targets: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("#"):
            continue
        for match in REDIRECT.finditer(line):
            targets.append((number, match.group(1).strip("\"'")))
        try:
            words = shlex.split(line, comments=True)
        except ValueError:
            words = line.split()
        index = 0
        while index < len(words) and (
            words[index] in {"sudo", "env", "command", "exec"}
            or re.fullmatch(r"\w+=.*", words[index])
        ):
            index += 1
        if index >= len(words):
            continue
        command = words[index]
        args = [word for word in words[index + 1:] if not word.startswith("-")]
        if command in SHELL_DEST_LAST and len(args) >= 2:
            targets.append((number, args[-1]))
        elif command in SHELL_ALL_DEST:
            targets.extend((number, word) for word in args)
        elif command == "sed" and any(
            word.startswith("-i") for word in words[index + 1:]
        ):
            if args:
                targets.append((number, args[-1]))
    return targets


def write_targets(base: Path, relative: str) -> list[tuple[int, str]]:
    path = base / relative
    if path.is_symlink() or not path.is_file():
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    if relative.endswith(".py"):
        return python_write_targets(text)
    if relative.endswith((".sh", ".bash")):
        return shell_write_targets(text)
    return []


def _cross_layer(relative: str, token: str) -> bool:
    owner = relative.split("/", 1)[0]
    target = layer_token(token)
    return bool(target) and target != owner


def write_offenders(
    base: Path,
    paths: list[str],
    allowlist: dict[str, str] | None = None,
) -> set[str]:
    if allowlist is None:
        allowlist = WRITE_ALLOWLIST
    offenders: set[str] = set()
    for relative in paths:
        if not layer_token(relative) or relative in allowlist:
            continue
        if any(_cross_layer(relative, token) for _, token in write_targets(base, relative)):
            offenders.add(relative)
    return offenders


def write_problems(
    base: Path,
    paths: list[str],
    allowlist: dict[str, str] | None = None,
) -> list[str]:
    """Escrita com literal de outra pasta, ou allowlist obsoleta."""
    if allowlist is None:
        allowlist = WRITE_ALLOWLIST
    problems: list[str] = []
    for relative in sorted(write_offenders(base, paths, allowlist)):
        for line, token in write_targets(base, relative):
            if _cross_layer(relative, token):
                problems.append(
                    f"{relative}:{line}: escrita em `{token}` de outra pasta"
                )
    for relative, reason in sorted(allowlist.items()):
        if relative not in write_offenders(base, paths, {}):
            problems.append(
                f"{relative}: allowlist de escrita sem violação; remova a entrada"
            )
        if not reason.strip():
            problems.append(f"{relative}: allowlist de escrita sem motivo")
    return problems


def is_secret_name(relative: str) -> bool:
    name = relative.rsplit("/", 1)[-1]
    return bool(SECRET_NAME.search(relative)) or Path(name).suffix in SECRET_SUFFIXES


def secret_offenders(
    paths: list[str],
    allowlist: dict[str, str] | None = None,
) -> set[str]:
    if allowlist is None:
        allowlist = SECRET_ALLOWLIST
    return {relative for relative in paths if is_secret_name(relative) and relative not in allowlist}


def secret_file_problems(
    paths: list[str],
    allowlist: dict[str, str] | None = None,
) -> list[str]:
    """Segredo em claro versionado fora da instância, ou allowlist obsoleta."""
    if allowlist is None:
        allowlist = SECRET_ALLOWLIST
    problems: list[str] = []
    present = {relative for relative in paths if is_secret_name(relative)}
    for relative in sorted(present - set(allowlist)):
        problems.append(
            f"{relative}: segredo versionado; nasce cifrado ou na instância"
        )
    for relative, reason in sorted(allowlist.items()):
        if relative not in present:
            problems.append(
                f"{relative}: allowlist de segredo sem arquivo; remova a entrada"
            )
        if not reason.strip():
            problems.append(f"{relative}: allowlist de segredo sem motivo")
    return problems


def _image_references(relative: str, text: str) -> list[tuple[int, str]]:
    """(linha, referência) de imagem em compose.yaml e Dockerfile."""
    name = relative.rsplit("/", 1)[-1]
    if name in ("compose.yaml", "compose.yml"):
        pattern = re.compile(r"^\s*image:\s*(\S+)")
    elif name == "Dockerfile":
        pattern = re.compile(r"^\s*FROM\s+(\S+)", re.IGNORECASE)
    else:
        return []
    references: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines(), 1):
        match = pattern.match(line)
        if match:
            references.append((number, match.group(1).strip("\"'")))
    return references


def image_tag_problems(base: Path, paths: list[str]) -> list[str]:
    """Imagem sem tag exata, com tag móvel ou com digest ausente."""
    problems: list[str] = []
    for relative in paths:
        path = base / relative
        if not path.is_file():
            continue
        for number, reference in _image_references(
            relative, path.read_text(encoding="utf-8", errors="replace")
        ):
            if reference == "scratch" or "@sha256:" in reference:
                continue
            if "${" in reference:
                problems.append(
                    f"{relative}:{number}: `{reference}` com tag dinâmica; fixe a versão"
                )
                continue
            tail = reference.rsplit("/", 1)[-1]
            tag = tail.rsplit(":", 1)[1] if ":" in tail else ""
            if not tag or not EXACT_TAG.match(tag):
                problems.append(
                    f"{relative}:{number}: `{reference}` sem tag exata; "
                    "proibido latest, release ou major solto"
                )
    return problems


def relative_links(text: str) -> list[str]:
    """Alvos de link relativo, com bloco e código inline fora da leitura."""
    text = FENCED_CODE.sub("", text)
    text = INLINE_CODE.sub("", text)
    targets: list[str] = []
    for match in MARKDOWN_LINK.finditer(text):
        target = match.group(1)
        if target.startswith(("http://", "https://", "mailto:", "#", "//")):
            continue
        target = target.split("#", 1)[0].split("?", 1)[0]
        if not target or "{" in target:
            continue
        targets.append(target)
    return targets


def link_problems(base: Path, paths: list[str]) -> list[str]:
    """Link relativo quebrado em markdown versionado."""
    problems: list[str] = []
    for relative in paths:
        if not relative.endswith(".md"):
            continue
        text = (base / relative).read_text(encoding="utf-8", errors="replace")
        for target in relative_links(text):
            if not (base / relative).parent.joinpath(target).exists():
                problems.append(f"{relative}: link relativo quebrado: {target}")
    return problems
