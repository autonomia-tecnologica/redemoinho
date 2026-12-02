"""Freio de estrutura fixa das camadas (`LayerShape` no `ARCH.md`).

A raiz de camada só tem pastas de assunto; `hosts/` só tem as máquinas. Só
stdlib; as funções recebem a lista de arquivos versionados.
"""

from __future__ import annotations

# Estrutura fixa das camadas de código. A raiz da camada só tem pastas de assunto;
# arquivo solto reprova salvo allowlist com motivo. `hosts/` só tem as máquinas
# declaradas. `tests/` na raiz da camada reprova (a suíte mora na pasta do
# assunto; código e teste compartilhados vão em `apps/shared/`). Entrada
# obsoleta reprova. `dotfiles/` e `workshop/` ficam fora: têm forma própria.
SHAPED_LAYERS = ("apps", "brand", "hosts", "services", "tools")
LAYER_ALLOWED_DIRS: dict[str, set[str]] = {"hosts": {"desktop", "nas", "vps"}}
LAYER_FORBIDDEN_DIRS = {"tests"}
BRAND_CORE = "núcleo da identidade"
LAYER_ROOT_ALLOWLIST: dict[str, str] = {
    "brand/Makefile": BRAND_CORE,
    "brand/manifest.json": BRAND_CORE,
    "brand/redemoinho.svg": BRAND_CORE,
    "brand/tokens.json": BRAND_CORE,
}


def layer_root_entries(paths: list[str], layers=SHAPED_LAYERS) -> set[str]:
    """Itens soltos na raiz de camada: arquivo, ou pasta proibida (`tests`)."""
    found: set[str] = set()
    for relative in paths:
        parts = relative.split("/")
        if len(parts) < 2 or parts[0] not in layers:
            continue
        if len(parts) == 2:
            found.add(relative)
        elif parts[1] in LAYER_FORBIDDEN_DIRS:
            found.add("/".join(parts[:2]))
    return found


def layer_shape_problems(
    paths: list[str],
    allowlist: dict[str, str] | None = None,
    allowed_dirs: dict[str, set[str]] | None = None,
    layers=SHAPED_LAYERS,
) -> list[str]:
    """Arquivo solto na raiz de camada, pasta fora da lista e allowlist obsoleta."""
    if allowlist is None:
        allowlist = LAYER_ROOT_ALLOWLIST
    if allowed_dirs is None:
        allowed_dirs = LAYER_ALLOWED_DIRS
    problems: list[str] = []
    present = layer_root_entries(paths, layers)
    for relative in sorted(present - set(allowlist)):
        problems.append(
            f"{relative}: solto na raiz da camada; mova para uma pasta de assunto"
            " (ou allowlist com motivo)"
        )
    for relative, reason in sorted(allowlist.items()):
        if relative not in present:
            problems.append(
                f"{relative}: allowlist de raiz de camada sem item; remova a entrada"
            )
        if not reason.strip():
            problems.append(f"{relative}: allowlist de raiz de camada sem motivo")
    for layer, allowed in sorted(allowed_dirs.items()):
        folders = {
            relative.split("/")[1]
            for relative in paths
            if relative.startswith(f"{layer}/") and relative.count("/") >= 2
        }
        for name in sorted(folders - allowed):
            problems.append(
                f"{layer}/{name}/: pasta fora da lista de {layer}/ ({', '.join(sorted(allowed))})"
            )
    return problems

