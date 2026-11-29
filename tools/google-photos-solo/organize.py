#!/usr/bin/env python3
"""Primeira triagem do Takeout já extraído.

Para cada mídia (foto/vídeo):
- pega a data do ``photoTakenTime`` do sidecar ``.json`` do Google (o que a
  timeline mostrava é a referência confiável); se faltar, cai no EXIF.
- renomeia para ISO em UTC, sem milissegundo, com hífen no lugar dos ':' →
  ``2017-11-18T17-27-22Z.jpg`` (mesmo segundo colide → sufixo ``_1``, ``_2``…).
- move para ``<dest>/``; sem data nenhuma → ``<dest>/no_exif/``.
- arquivo com o MESMO conteúdo (sha256) de um já visto → subpasta
  ``duplicate/`` dentro de onde ele cairia.
- a pasta ``Fotos escaneadas`` recebe data fixa 1990 (placeholder até definir).

Os sidecars ``.json`` e os ``metadata.json`` de álbum NÃO são movidos (nome de
álbum não importa; a data já vai no nome do arquivo).

--fix-exif reescreve o DateTimeOriginal/DateTime da imagem com a data do JSON
(só jpg/jpeg). --dry-run só relata, não mexe em nada.
"""
import argparse
import hashlib
import json
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

MEDIA_EXTS = {
    ".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".gif", ".dng",
    ".mp4", ".mov", ".avi", ".mkv", ".wmv", ".3gp", ".m4v", ".mts", ".mpg",
}
VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".wmv", ".3gp", ".m4v", ".mts", ".mpg"}
GIF_EXTS = {".gif"}
SCANNED_DIR = "Fotos escaneadas"
SCANNED_DATE = datetime(1990, 1, 1, tzinfo=timezone.utc)
EXIF_FIXABLE = {".jpg", ".jpeg"}


def sidecar_date(media: Path):
    """photoTakenTime (ou creationTime) do sidecar .json do Takeout, em UTC."""
    for suffix in (".supplemental-metadata.json", ".json"):
        js = media.with_name(media.name + suffix)
        if not js.exists():
            continue
        try:
            data = json.loads(js.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        tt = data.get("photoTakenTime") or data.get("creationTime") or {}
        ts = tt.get("timestamp")
        if ts:
            return datetime.fromtimestamp(int(ts), tz=timezone.utc)
    return None


def exif_date(media: Path):
    """Fallback: DateTimeOriginal/DateTime do próprio arquivo."""
    try:
        from PIL import Image

        ex = Image.open(media)._getexif() or {}
        raw = ex.get(36867) or ex.get(306)
        if raw:
            return datetime.strptime(raw, "%Y:%m:%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except Exception:  # noqa: BLE001
        pass
    return None


_WHATSAPP_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2}) at (\d{1,2})[.:](\d{2})[.:](\d{2})\s*(AM|PM)?", re.I)
_CAMERA_RE = re.compile(r"(?:IMG|VID|PXL|DSC|GOPR)[-_](\d{8})[-_](\d{6})", re.I)
_IMGWA_RE = re.compile(r"IMG-(\d{8})-WA", re.I)
_DATE8_RE = re.compile(r"(?<!\d)(20\d{2})(\d{2})(\d{2})(?!\d)")


def _to_utc(y, mo, d, h=0, mi=0, s=0):
    # Nome do WhatsApp/câmera vem em hora local (Brasil, UTC-3) → converte pra UTC.
    local = datetime(y, mo, d, h, mi, s, tzinfo=timezone(timedelta(hours=-3)))
    return local.astimezone(timezone.utc)


def filename_date(name: str):
    """Data a partir do NOME do arquivo — pra WhatsApp/editadas, que não têm
    data no EXIF nem no sidecar. Cobre 'WhatsApp Image YYYY-MM-DD at HH.MM.SS',
    'IMG-YYYYMMDD-WA####' e 'IMG_YYYYMMDD_HHMMSS'."""
    m = _WHATSAPP_RE.search(name)
    if m:
        y, mo, d, h, mi, s, ap = m.groups()
        h = int(h)
        if ap and ap.upper() == "PM" and h < 12:
            h += 12
        if ap and ap.upper() == "AM" and h == 12:
            h = 0
        return _to_utc(int(y), int(mo), int(d), h, int(mi), int(s))
    m = _CAMERA_RE.search(name)
    if m:
        ymd, hms = m.group(1), m.group(2)
        return _to_utc(
            int(ymd[:4]), int(ymd[4:6]), int(ymd[6:8]),
            int(hms[:2]), int(hms[2:4]), int(hms[4:6]),
        )
    m = _IMGWA_RE.search(name)
    if m:
        ymd = m.group(1)
        return _to_utc(int(ymd[:4]), int(ymd[4:6]), int(ymd[6:8]))
    m = _DATE8_RE.search(name)
    if m:
        return _to_utc(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    return None


def file_sha256(path: Path, chunk=1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            b = fh.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def iso_name(dt: datetime, ext: str) -> str:
    return dt.strftime("%Y-%m-%dT%H-%M-%SZ") + ext


def fix_exif(path: Path, dt: datetime):
    """Reescreve a data do EXIF (jpg/jpeg) com o valor do JSON."""
    if path.suffix.lower() not in EXIF_FIXABLE:
        return False
    try:
        import piexif
    except ImportError:
        return False
    stamp = dt.strftime("%Y:%m:%d %H:%M:%S").encode()
    try:
        exif = piexif.load(str(path))
    except Exception:  # noqa: BLE001
        exif = {"0th": {}, "Exif": {}, "GPS": {}, "1st": {}, "thumbnail": None}
    exif.setdefault("0th", {})[piexif.ImageIFD.DateTime] = stamp
    exif.setdefault("Exif", {})[piexif.ExifIFD.DateTimeOriginal] = stamp
    exif["Exif"][piexif.ExifIFD.DateTimeDigitized] = stamp
    try:
        piexif.insert(piexif.dump(exif), str(path))
        return True
    except Exception:  # noqa: BLE001
        return False


def unique_target(folder: Path, name: str) -> Path:
    target = folder / name
    if not target.exists():
        return target
    stem, ext = Path(name).stem, Path(name).suffix
    n = 1
    while True:
        cand = folder / f"{stem}_{n}{ext}"
        if not cand.exists():
            return cand
        n += 1


def reclassify(dest: Path):
    """Move vídeos/gifs já em photos_final pras subpastas video/ e gif/,
    preservando o nível no_exif/duplicate."""
    moved = 0
    for f in sorted(dest.rglob("*")):
        if not f.is_file() or f.suffix.lower() not in MEDIA_EXTS:
            continue
        rel = f.relative_to(dest)
        if rel.parts[0] in ("video", "gif"):
            continue
        ext = f.suffix.lower()
        sub = "video" if ext in VIDEO_EXTS else "gif" if ext in GIF_EXTS else None
        if sub is None:
            continue
        target = unique_target(dest / sub / rel.parent, f.name)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(f), str(target))
        moved += 1
    print(f"reclassify: {moved} arquivo(s) movidos")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", type=Path)
    ap.add_argument("--dest", required=True, type=Path)
    ap.add_argument("--fix-exif", action="store_true", help="reescreve o EXIF com a data do JSON")
    ap.add_argument("--dry-run", action="store_true", help="só relata, não mexe")
    ap.add_argument("--limit", type=int, default=0, help="processa no máx N mídias (teste)")
    ap.add_argument("--reclassify", action="store_true",
                    help="só move vídeos/gifs já em --dest para video/ e gif/")
    args = ap.parse_args()

    dest = args.dest
    source = args.source
    if args.reclassify:
        reclassify(dest)
        return
    if source is None or not source.is_dir():
        sys.exit(f"--source não é pasta: {source}")

    seen = {}          # sha256 -> destino (pra achar duplicados)
    counts = {"foto": 0, "no_exif": 0, "duplicate": 0, "scanned": 0}
    n = 0
    files = sorted(p for p in source.rglob("*") if p.is_file() and p.suffix.lower() in MEDIA_EXTS)

    for media in files:
        if args.limit and n >= args.limit:
            break
        n += 1

        scanned = SCANNED_DIR in media.parts
        if scanned:
            dt, src = SCANNED_DATE, "scanned"
            counts["scanned"] += 1
        else:
            dt = sidecar_date(media)
            src = "json"
            if dt is None:
                dt = exif_date(media)
                src = "exif"
            if dt is None:
                dt = filename_date(media.name)
                src = "nome"
            if dt is None:
                counts["no_exif"] += 1

        ext = media.suffix.lower()
        # Só foto estática fica na raiz de photos_final; vídeo e gif têm subpasta.
        if ext in VIDEO_EXTS:
            folder = dest / "video"
        elif ext in GIF_EXTS:
            folder = dest / "gif"
        else:
            folder = dest
        if dt is None:
            folder = folder / "no_exif"

        digest = file_sha256(media)
        if digest in seen:
            folder = folder / "duplicate"
            counts["duplicate"] += 1
        else:
            seen[digest] = folder / iso_name(dt, media.suffix.lower()) if dt else folder
            counts["foto"] += 1

        name = iso_name(dt, media.suffix.lower()) if dt else media.name
        target = unique_target(folder, name)

        if args.dry_run:
            print(f"{src:7} | {media.relative_to(source)}  →  {target.relative_to(dest)}")
            continue

        target.parent.mkdir(parents=True, exist_ok=True)
        if args.fix_exif and dt is not None:
            fix_exif(media, dt)
        shutil.move(str(media), str(target))

    print("\nResumo:", {k: v for k, v in counts.items() if v}, f"| total {n}")


if __name__ == "__main__":
    main()
