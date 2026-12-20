"""Owners the lab reuses from sibling commands of the same CLI, loaded by path.

Same-layer import with a declared reason (ARCH.md, dependências): the QMP transport is owned by
`redemoinho vm` (`vm/redemoinho_vm_qemu.py`, `qmp_send`/`qmp_message` with the closed command list)
the checksum check by `redemoinho emulation` (`emulation/lib.py verify`) and the YAML subset by the
CLI base (`redemoinho_cli/base/yaml_min.py`, the reader of the AT_WS_CONFIG). The lab asks them
instead of keeping a second copy. Loading by path keeps the working directory off the import path,
like the `redemoinho vm` scripts that run with `python3 -I`.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

CLI = Path(__file__).resolve().parents[1]
VM_LIB = CLI / "vm" / "redemoinho_vm_lib.py"
EMULATION_LIB = CLI / "emulation" / "lib.py"
YAML_MIN = CLI / "redemoinho_cli" / "base" / "yaml_min.py"


def load(path: Path, name: str) -> ModuleType:
    """Load the module at `path` under `name` (registered once in `sys.modules`)."""
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"não achei {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def vm_lib() -> ModuleType:
    """`redemoinho vm` library: `qmp_send`, `qmp_message`, `LibError`."""
    return load(VM_LIB, "redemoinho_vm_lib")


def emulation_lib() -> ModuleType:
    """`redemoinho emulation` support: `verify(file, manifest)`."""
    return load(EMULATION_LIB, "redemoinho_emulation_lib")


def yaml_min() -> ModuleType:
    """The CLI's YAML subset: what `dumps` writes, `lib.read_config` reads back the same."""
    return load(YAML_MIN, "redemoinho_lab_yaml_min")
