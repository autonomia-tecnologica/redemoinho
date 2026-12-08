"""Write the compact catalog of one domain as YAML, one file per tactic.

Layout under `catalog/<domain>/`: `index.yaml` (source, version, tactic order and counts),
`NN-<tactic>.yaml` (techniques and subtechniques of the tactic, a technique in several tactics
appears in each), and `mitigations.yaml`, `detection-strategies.yaml`, `data-components.yaml`
(id, name, URL). Every file carries the ATT&CK copyright notice and license, as the terms of use
require for any copy. Output is byte-stable for the same catalog.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

HEADER = "# Gerado por tools/desktop/threat-model (import) a partir do STIX fixado; não edite à mão.\n"
REFERENCE_FILES = {
    "mitigations": "mitigations.yaml",
    "detection_strategies": "detection-strategies.yaml",
    "data_components": "data-components.yaml",
}


class _Dumper(yaml.SafeDumper):
    """Safe dumper that writes multi-line text as a literal block (readable license)."""


def _text(dumper: yaml.SafeDumper, value: str) -> yaml.ScalarNode:
    style = "|" if "\n" in value else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


_Dumper.add_representer(str, _text)


def _dump(data: dict[str, Any]) -> str:
    body = yaml.dump(
        data, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=1_000_000,
        default_flow_style=False,
    )
    return HEADER + body


def render(catalog: dict[str, Any], source: dict[str, str], terms: str) -> dict[str, str]:
    """File name to content, for one domain."""
    attribution = {"notice": catalog["notice"], "license": terms.strip()}
    files: dict[str, str] = {}
    index_tactics = []
    for number, tactic in enumerate(catalog["tactics"], start=1):
        members = [t for t in catalog["techniques"] if tactic["id"] in t["tactics"]]
        name = f"{number:02d}-{tactic['shortname']}.yaml"
        files[name] = _dump(
            {**attribution, "source": source, "tactic": tactic, "techniques": members}
        )
        index_tactics.append(
            {
                "file": name,
                "id": tactic["id"],
                "name": tactic["name"],
                "techniques": sum(1 for t in members if "parent" not in t),
                "subtechniques": sum(1 for t in members if "parent" in t),
            }
        )
    techniques = catalog["techniques"]
    files["index.yaml"] = _dump(
        {
            **attribution,
            "source": source,
            "counts": {
                "techniques": sum(1 for t in techniques if "parent" not in t),
                "subtechniques": sum(1 for t in techniques if "parent" in t),
                "mitigations": len(catalog["mitigations"]),
                "detection_strategies": len(catalog["detection_strategies"]),
                "data_components": len(catalog["data_components"]),
            },
            "tactics": index_tactics,
        }
    )
    for key, name in REFERENCE_FILES.items():
        files[name] = _dump({**attribution, "source": source, key: catalog[key]})
    return files


def write(files: dict[str, str], dest: Path) -> None:
    """Replace the generated YAML of `dest` with `files` (stale files are removed)."""
    dest.mkdir(parents=True, exist_ok=True)
    for stale in dest.glob("*.yaml"):
        if stale.name not in files:
            stale.unlink()
    for name, content in sorted(files.items()):
        (dest / name).write_text(content, encoding="utf-8")


def differences(files: dict[str, str], dest: Path) -> list[str]:
    """Names that differ between `files` and what is on disk (for `--check`)."""
    present = {path.name for path in dest.glob("*.yaml")} if dest.is_dir() else set()
    problems = sorted(present - set(files))
    for name, content in sorted(files.items()):
        path = dest / name
        if not path.is_file() or path.read_text(encoding="utf-8") != content:
            problems.append(name)
    return problems
