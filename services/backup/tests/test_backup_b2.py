"""O backup do núcleo lê exclusões de serviço de um arquivo fora do repo."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_backup_b2_reads_extra_excludes() -> None:
    text = (ROOT / "services/backup/bin/backup-b2.sh").read_text(encoding="utf-8")
    assert 'EXTRA_EXCLUDES="${EXTRA_EXCLUDES:-/etc/nas-backup/extra-excludes}"' in text
    assert 'EXCL+=(--exclude "$line")' in text
    assert '[[ -z "$line" || "$line" == \\#* ]] && continue' in text
