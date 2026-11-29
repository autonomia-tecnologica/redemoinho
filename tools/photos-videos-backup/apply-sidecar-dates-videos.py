#!/usr/bin/env python3
"""Aplica data aproximada (photoTakenTime do sidecar JSON do Takeout) nos
vídeos `IMG_####.MP4` que ficaram em `Vídeos/Sem data/` sem metadado
próprio. Achado em 15/10: esses `.MP4` são o componente de vídeo de Live
Photo do iPhone — o par `.HEIC` leva o sidecar
`.supplemental-metadata.json`, o `.MP4` não tem nenhum. O JSON já foi
extraído dos `.tgz` do Takeout pra `--json-dir` (achando o `.HEIC.
supplemental-metadata.json` de mesmo nome-base na mesma pasta dentro do
arquivo). Usa `photoTakenTime` (fallback `creationTime`), ambos epoch UTC.

Pra cada vídeo com JSON correspondente: remuxa (ffmpeg -c copy, sem
recodificar) gravando `creation_time`, renomeia pra convenção ISO e move
de `Sem data/` pra `Vídeos/`. Roda em --dry-run por padrão.
"""
import argparse
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def find_sidecar(json_dir: Path, base: str) -> Path | None:
    matches = list(json_dir.rglob(f"{base}.*.supplemental-metadata.json"))
    if not matches:
        matches = list(json_dir.rglob(f"{base}.supplemental-metadata.json"))
    return matches[0] if matches else None


def sidecar_date(js: Path) -> datetime | None:
    try:
        data = json.loads(js.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    tt = data.get("photoTakenTime") or data.get("creationTime") or {}
    ts = tt.get("timestamp")
    if not ts:
        return None
    return datetime.fromtimestamp(int(ts), tz=timezone.utc).replace(tzinfo=None)


def iso_name(dt: datetime, ext: str, suffix: str = "") -> str:
    return dt.strftime("%Y-%m-%dT%H-%M-%SZ") + suffix + ext


def remux_with_date(src: Path, out: Path, dt: datetime) -> None:
    stamp = dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-c", "copy", "-metadata", f"creation_time={stamp}", str(out)],
        check=True,
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("sem_data_dir", type=Path)
    ap.add_argument("json_dir", type=Path)
    ap.add_argument("--dst", type=Path, default=Path("/mnt/Backup/Media/Vídeos"))
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    used = set(p.name for p in args.dst.glob("*"))
    plan = []
    not_found = []
    for f in sorted(args.sem_data_dir.glob("*.MP4")) + sorted(args.sem_data_dir.glob("*.mp4")):
        base = f.stem.split("(")[0]  # IMG_9859(1) -> IMG_9859
        js = find_sidecar(args.json_dir, base) or find_sidecar(args.json_dir, f.stem)
        if js is None:
            not_found.append(f)
            continue
        dt = sidecar_date(js)
        if dt is None:
            not_found.append(f)
            continue
        ext = f.suffix.lower()
        name = iso_name(dt, ext)
        n = 1
        while name in used:
            name = iso_name(dt, ext, f"_{n}")
            n += 1
        used.add(name)
        plan.append((f, js, dt, args.dst / name))

    print(f"Com data via sidecar: {len(plan)}")
    for f, js, dt, out in plan:
        print(f"  {f.name}  [{js.name}]  ->  {out.name}")
    print(f"\nSem sidecar encontrado: {len(not_found)}")
    for f in not_found:
        print(f"  {f.name}")

    if not args.apply:
        print("\n[dry-run] nada foi alterado. Rode com --apply pra executar.")
        return

    errors = 0
    for f, js, dt, out in plan:
        if out.exists():
            print(f"ERRO: destino já existe, pulando {f.name}")
            errors += 1
            continue
        try:
            remux_with_date(f, out, dt)
            if not out.exists() or out.stat().st_size == 0:
                raise RuntimeError("remux vazio")
        except Exception as e:  # noqa: BLE001
            print(f"ERRO ao processar {f.name}: {e}")
            errors += 1
            continue
        f.unlink()
        print(f"OK {f.name} -> {out.name}")

    print(f"Feito. {len(plan) - errors} processados, {errors} erros.")


if __name__ == "__main__":
    main()
