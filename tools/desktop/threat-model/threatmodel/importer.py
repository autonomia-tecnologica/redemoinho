"""Import the pinned STIX bundles into `catalog/<domain>/`.

Each bundle is hashed and compared with the pin before it is parsed: a divergent hash is refused
with the computed value, so the catalog only ever comes from the approved release.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import catalog_writer
from .fetch import FetchError, verify
from .pins import Pin
from .stix import build_catalog


def domain_files(pin: Pin, source_dir: Path, terms: str) -> dict[str, str]:
    path = source_dir / pin.name
    if not path.is_file():
        raise FetchError(f"{path}: ausente; rode `make threat-model-fetch`")
    sha = verify(path, pin)
    bundle = json.loads(path.read_text(encoding="utf-8"))
    catalog = build_catalog(bundle, pin.version)
    source = {
        "framework": "mitre-attack",
        "domain": pin.domain,
        "version": pin.version,
        "file": pin.name,
        "sha256": sha,
        "url": pin.url,
    }
    return catalog_writer.render(catalog, source, terms)


def run(pins: list[Pin], source_dir: Path, out: Path, terms: str, check: bool) -> list[str]:
    """Write (or, with `check`, compare) the catalog; returns pt-BR report lines.

    In check mode a difference is reported as a line starting with `diverge:`.
    """
    report = []
    for pin in pins:
        files = domain_files(pin, source_dir, terms)
        dest = out / pin.domain
        if check:
            report += [f"diverge: {pin.domain}/{name}" for name in
                       catalog_writer.differences(files, dest)]
        else:
            catalog_writer.write(files, dest)
            report.append(f"{pin.domain} {pin.version}: {len(files)} arquivos em {dest}")
    return report
